"""E1 (09/12/2026): OS de RETIRADA em "Atendimento finalizado" -> devolve o
rastreador ao estoque na WESO.

🔵 Dele, 09/12: *"O card estiver na etapa de 'Atendimento Finalizado' - então a
oficina feita de retirada desativa a placa e libera o ID na weso"*.

🚨 "DESATIVAR A PLACA" AQUI É A REGRA 14 DELE (19/08, `docs/fpsl/28_Operacoes.md`):
*"Inativar" = devolver o equipamento ao estoque.* O veículo fica com
`rastreador_id` nulo -- não transmite, não aparece, não some. NÃO se escreve
`status_veiculo` (significado desconhecido na WESO) e NÃO se usa
`/Veiculos/Excluir` (apagaria um veículo real do cliente). O Harmonit NÃO é
tocado (memória: "Rastreador preso no Harmonit: só consulta").

O GATILHO: a OS está na situação 15694 ("Atendimento finalizado") E tem oficina
de DESINSTALAÇÃO (`status == 2`, medido em 20/08 -- ver `operacoes_rotina`).
Lido do cache `os_historico` (o varredor relê as situações; a ponte grava a do
card) a cada 15 min -- pega o card movido no painel E a OS mudada direto no
Harmonit, sem tocar a rota da ponte (cercada de travas por texto).

🚨 LINHA DE BASE: na PRIMEIRA passada, toda OS que já estava finalizada com
desinstalação é só ANOTADA (`retirada_weso_base`) e nunca tocada -- a regra vale
para o que chega daqui para a frente, não reescreve o histórico (15 OS em 09/12).

🚨 INTERRUPTOR `retirada_weso_ativa` NASCE DESLIGADO. Desligado, a passada só
registra `simulada` ("seria devolvido ao estoque") e NÃO chama a WESO. Ligado,
as simuladas também são feitas. Erro da WESO não trava nada: vira `erro` no
registro e é tentado de novo na passada seguinte, até `TETO_TENTATIVAS`.
"""
import asyncio
import json
import logging
from datetime import datetime, timezone

from .. import rotinas, storage
from . import operacoes_equipamentos as eqp

log = logging.getLogger("fpsl.retirada_weso")

