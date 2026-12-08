"""Painel "Histórico de OS" — varredura sequencial das OS do Harmonit por número
crescente, lendo a oficina embutida em cada uma.

FASE 1 (2026-07-24): SÓ LEITURA. Popula o histórico local (`os_historico`) e o
checkpoint (`os_scan_checkpoint`), sem escrever nada na WESO. O disparo pra WESA
(por evento de oficina) entra na Fase 2.

Cadências:
  - varredura a cada 5 min (pra frente, do checkpoint);
  - resync a cada 12 h da janela recente (pega oficina adicionada depois + detecta
    exclusão de OS);
  - alerta se passar >1 dia sem OS nova (numeração/scan pode ter travado).

Design (decisão do usuário): a oficina cai sempre numa OS recente (nunca se mexe em
OS antiga), então a varredura vai só pra frente; após `LIMITE_BURACOS` números
inexistentes seguidos, considera fim da sequência. O checkpoint é editável (re-scan
a partir de um número), pra cobrir exclusão em massa.
"""
import asyncio
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from zoneinfo import ZoneInfo

from ..auth import requer_aba
from ...harmonit_client import harmonit_get
# 🚨 As definições do QUADRO, importadas e não copiadas (ver `abertas_recentes`).
from ...routers.os_ponte import _EM_ABERTO, _PREVISAO_ISO
from ... import rotinas, storage
from ...termo_da_os import termo_da_descricao
from ...services.conferencia_oficina import conferir_do_banco

logger = logging.getLogger(__name__)
_BRT = ZoneInfo("America/Sao_Paulo")
router = APIRouter(prefix="/painel/api/os-scan", tags=["painel-os-scan"])

CHECKPOINT_INICIAL = 16449   # 1º número - 1; a 1ª varredura começa em 16450
# nº de OS inexistentes seguidas p/ considerar fim.
# 🔵 08/12/2026: 10 -> 3, a pedido dele (*"se houver ganho e evitar consumo"*).
# 📏 Medido: das 16450 à 17216 (755 OS no cache) houve 12 buracos na numeração,
# TODOS de um número só. Com 10, cada passada de 5 min perguntava por 10 OS que
# não existem: ~2.500 chamadas "vazio" por dia, metade do tráfego ao Harmonit.
# Com 3 sobra folga para um buraco de 2, que nunca aconteceu. A economia paga a
# releitura das OS abertas (`loop_reler_abertas`).
LIMITE_BURACOS = 3
MAX_LEITURAS = 3000          # trava de segurança por execução
RESYNC_JANELA = 400          # nº de OS recentes re-lidas no resync (~2 dias)
INTERVALO_SCAN = 300         # 5 min
INTERVALO_RESYNC = 43200     # 12 h
ALERTA_SEM_OS_SEG = 86400    # 1 dia

# 🔵 08/12/2026: A RELEITURA DAS OS ABERTAS. A varredura de 5 min só acha OS
# NOVAS e o resync relê situação/termo só a cada 12 h: o que alguém muda direto
# no Harmonit (a OS que nasce com situação 0 e ganha situação depois, por
# exemplo) levava até 12 h para aparecer no painel da Operação -- o
# "desalinhamento com a situação da OS" que ele relatou. Esta passada relê só
# as ABERTAS recentes, no horário de trabalho.
# 📏 Em 08/12: 85 abertas com previsão nos últimos 30 dias (o quadro mostrava
# 79) -> ~1.700 leituras/dia em 20 passadas, pagas pelas ~1.640 que o
# `LIMITE_BURACOS` 10 -> 3 deixou de fazer. O consumo fica praticamente igual.
INTERVALO_ABERTAS = 1800     # 30 min
JANELA_ABERTAS_DIAS = 30
HORA_DE, HORA_ATE = 8, 18    # horário de Brasília, fora disso não relê

# Serializa scan/resync/varredura-manual -- SQLite não gosta de escrita concorrente
# e não faz sentido duas varreduras ao mesmo tempo.
_scan_lock = asyncio.Lock()


def _eh_nao_encontrada(exc: HTTPException) -> bool:
    """True só quando o Harmonit disse claramente 'Ordem de Serviço não encontrada'
    -- NÃO marca exclusão por timeout/502 genérico (evita falso-positivo)."""
    d = str(getattr(exc, "detail", "")).lower()
    return "não encontrada" in d or "nao encontrada" in d


def _unwrap(r):
    d = r.get("data") if (isinstance(r, dict) and r.get("data")) else r
    return d[0] if isinstance(d, list) else d


