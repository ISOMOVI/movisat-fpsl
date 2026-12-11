import asyncio
import logging
import secrets
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fpsl_weso.client import start_client, stop_client
from fpsl_weso.harmonit_client import start_harmonit_client, stop_harmonit_client
from fpsl_weso.datascope_client import start_datascope_client, stop_datascope_client
from fpsl_weso.routers import clientes, simcards, rastreadores, veiculos, admin
from fpsl_weso.routers import os_ponte, pagamento_ponte, cadastro_ponte
from fpsl_weso.painel.routers import login_router, os_router as painel_os_router
from fpsl_weso.painel.routers import harmonit_hist_router as painel_harmonit_hist_router
from fpsl_weso.painel.routers import usuarios_router as painel_usuarios_router
from fpsl_weso.painel.routers import os_scan_router as painel_os_scan_router
from fpsl_weso.painel import operacoes_rotina as painel_operacoes_rotina
from fpsl_weso.painel import retirada_weso as painel_retirada_weso
from fpsl_weso.painel.routers import retirada_router as painel_retirada_router
# painel_clientes_router e painel_placas_router saíram no expurgo F7 (02/10).
# Aba Operações (OPR_1.1) — router próprio, sem depender dos dois que
# vão ser desmontados. Ver docs/fpsl/28_Operacoes.md.
from fpsl_weso.painel.routers import operacoes_router as painel_operacoes_router
# 🚨 PÚBLICO por link, fora do /painel: o quadro de demandas não exige conta.
from fpsl_weso.painel.routers import demandas_router
from fpsl_weso import demandas as quadro_demandas
from fpsl_weso.painel.auth import seed_admin_inicial
from fpsl_weso.services import onboarding
from fpsl_weso.services.sync_inadimplencia import loop_inadimplencia
from fpsl_weso.services.conferencia_fechamento import loop_conferencia_fechamento
from fpsl_weso.services.contratos_auditoria import loop_contratos_auditoria
from fpsl_weso.services.sync_tecnicos import loop_sync_tecnicos
from fpsl_weso.services.sync_tipos_os import loop_sync_tipos_os
from fpsl_weso.services.sync_faturado import loop_sync_faturado
from fpsl_weso.painel.routers import conferencia_fechamento_router as painel_conferencia_fechamento_router
from fpsl_weso.painel.routers import contratos_router as painel_contratos_router
from fpsl_weso.painel.routers import car_router as painel_car_router
from fpsl_weso.painel.routers import receita_router as painel_receita_router
from fpsl_weso.painel.routers import cobranca_regras_router as painel_cobranca_regras_router
from fpsl_weso.painel.routers import gastos_router as painel_gastos_router
# 🆕 09/12: o Estoque (telas no MoviZap, EST_1.x). Doc: docs/fpsl/36_Estoque.md
from fpsl_weso.painel.routers import estoque_router as painel_estoque_router
from fpsl_weso.painel.estoque import loop_espelho as loop_espelho_estoque
from fpsl_weso.painel.routers import cadastros_router as painel_cadastros_router
from fpsl_weso import storage

log = logging.getLogger("fpsl")