FLAG = "retirada_weso_ativa"
SITUACAO_FINALIZADO = 15694
STATUS_DESINSTALACAO = 2
INTERVALO = 15 * 60
TETO_TENTATIVAS = 5
FINAIS = ("liberado", "ja_em_estoque", "sem_rastreador", "desistiu")


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _criar(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS retirada_weso_base (
            numero_os  INTEGER PRIMARY KEY,
            marcado_em TEXT NOT NULL
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS retirada_weso_registro (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_os     INTEGER NOT NULL,
            placa         TEXT    NOT NULL,
            rastreador_id INTEGER,
            acao          TEXT    NOT NULL,
            detalhe       TEXT,
            por           TEXT    NOT NULL,
            criado_em     TEXT    NOT NULL
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_retirada_os "
                 "ON retirada_weso_registro(numero_os, placa)")


def _placas_de_retirada(oficinas_json: str | None) -> list[str]:
    try:
        oficinas = json.loads(oficinas_json or "[]")
    except (ValueError, TypeError):
        return []
    vistas: list[str] = []
    for o in oficinas if isinstance(oficinas, list) else []:
        if isinstance(o, dict) and o.get("status") == STATUS_DESINSTALACAO:
            p = str(o.get("veiculoPlaca") or "").strip()
            if p and p not in vistas:
                vistas.append(p)
    return vistas


def _ler_estado() -> tuple[set, list, dict]:
    """(base, candidatas, histórico por (os, placa)) -- uma leitura só."""
    with storage._connect() as conn:
        _criar(conn)
        base = {r[0] for r in conn.execute("SELECT numero_os FROM retirada_weso_base")}
        cand = [(n, _placas_de_retirada(j)) for n, j in conn.execute(
            "SELECT numero_os, oficinas_json FROM os_historico WHERE situacao_id = ?",
            (SITUACAO_FINALIZADO,))]
        hist: dict = {}
        for n, p, a in conn.execute(
                "SELECT numero_os, placa, acao FROM retirada_weso_registro ORDER BY id"):
            hist.setdefault((n, p), []).append(a)
    return base, [(n, ps) for n, ps in cand if ps], hist


def _anotar_base(numeros: list[int]) -> None:
    with storage._connect() as conn:
        _criar(conn)
        conn.executemany("INSERT OR IGNORE INTO retirada_weso_base VALUES (?, ?)",
                         [(n, _agora()) for n in numeros])


def _registrar(numero_os, placa, rid, acao, detalhe, por) -> None:
    with storage._connect() as conn:
        _criar(conn)
        conn.execute("INSERT INTO retirada_weso_registro (numero_os, placa, rastreador_id, "
                     "acao, detalhe, por, criado_em) VALUES (?,?,?,?,?,?,?)",
                     (numero_os, placa, rid, acao, detalhe, por, _agora()))


async def _uma_placa(numero_os: int, placa: str, ativa: bool, por: str) -> str:
    lidos = await eqp.dados_das_placas([placa])
    rid = (lidos.get(eqp._chave(placa)) or {}).get("rastreador_id")
    if not rid:
        acao, det = "sem_rastreador", "o veículo já não tem rastreador na WESO"
    elif not ativa:
        acao, det = "simulada", f"seria devolvido ao estoque (rastreador {rid}); interruptor desligado"
    elif await eqp._situacao_do_rastreador(rid) == eqp.SITUACAO_LIVRE:
        acao, det = "ja_em_estoque", f"rastreador {rid} já estava em Estoque"
    elif await eqp._mudar_situacao(rid, eqp.SITUACAO_LIVRE):
        acao, det = "liberado", f"rastreador {rid} -> Estoque, confirmado relendo"
    else:
        acao, det = "erro", f"o rastreador {rid} não voltou para Estoque"
    await asyncio.get_running_loop().run_in_executor(
        None, _registrar, numero_os, placa, rid, acao, det, por)
    return acao


async def rodar(por: str = "rotina") -> dict:
    """Uma passada. Nunca levanta: erro de uma placa vira registro."""
    loop = asyncio.get_running_loop()
    base, cand, hist = await loop.run_in_executor(None, _ler_estado)
    if not base and cand and not hist:
        # Primeira passada: anota o que já estava finalizado e não toca.
        await loop.run_in_executor(None, _anotar_base, [n for n, _ in cand])
        return {"linha_de_base": len(cand), "feitas": 0, "erros": 0}
    if not base:
        # Base vazia e nada finalizado: marca a passada para a próxima não
        # tratar o que entrar como "histórico".
        await loop.run_in_executor(None, _anotar_base, [0])
    ativa = (await storage.get_config(FLAG, "0")) in ("1", "true", "sim")
    feitas = erros = 0
    for numero, placas in cand:
        if numero in base:
            continue
        for placa in placas:
            h = hist.get((numero, placa), [])
            if any(a in FINAIS for a in h):
                continue
            if "simulada" in h and not ativa:
                continue
            if h.count("erro") >= TETO_TENTATIVAS:
                continue
            try:
                acao = await _uma_placa(numero, placa, ativa, por)
            except Exception as exc:  # noqa: BLE001 -- a WESO não derruba a passada
                log.exception("retirada_weso: OS %s placa %s", numero, placa)
                await loop.run_in_executor(None, _registrar, numero, placa, None,
                                           "erro", f"erro inesperado: {exc}", por)
                acao = "erro"
            feitas += acao in ("liberado", "ja_em_estoque", "sem_rastreador", "simulada")
            erros += acao == "erro"
    return {"linha_de_base": 0, "feitas": feitas, "erros": erros, "ativa": ativa}


async def registro(limite: int = 300) -> list[dict]:
    def _run():
        with storage._connect() as conn:
            _criar(conn)
            cols = ("id", "numero_os", "placa", "rastreador_id", "acao", "detalhe", "por", "criado_em")
            return [dict(zip(cols, r)) for r in conn.execute(
                f"SELECT {', '.join(cols)} FROM retirada_weso_registro ORDER BY id DESC LIMIT ?",
                (limite,))]
    return await asyncio.get_running_loop().run_in_executor(None, _run)


async def loop_retirada():
    """A cada 15 min, depois de o varredor de OS ter rodado ao menos uma vez."""
    await asyncio.sleep(600)
    while True:
        resultado = "nada a fazer"
        try:
            r = await rodar()
            resultado = (f"linha de base: {r['linha_de_base']} OS" if r["linha_de_base"]
                         else f"{r['feitas']} feitas, {r['erros']} com erro"
                              f"{'' if r.get('ativa') else ' (simulação)'}")
        except Exception as exc:  # noqa: BLE001
            log.exception("retirada_weso: a passada falhou inteira")
            resultado = f"ERRO: {exc}"
        await rotinas.marcar("retirada_weso", resultado)
        await asyncio.sleep(INTERVALO)