async def varrer_os(desde: int | None = None, limite_buracos: int = LIMITE_BURACOS,
                    max_leituras: int = MAX_LEITURAS) -> dict:
    """Varre OS por número crescente. `desde` força um ponto de partida (re-scan);
    sem ele, começa em checkpoint+1. NÃO escreve na WESO."""
    async with _scan_lock:
        checkpoint = int(await storage.get_config("os_scan_checkpoint", str(CHECKPOINT_INICIAL)) or CHECKPOINT_INICIAL)
        inicio = desde if desde is not None else checkpoint + 1
        n = inicio
        buracos = lidas = novas = com_oficina = leituras = 0
        ultima = checkpoint
        while buracos < limite_buracos and leituras < max_leituras:
            leituras += 1
            try:
                d = _unwrap(await harmonit_get("/OrdemServico/ObterOrdemServicoPorNumero", params={"numeroOs": n}))
            except HTTPException:
                d = None
            if not d:
                buracos += 1
                n += 1
                continue
            buracos = 0
            lidas += 1
            oficinas = d.get("oficina") or []
            if oficinas:
                com_oficina += 1
            nova = await storage.salvar_os_historico(
                numero_os=n, tipo=d.get("tipo"), problema=d.get("problema"),
                produto_id=d.get("produtoId"), cliente_id=d.get("parceiro") or d.get("clienteId"),
                data_previsao=d.get("dataPrevisao"), oficinas=oficinas,
                status=d.get("status"), status_str=d.get("statusStr"),
                materiais=d.get("materiais"), situacao_id=d.get("situacaoId"),
                os_id=d.get("id"),
                tecnicos=d.get("tecnico"),
                # 🔵 A prioridade entra no cache em 29/10: o card
                # fechado precisa dela, e a varredura ja lia a OS
                # inteira -- tinha o dado na mao e nao o gravava.
                prioridade=d.get("prioridade"),
                # 🔵 Area E (05/11): o TERMO entra no cache pela mesma porta e
                # pela mesma razao -- a varredura ja le a OS inteira e tinha a
                # `descricao` na mao sem gravar nada dela. 🚨 E a `descricao`
                # NAO entra no cache: so o termo, que e o que o card mostra e a
                # busca compara. Guardar o texto inteiro seria copiar um campo
                # livre de 600 OS para nao usar.
                termo=termo_da_descricao(d.get("descricao")),
            )
            if nova:
                novas += 1
            ultima = max(ultima, n)
            n += 1
        if ultima > checkpoint:
            await storage.set_config("os_scan_checkpoint", str(ultima))
        if novas > 0:
            await storage.set_config("os_scan_ultima_nova_em", datetime.now(timezone.utc).isoformat())
        return {"desde": inicio, "leituras": leituras, "lidas": lidas, "novas": novas,
                "com_oficina": com_oficina, "ultima_os": ultima, "parou_em": n - 1,
                "buracos_no_fim": buracos, "atingiu_max": leituras >= max_leituras}


async def resync_os(janela: int = RESYNC_JANELA) -> dict:
    """Re-lê a janela recente de OS pra pegar oficina adicionada depois e detectar
    exclusão (OS que sumiu do Harmonit -> marca `excluida`). NÃO escreve na WESO."""
    async with _scan_lock:
        numeros = await storage.os_para_resync(janela)
        reencontradas = excluidas = erros = 0
        for num in numeros:
            try:
                d = _unwrap(await harmonit_get("/OrdemServico/ObterOrdemServicoPorNumero", params={"numeroOs": num}))
            except HTTPException as exc:
                if _eh_nao_encontrada(exc):
                    await storage.marcar_os_excluida(num); excluidas += 1
                else:
                    erros += 1
                continue
            if not d:
                await storage.marcar_os_excluida(num); excluidas += 1
                continue
            await _gravar_lida(num, d)
            reencontradas += 1
        return {"janela": len(numeros), "reencontradas": reencontradas, "excluidas": excluidas, "erros": erros}