class MascararSegredoDaQueryString(logging.Filter):
    """Tira segredo da query string da linha de acesso ANTES de ela ir ao disco.

    🚨 O `code` DO OAUTH DO GOOGLE ESTAVA INDO INTEIRO PARA O JOURNAL. Medido em
    18/08: 37 entradas; em 19/08 ainda havia 31 no journal vivo (o resto saiu na
    rotacao). E a mesma classe do incidente de 12/08 no MoviZap, onde o segredo
    do webhook do Evolution foi para o disco 2.527 vezes em 24 h.

    ⚠️ O RISCO AQUI E MENOR, e vale dizer por que: o `code` e de uso unico e
    expira em ~10 min, entao um journal antigo nao autentica ninguem. O que
    justifica o filtro nao e o dano provavel -- e o habito. Segredo em log e
    algo que so se conserta antes de acontecer.

    🚨 POR QUE UM FILTRO E NAO UM MIDDLEWARE: quem escreve esta linha e o
    `uvicorn.access`, que nao passa pelo middleware da aplicacao. Em 12/08
    tentou-se resolver no middleware e o segredo continuou saindo.

    ⚠️ REESCREVE `record.args`, NAO A MENSAGEM FORMATADA. O `uvicorn.access`
    guarda os campos separados (`%s - "%s %s HTTP/%s" %d`) e so os junta na
    hora de escrever; mexer na mensagem final nao pega nada. Foi assim que o
    MoviZap resolveu, e o formato e o mesmo.

    ⚠️ NAO ALCANCA O `access.log` DO NGINX, que registra a mesma linha e exige
    root. No FPSL isso hoje nao e problema: a entrada pelo Google chega pelo
    nginx do MoviZap, que ja tem `log_format` mascarado desde 12/08.
    """

    # Nomes de parametro cujo VALOR nunca pode ir ao disco. `state` entra
    # junto: e o anti-CSRF do fluxo, e vale a mesma regra.
    SENSIVEIS = ("code", "state", "id_token", "access_token", "refresh_token")

    def _limpar(self, caminho: str) -> str:
        if "?" not in caminho:
            return caminho
        rota, _, consulta = caminho.partition("?")
        partes = []
        for par in consulta.split("&"):
            nome, sep, _valor = par.partition("=")
            if sep and nome in self.SENSIVEIS:
                partes.append(f"{nome}=<mascarado>")
            else:
                partes.append(par)
        return rota + "?" + "&".join(partes)

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if not isinstance(args, tuple):
            return True
        limpos = tuple(
            self._limpar(a) if isinstance(a, str) and "?" in a else a
            for a in args
        )
        if limpos != args:
            record.args = limpos
        return True


# Vale para o logger do uvicorn e para o do gunicorn, conforme quem sobe o
# processo -- registrar nos dois e barato e nao depende de lembrar qual e.
for _nome in ("uvicorn.access", "gunicorn.access"):
    logging.getLogger(_nome).addFilter(MascararSegredoDaQueryString())