async def _gravar_lida(num: int, d: dict) -> None:
    """Grava no cache uma OS relida -- o MESMO corpo para o resync e a releitura
    das abertas (08/12), para os dois nunca gravarem campos diferentes."""
    await storage.salvar_os_historico(
        numero_os=num, tipo=d.get("tipo"), problema=d.get("problema"),
        produto_id=d.get("produtoId"), cliente_id=d.get("parceiro") or d.get("clienteId"),
        data_previsao=d.get("dataPrevisao"), oficinas=d.get("oficina") or [],
        status=d.get("status"), status_str=d.get("statusStr"),
        materiais=d.get("materiais"), situacao_id=d.get("situacaoId"),
        os_id=d.get("id"),
        tecnicos=d.get("tecnico"),
        # 🔵 A prioridade entra no cache em 29/10: o card
        # fechado precisa dela, e a varredura ja lia a OS
        # inteira -- tinha o dado na mao e nao o gravava.
        prioridade=d.get("prioridade"),
        # 🔵 Area E (05/11): o TERMO entra no cache pela mesma porta e
        # pela mesma razao -- a varredura ja le a OS inteira e tinha a
        # `descricao` na mao sem gravar nada dela. 🚨 E a `descricao`
        # NAO entra no cache: so o termo, que e o que o card mostra e a
        # busca compara. Guardar o texto inteiro seria copiar um campo
        # livre de 600 OS para nao usar.
        termo=termo_da_descricao(d.get("descricao")),
    )


def em_horario(agora: datetime | None = None) -> bool:
    """Horário de trabalho (Brasília), de segunda a sábado."""
    agora = (agora or datetime.now(timezone.utc)).astimezone(_BRT)
    return agora.weekday() < 6 and HORA_DE <= agora.hour < HORA_ATE


async def abertas_recentes(dias: int = JANELA_ABERTAS_DIAS) -> list[tuple[int, int | None]]:
    """(numero_os, situacao_id) das OS ABERTAS com previsão nos últimos `dias`.

    🚨 "Aberta" e a conversão da data são as DO QUADRO (`os_ponte._EM_ABERTO`
    e `_PREVISAO_ISO`), importadas e não copiadas: a releitura tem de cobrir
    exatamente as OS que o painel da Operação mostra.
    """
    def _run():
        with storage._connect() as conn:
            return conn.execute(
                f"SELECT numero_os, situacao_id FROM os_historico "
                f"WHERE coalesce(excluida, 0) = 0 AND {_EM_ABERTO} "
                f"AND {_PREVISAO_ISO} >= date('now', ?) ORDER BY numero_os",
                (f"-{int(dias)} days",)).fetchall()
    return [(r[0], r[1]) for r in
            await asyncio.get_running_loop().run_in_executor(None, _run)]


async def reler_abertas(dias: int = JANELA_ABERTAS_DIAS) -> dict:
    """Relê as OS abertas recentes e grava o que o Harmonit diz agora.

    Mesmas regras do resync: OS que sumiu do Harmonit é marcada `excluida`, e
    erro de leitura não para as outras. NÃO escreve no Harmonit nem na WESO.
    """
    async with _scan_lock:
        alvos = await abertas_recentes(dias)
        relidas = mudaram = excluidas = erros = 0
        for num, situacao_antes in alvos:
            try:
                d = _unwrap(await harmonit_get("/OrdemServico/ObterOrdemServicoPorNumero",
                                               params={"numeroOs": num}))
            except HTTPException as exc:
                if _eh_nao_encontrada(exc):
                    await storage.marcar_os_excluida(num); excluidas += 1
                else:
                    erros += 1
                continue
            if not d:
                await storage.marcar_os_excluida(num); excluidas += 1
                continue
            await _gravar_lida(num, d)
            relidas += 1
            if d.get("situacaoId") != situacao_antes:
                mudaram += 1
        return {"abertas": len(alvos), "relidas": relidas,
                "situacao_mudou": mudaram, "excluidas": excluidas, "erros": erros}


async def _alerta_data() -> str | None:
    ultima = await storage.get_config("os_scan_ultima_nova_em", "")
    if not ultima:
        return None
    try:
        delta = datetime.now(timezone.utc) - datetime.fromisoformat(ultima)
    except ValueError:
        return None
    if delta.total_seconds() > ALERTA_SEM_OS_SEG:
        return f"Nenhuma OS nova há {int(delta.total_seconds() // 3600)}h — verifique a numeração/scan."
    return None


# ── Agendadores (iniciados no lifespan do app) ────────────────────────────────