# ── O FPSL passa a ter onde deixar rastro (16/10/2026) ───────────────────────
#
# 🚨 ATÉ HOJE O `logger.info` DAS ROTINAS NÃO IA A LUGAR NENHUM. Sem
# `basicConfig`/`dictConfig`, o uvicorn configura só os loggers DELE, e o
# `lastResort` do Python mostra WARNING para cima. Resultado medido: `resync-os`
# loga toda passada e não havia uma linha dele em parte alguma. Depois do
# reinício de 16/10 (manutenção de emergência da Hostinger), provar que os
# laços tinham voltado exigiu ler carimbo de escrita de outras tabelas.
#
# ⚠️ ROTAÇÃO DENTRO DO PROCESSO, de propósito. O `/etc/logrotate.d/claude-logs`
# cobre `movizap_*.log` e nomes fixos -- `fpsl.log` não casa com nenhum -- e a
# própria documentação dele avisa que dois rotacionadores no mesmo arquivo
# brigam pelo inode. Foi por isso que os logs do pm2 ficaram de fora de lá.
#
# ⚠️ NÃO TOCA NOS LOGGERS DO UVICORN: eles seguem indo para o journal. Trazer o
# `uvicorn.access` para cá duplicaria em disco cada requisição do painel.
#
# 🚨 OS DOIS NOMES DE RAIZ, porque o projeto usa os dois: metade dos módulos faz
# `getLogger("fpsl.algo")` e a outra metade `getLogger(__name__)`, que dá
# `fpsl_weso.algo`. Pendurar em um só deixaria metade das rotinas calada --
# exatamente o defeito que este bloco existe para fechar.
#
# 🚨 O FILTRO VEM JUNTO. A chave da WESO viaja na query string, e até aqui a
# única proteção era o httpx estar em WARNING (`fpsl_weso/logger.py`). Com
# arquivo em INFO eu quero as duas travas, não uma.
#
# ⚠️ `fpsl.requests` não é afetado: tem handler próprio e `propagate = False`.
ARQUIVO_LOG = Path("/home/claude/logs/fpsl.log")
_handler_fpsl = RotatingFileHandler(
    ARQUIVO_LOG, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
_handler_fpsl.setFormatter(
    logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
_handler_fpsl.addFilter(MascararSegredoDaQueryString())
for _raiz in ("fpsl", "fpsl_weso"):
    _log_raiz = logging.getLogger(_raiz)
    _log_raiz.addHandler(_handler_fpsl)
    _log_raiz.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    storage.init_db()
    await seed_admin_inicial()
    # Cria o esquema e a semente do quadro de demandas. Idempotente.
    quadro_demandas.preparar()
    await start_client()
    await start_harmonit_client()
    await start_datascope_client()
    asyncio.create_task(loop_inadimplencia())
    asyncio.create_task(painel_os_scan_router.loop_scan_os())
    asyncio.create_task(painel_os_scan_router.loop_resync_os())
    # 🔵 08/12/2026: as OS ABERTAS relidas a cada 30 min no horário de
    # trabalho -- o painel da Operação deixava de ver por até 12 h a situação
    # mudada direto no Harmonit. Ver `loop_reler_abertas`.
    asyncio.create_task(painel_os_scan_router.loop_reler_abertas())
    # A rotina da aba Operacoes: os quatro casos que terminam o
    # que a etapa 4 deixou pendente. Ela LE o que o varredor
    # acima ja guardou -- por isso entra depois dele.
    asyncio.create_task(painel_operacoes_rotina.loop_rotina())
    # 🆕 09/12 (E1): OS de retirada finalizada -> rastreador ao estoque na WESO.
    # Interruptor `retirada_weso_ativa` nasce DESLIGADO (só simula).
    asyncio.create_task(painel_retirada_weso.loop_retirada())
    # Conferência de Fechamento (Painel Financeiro, 29/09): também lê o que
    # o varredor de OS guardou, então entra depois dele também.
    asyncio.create_task(loop_conferencia_fechamento())
    # Auditoria da Gestão de Contratos (CTR_1.1, 13/10). 🚨 NASCE DESLIGADA: o
    # laço sobe sempre, mas relê a flag `contratos_auditoria_ativa` a cada
    # volta e só roda se ela estiver ligada -- o interruptor está na própria
    # tela da rotina. Não depende do varredor de OS: compara contrato × cache
    # da WESO.
    asyncio.create_task(loop_contratos_auditoria())
    asyncio.create_task(loop_sync_tecnicos())
    # 🆕 21/10, ponta 1 do plano de Agendamentos: o dicionário de nomes de
    # tipo de OS, para o cabeçalho da mensagem que sai para o cliente. 1×/dia,
    # como o sync de técnicos -- nome de tipo muda em cadastro, não em
    # operação, e consultar o Harmonit por mensagem poria a tela do operador
    # na frente de uma rota lenta.
    asyncio.create_task(loop_sync_tipos_os())
    # ⛔ 09/12: `loop_atualizar_cartoes` saiu com a FIN_2.1 (extinta).
    # 🆕 30/10, bloco F1 da `CAR_1.1`: o espelho do que o Harmonit JÁ fatura.
    # 🚨 NASCE DESLIGADO (`faturado_sync_ativa`), com interruptor e botão na
    # própria tela de Contas a Receber. É o 10º laço, e só faz `GET` -- a API
    # financeira do Harmonit é 100% leitura.
    asyncio.create_task(loop_sync_faturado())
    # 🆕 09/12: espelho do estoque do Harmonit (SÓ LEITURA, 1×/dia). Nasce
    # DESLIGADO (`estoque_config.espelho_ativo`); o laço relê a cada volta.
    asyncio.create_task(loop_espelho_estoque())
    yield
    await stop_datascope_client()
    await stop_harmonit_client()
    await stop_client()


app = FastAPI(
    title="FPSL WESO",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

@app.middleware("http")
async def identificar_requisicao(request: Request, call_next):
    """Da um id curto a cada requisicao e devolve no header.

    Espelha o middleware do MoviZap (`movizap/main.py`, em producao desde
    12/08). E esse id que a barra de status mostra: no suporte, o que se
    procura no journal nao e "a tela de placas por volta das 14h" -- e AQUELA
    requisicao. So loga o que interessa (lento ou com erro), para nao repetir
    no journal o que o uvicorn ja escreve.
    """
    req_id = secrets.token_hex(2)
    request.state.req_id = req_id
    inicio = time.perf_counter()
    try:
        resposta = await call_next(request)
    except Exception:
        log.exception("req=%s %s %s", req_id, request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno.", "req_id": req_id},
            headers={"X-Request-Id": req_id},
        )
    ms = (time.perf_counter() - inicio) * 1000
    resposta.headers["X-Request-Id"] = req_id
    # 🆕 08/12/2026: as TELAS e os ESTÁTICOS do painel saem com `no-cache`.
    # 🚨 Sem `Cache-Control`, só com `Last-Modified`, o navegador escolhe
    # sozinho guardar a página por horas (cache heurístico): ele publicou 12
    # telas novas e viu as velhas -- "as telas não mudaram nada no FPSL".
    # `no-cache` não é "não guarde": é "pergunte antes de usar". Com o ETag que
    # o servidor já manda, o que não mudou volta 304, sem corpo.
    caminho = request.url.path
    if (request.method == "GET" and caminho.startswith("/painel")
            and not caminho.startswith("/painel/api")
            and "cache-control" not in resposta.headers):
        resposta.headers["Cache-Control"] = "no-cache"
    if ms > 1000 or resposta.status_code >= 400:
        log.info("req=%s %s %s -> %s em %.0fms",
                 req_id, request.method, request.url.path, resposta.status_code, ms)
    return resposta


app.include_router(clientes.router)
app.include_router(simcards.router)
app.include_router(rastreadores.router)
app.include_router(veiculos.router)
app.include_router(onboarding.router)
# 21/10: leitura de OS para o MoviZap (agendamento). 🚨 Autenticada por segredo
# compartilhado, NÃO por sessão: toda rota do painel exige `requer_aba`, e
# chamada servidor-a-servidor não tem cookie. Ver o topo de `os_ponte.py`.
app.include_router(os_ponte.router)
# 🔵 18/11: a ponte de **Serviço dos Técnicos** — a aba 2 do Financeiro
# do MoviZap. Mesma chave e mesma guarda da de cima: servidor-a-servidor.
# 🚨 NENHUMA ROTA DELA FALA COM O HARMONIT: tudo sai do cache e das
# tabelas da frente. 🔵 *"É possível fazer tudo no FPSL com as rotas e
# etc, mas o painel é aqui."*
app.include_router(pagamento_ponte.router)
# 09/12: a mescla do Cadastro -- o MoviZap le as entidades (so leitura).
app.include_router(cadastro_ponte.router)
app.include_router(admin.router)
app.include_router(login_router.router)
app.include_router(painel_os_router.router)
app.include_router(painel_harmonit_hist_router.router)
app.include_router(painel_usuarios_router.router)
app.include_router(painel_os_scan_router.router)
app.include_router(painel_operacoes_router.router)
app.include_router(demandas_router.router)
app.include_router(painel_conferencia_fechamento_router.router)
app.include_router(painel_retirada_router.router)  # 🆕 09/12, E1
# ⛔ 09/12: o roteador `/painel/api/fechamento` saiu com a FIN_2.1 (extinta).
app.include_router(painel_contratos_router.router)
app.include_router(painel_car_router.router)
# 🆕 03/12: o modulo Cadastros. 🚨 AQUI MORA A PRIMEIRA ESCRITA DO FPSL NO
# HARMONIT (E1) -- 🔵 *"a escrita de volta ja sobe, mas nasce desligada"*,
# decisao dele de 03/12. Ela NASCE DESLIGADA, o interruptor exige a permissao
# `config`, e a prova de que uma atualizacao atualizou e o TOTAL DA BASE antes
# e depois, nunca o HTTP 200 (27/07: um `PUT` com 200 criou 88 veiculos).
# A regra inteira esta em `painel/cadastro_harmonit.py`.
app.include_router(painel_cadastros_router.router)
# 🆕 02/12: as duas abas novas do dinheiro. DOIS routers, permissoes
# diferentes (`receita` e `cobranca`): ver a receita e mexer na
# inadimplencia sao poderes diferentes.
app.include_router(painel_receita_router.router)
app.include_router(painel_receita_router.router_cobranca)
# 🆕 09/12 (E6/E7): Regras de Cobrança e Gastos -- telas COB_2.1 e FIN_3.1
# no MoviZap, pela ponte. As regras GUARDAM, não disparam.
app.include_router(painel_cobranca_regras_router.router)
app.include_router(painel_gastos_router.router)
app.include_router(painel_estoque_router.router)
# 🆕 10/12: entrega de C (mockups aprovados) -- um módulo por frente.
from fpsl_weso.painel.routers import c1_cliente_1012_router as _c1_cliente_1012_router  # noqa: E402
app.include_router(_c1_cliente_1012_router.router)
from fpsl_weso.painel.routers import c2_gerar_1012_router as _c2_gerar_1012_router  # noqa: E402
app.include_router(_c2_gerar_1012_router.router)
from fpsl_weso.painel.routers import c4_operacoes_termo_1012_router as _c4_operacoes_termo_1012_router  # noqa: E402
app.include_router(_c4_operacoes_termo_1012_router.router)
from fpsl_weso.painel.routers import c6_entrar_cobranca_1012_router as _c6_entrar_cobranca_1012_router  # noqa: E402
app.include_router(_c6_entrar_cobranca_1012_router.router)
from fpsl_weso.painel.routers import c7_os_do_chamado_1012_router as _c7_os_do_chamado_1012_router  # noqa: E402
app.include_router(_c7_os_do_chamado_1012_router.router)

app.mount("/painel/static", StaticFiles(directory="frontend"), name="painel_static")


@app.get("/painel")
async def painel_login_page():
    return FileResponse("frontend/login.html")


@app.get("/painel/gerar-os")
async def painel_wizard_page():
    return FileResponse("frontend/gerar_os.html")


@app.get("/painel/usuarios")
async def painel_usuarios_page():
    return FileResponse("frontend/usuarios.html")


@app.get("/painel/vinculos")
async def painel_vinculos_page():
    return FileResponse("frontend/vinculos.html")


# ── Operações (OPR_1.1) — a aba única, em construção ─────────────────────────
# Ver `docs/fpsl/28_Operacoes.md`. Fora do menu: alcançável por URL enquanto só
# o owner deve entrar.
@app.get("/painel/operacoes")
async def painel_operacoes_page():
    return FileResponse("frontend/operacoes.html")


# ⚠️ As páginas de Gerar OS e Cadastro de Placas ficam no ar (sem menu, sem
# permissão) só enquanto os testes-espelho da Operações leem o HTML delas --
# expurgo F7, fase seguinte as apaga. O Histórico de Placas já saiu inteiro.
@app.get("/painel/cadastro-placas")
async def painel_cadastro_placas_page():
    return FileResponse("frontend/cadastro_placas.html")


@app.get("/painel/harmonit-historico")
async def painel_harmonit_hist_page():
    return FileResponse("frontend/harmonit_historico.html")


@app.get("/painel/os-historico")
async def painel_os_historico_page():
    return FileResponse("frontend/os_historico.html")


# ⚠️ MESMA ABA da aba Operações, de propósito -- quem opera precisa ver o que
# operou. Mesmo raciocínio do histórico do Cadastro de Placas acima.
@app.get("/painel/operacoes-historico")
async def painel_operacoes_historico_page():
    return FileResponse("frontend/operacoes_historico.html")


@app.get("/painel/config/telas")
async def painel_registro_telas_page():
    return FileResponse("frontend/registro_telas.html")


@app.get("/painel/config")
async def painel_config_page():
    return FileResponse("frontend/config.html")


# ── Painel Financeiro (29/09) — primeira tela: Conferência de Fechamento ────
@app.get("/painel/conferencia-fechamento")
async def painel_conferencia_fechamento_page():
    return FileResponse("frontend/conferencia_fechamento.html")


# ⛔ 09/12: a página `/painel/fechamento-tecnicos` (FIN_2.1) foi extinta.


# -- Cadastros (CAD_2.1 a CAD_2.4, 03/12) -------------------------------------
# 🆕 O MODULO QUE NAO EXISTIA. Estrutura pedida por ele em 03/12: Cadastros >
# Resumo · Empresas e Pessoas · Parceiros · Interno. As paginas sao publicas
# como todas as do painel; o que elas MOSTRAM vem de `/painel/api/cadastros`,
# atras de `requer_aba("cadastros")`.
# 🚨 A PERMISSAO `cadastros` NASCE COM ESTAS TELAS, nao antes: as listas de
# permissao do `telas.py` sao derivadas. Concediveis 7 -> 8.
@app.get("/painel/cadastros")
async def painel_cadastros_page():
    return FileResponse("frontend/cadastros.html")


# 🆕 03/12: as 3 telas de leitura do modulo Contratos (CTR_2.x).
@app.get("/painel/contratos/resumo")
async def painel_contratos_resumo_page():
    return FileResponse("frontend/contratos_resumo.html")


@app.get("/painel/contratos/movimentacao")
async def painel_contratos_movimentacao_page():
    return FileResponse("frontend/contratos_movimentacao.html")


@app.get("/painel/contratos/auditoria")
async def painel_contratos_auditoria_page():
    return FileResponse("frontend/contratos_auditoria.html")


@app.get("/painel/cadastros/empresas")
async def painel_cadastros_empresas_page():
    return FileResponse("frontend/cadastros_empresas.html")


@app.get("/painel/cadastros/parceiros")
async def painel_cadastros_parceiros_page():
    return FileResponse("frontend/cadastros_parceiros.html")


@app.get("/painel/cadastros/interno")
async def painel_cadastros_interno_page():
    return FileResponse("frontend/cadastros_interno.html")


# -- Gestao de Contratos (CTR_1.1, 13/10) -------------------------------------
@app.get("/painel/contratos")
async def painel_contratos_page():
    return FileResponse("frontend/contratos.html")


# -- Contas a Receber (CAR_1.1, 28/10) ----------------------------------------
# A pagina e publica como todas as do painel; o que ela MOSTRA vem das rotas de
# `/painel/api/car`, atras de `requer_aba("financeiro")`. Mesmo desenho da
# CTR_1.1 acima.
# 🆕 03/12 (E3): era `contas_receber`, permissao propria desde 28/10. Ele
# revogou -- *"por modulo, sem excecao"* -- e as 6 telas de dinheiro pedem a
# mesma permissao. Ver o bloco da CAR_1.1 em `painel/telas.py`.
@app.get("/painel/contas-receber")
async def painel_contas_receber_page():
    return FileResponse("frontend/contas_receber.html")


# -- Contas a Receber, tela OPERACIONAL (CAR_1.1, bloco G1, 03/11) ------------
# 🚨 SEGUNDA PAGINA DA MESMA TELA, nao tela nova: mesma permissao
# (`financeiro` desde 03/12, `contas_receber` de 03/11 a 03/12), mesmo lugar no
# menu, nenhuma entrada nova em `telas.py`.
# O motivo e decisao dele em aberto -- *"a posicao no menu"* esta na lista do
# que espera decisao desde 28/10 --, e as duas pessoas que vao usar isto chegam
# por um botao na propria carteira. A pagina da carteira continua a porta.
@app.get("/painel/contas-receber/gerar")
async def painel_contas_receber_gerar_page():
    return FileResponse("frontend/contas_receber_gerar.html")


# -- Financeiro, a RECEITA (REC_1.1, 02/12) -----------------------------------
# A pagina e publica como todas as do painel; o que ela MOSTRA vem de
# `/painel/api/receita`, atras de `requer_aba("financeiro")` desde 03/12 (E3).
# 🚨 O TITULO e "Financeiro" e nao renomeia nada: as duas telas de despesa se
# chamam "Conferencia de Fechamento" e "Fechamento Tecnicos" no menu, e so
# USAM a permissao `financeiro`. Medido antes de escolher o nome.
# ⚠️ Desde a E3 a permissao `financeiro` cobre SEIS telas, e a linha do modal
# de perfil continua se chamando "Conferencia de Fechamento" -- o titulo sai da
# PRIMEIRA tela da permissao, e as seis aparecem na chave `telas`.
@app.get("/painel/financeiro")
async def painel_financeiro_page():
    return FileResponse("frontend/financeiro.html")


# -- Cobranca (COB_1.1, 02/12) ------------------------------------------------
# 🚨 QUEM COBRA E O HARMONIT (decisao dele, 02/12). Esta tela compara e aponta;
# ela nao emite nem lanca. A rotina de inadimplencia aparece aqui DESLIGADA, e
# a rota que a liga ainda nao existe -- de proposito.
# 🆕 03/12 (E3): permissao `financeiro`. A `cobranca` propria viveu um dia.
@app.get("/painel/cobranca")
async def painel_cobranca_page():
    return FileResponse("frontend/cobranca.html")