async def loop_scan_os():
    """Varredura a cada 5 min. Sobe uma baseline de 'ultima_nova' pra não alertar
    falso no 1º dia."""
    if not await storage.get_config("os_scan_ultima_nova_em", ""):
        await storage.set_config("os_scan_ultima_nova_em", datetime.now(timezone.utc).isoformat())
    while True:
        # "nada novo" é resultado, não ausência: é o que prova que a passada
        # aconteceu num dia sem OS nova (ver `rotinas.py`).
        resultado = "nada novo"
        try:
            r = await varrer_os()
            if r["novas"]:
                logger.info("scan-os: %s OS novas (última %s)", r["novas"], r["ultima_os"])
                resultado = f"{r['novas']} OS novas (última {r['ultima_os']})"
        except Exception as exc:
            logger.exception("scan-os: falha na varredura periódica")
            resultado = f"ERRO: {exc}"
        await rotinas.marcar("scan_os", resultado)
        await asyncio.sleep(INTERVALO_SCAN)


async def loop_resync_os():
    """Resync a cada 12 h da janela recente."""
    await asyncio.sleep(600)  # espaça do boot pra não competir com a 1ª varredura
    while True:
        resultado = "ok"
        try:
            r = await resync_os()
            logger.info("resync-os: %s reencontradas, %s excluídas, %s erros", r["reencontradas"], r["excluidas"], r["erros"])
            resultado = (f"{r['reencontradas']} reencontradas, "
                         f"{r['excluidas']} excluídas, {r['erros']} erros")
        except Exception as exc:
            logger.exception("resync-os: falha no resync periódico")
            resultado = f"ERRO: {exc}"
        await rotinas.marcar("resync_os", resultado)
        await asyncio.sleep(INTERVALO_RESYNC)


async def loop_reler_abertas():
    """Releitura das OS abertas a cada 30 min, no horário de trabalho (08/12).

    ⚠️ Fora do horário a passada NÃO lê nada, mas MARCA "fora do horário": o
    vigia das rotinas mudas julga atraso pelo intervalo, e silêncio à noite
    viraria alarme falso toda manhã.
    """
    await asyncio.sleep(900)  # espaça da varredura e do resync que sobem juntos
    while True:
        if not em_horario():
            resultado = "fora do horário"
        else:
            try:
                r = await reler_abertas()
                resultado = (f"{r['relidas']} de {r['abertas']} relidas, "
                             f"{r['situacao_mudou']} mudaram de situação, "
                             f"{r['excluidas']} excluídas, {r['erros']} erros")
                if r["situacao_mudou"]:
                    logger.info("reler-abertas: %s", resultado)
            except Exception as exc:
                logger.exception("reler-abertas: falha na releitura periódica")
                resultado = f"ERRO: {exc}"
        await rotinas.marcar("reler_abertas", resultado)
        await asyncio.sleep(INTERVALO_ABERTAS)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/varrer")
async def varrer(desde: int | None = Query(None), _=Depends(requer_aba("os_historico"))):
    return await varrer_os(desde=desde)


@router.post("/resync")
async def resync(_=Depends(requer_aba("os_historico"))):
    return await resync_os()


@router.get("/historico")
async def historico(limit: int = Query(300, le=1000),
                    apenas_com_oficina: bool = Query(False),
                    _=Depends(requer_aba("os_historico"))):
    total = await storage.contar_os_historico()
    checkpoint = int(await storage.get_config("os_scan_checkpoint", str(CHECKPOINT_INICIAL)))
    itens = await storage.listar_os_historico(limit, apenas_com_oficina)
    return {"checkpoint": checkpoint, "total": total,
            "ultima_nova_em": await storage.get_config("os_scan_ultima_nova_em", ""),
            "alerta": await _alerta_data(), "itens": itens}


@router.get("/conferencia-oficina")
async def conferencia_oficina(limit: int = Query(200, le=1000),
                              so_divergentes: bool = Query(False),
                              so_servico_realizado: bool = Query(False),
                              _=Depends(requer_aba("os_historico"))):
    """Sub-aba "ID x modelo": confere cada linha de oficina contra a WESO.

    SÓ LEITURA, e sem chamada de API: sai do `os_historico` e do cache
    da WESO -- nenhuma chamada ao Harmonit nem à WESO.
    Mesma aba da tela que ja existe -- nao nasce tela nova.
    """
    return await conferir_do_banco(limit, so_divergentes, so_servico_realizado)


class CheckpointInput(BaseModel):
    valor: int


@router.get("/checkpoint")
async def obter_checkpoint(_=Depends(requer_aba("os_historico"))):
    return {"checkpoint": int(await storage.get_config("os_scan_checkpoint", str(CHECKPOINT_INICIAL)))}


@router.put("/checkpoint")
async def definir_checkpoint(body: CheckpointInput, _=Depends(requer_aba("os_historico"))):
    await storage.set_config("os_scan_checkpoint", str(body.valor))
    return {"ok": True, "checkpoint": body.valor}
