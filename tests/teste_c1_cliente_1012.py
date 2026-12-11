"""C1 (10/12/2026) — o cliente do Financeiro: competência, "cobrar" e termos.

Mockups 1 e 2 aprovados por ele em 10/12. Banco TEMPORÁRIO (nunca o
`data/fpsl.db`), rotas CHAMADAS de verdade, autenticação pela dependência folha
(o `requer_aba` real roda) -- o padrão do `teste_car_router`.

🚨 Escrito ANTES do código: sem `painel/c1_cliente_1012.py` e sem as rotas, o
import falha e o bloco inteiro reprova.

Roda na VPS:  venv/bin/python tests/teste_c1_cliente_1012.py
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="c1_cliente_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.painel import auth as _auth  # noqa: E402
from fpsl_weso.painel import car_tabelas, carteira_tabelas, contratos_tabelas  # noqa: E402

ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


try:
    from fpsl_weso.painel import c1_cliente_1012 as c1  # noqa: E402
    from fpsl_weso.painel.routers import c1_cliente_1012_router as rota  # noqa: E402
except Exception as e:  # o vermelho de antes do código
    checar("o módulo e as rotas do C1 existem", True, repr(e))
    print(f"\n{ok} OK, {len(falhas)} falhas")
    sys.exit(1)

CNPJ = "07098192000160"
OUTRO = "11222333000181"
COMP = "2026-11"
P = "/painel/api/car/cliente-1012"
AGORA = "2026-10-13T00:00:00+00:00"


def semear():
    with sqlite3.connect(DB) as conn:
        contratos_tabelas.criar(conn)
        contratos_tabelas.migrar(conn)
        car_tabelas.criar(conn)
        car_tabelas.migrar(conn)
        carteira_tabelas.criar(conn)
        carteira_tabelas.migrar(conn)
        for cnpj, nome in ((CNPJ, "MOTO HELP ENTREGAS RAPIDAS LTDA"), (OUTRO, "ZZ OUTRO")):
            conn.execute("INSERT INTO contrato_cliente (cnpj, nome, nome_fonte, atualizado_em) "
                         "VALUES (?,?,?,?)", (cnpj, nome, "carga", AGORA))
        termos = ((1, CNPJ, "8711", "MOVISAT", "CONTRATO"),
                  (2, CNPJ, "8810", "MOVISAT", "RESCISAO"),
                  (3, CNPJ, "246", "MOVISAT", "CONTRATO"),
                  (4, CNPJ, "246", "INSTITUTO", "CONTRATO"),
                  (5, OUTRO, "9999", "MOVISAT", "CONTRATO"))
        for tid, cnpj, num, emp, tipo in termos:
            conn.execute("""INSERT INTO contrato_termo (id, cnpj, numero, empresa, tipo, assinado,
                                origem, enviado_em) VALUES (?,?,?,?,?,0,'carga',?)""",
                         (tid, cnpj, num, emp, tipo, AGORA))
        evs = ((1, "BYL2170", "BYL2170", "ENTRA"), (1, "CLU3E28", "CLU3E28", "ENTRA"),
               (1, "QQQ1A11", "QQQ1A11", "ENTRA"), (2, "QQQ1A11", "QQQ1A11", "RESCINDE"),
               (1, "NOV9Z99", "NOV9Z99", "ENTRA"),
               (3, "KYQ9090", "KYQ9090", "ENTRA"), (4, "KYQ9090", "KYQ9090", "ENTRA"),
               (4, "KYQ9118", "KYQ9118", "ENTRA"),
               (5, "OUT1A11", "OUT1A11", "ENTRA"))
        for tid, k, t, acao in evs:
            conn.execute("""INSERT INTO contrato_evento (termo_id, placa_chave, placa_texto, acao,
                                fonte, criado_em) VALUES (?,?,?,?,'assinado',?)""",
                         (tid, k, t, acao, AGORA))
        for cnpj, k, t, sit, tv in ((CNPJ, "BYL2170", "BYL2170", "ATIVA", "8711"),
                                    (CNPJ, "CLU3E28", "CLU3E28", "ATIVA", "8711"),
                                    (CNPJ, "QQQ1A11", "QQQ1A11", "RESCINDIDA", "8810"),
                                    (CNPJ, "NOV9Z99", "NOV9Z99", "ATIVA", "8711"),
                                    (CNPJ, "KYQ9090", "KYQ9090", "ATIVA", "246"),
                                    (CNPJ, "KYQ9118", "KYQ9118", "ATIVA", "246"),
                                    (OUTRO, "OUT1A11", "OUT1A11", "ATIVA", "9999")):
            conn.execute("""INSERT INTO contrato_placa (cnpj, placa_chave, placa_texto, situacao,
                                termo_vigente, calculado_em) VALUES (?,?,?,?,?,?)""",
                         (cnpj, k, t, sit, tv, AGORA))
        # a planilha: 2 cobráveis do contrato, 1 "(RD)" fora do contrato, 1 sem
        # placa e 1 encerrada; o valor como veio ('81,9055' testa os centavos)
        linhas = (("8711", "BYL2170", "BYL 2170", "74", "79,9", "COBRAVEL", None),
                  ("8711", "CLU3E28", "CLU 3E28", "73", "81,9055", "COBRAVEL", None),
                  ("8711", "CUB0764", "CUB 0764 (RD)", "70", "79,9", "COBRAVEL", "nao_existe_na_ctr"),
                  ("8711", "", "(em branco)", "60", "84,9", "COBRAVEL", "sem_placa"),
                  ("8711", "ZZZ0A00", "ZZZ 0A00", "50", "79,9", "ENCERRADA", None),
                  ("9999", "OUT1A11", "OUT 1A11", "1", "10,00", "COBRAVEL", None))
        for num, k, t, item, v, sit, res in linhas:
            cnpj = OUTRO if num == "9999" else CNPJ
            conn.execute("""INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto,
                                placa_tipo, item, valor_vigente, situacao, reservado,
                                reservado_motivo, fonte, por, criado_em)
                            VALUES (?,?,?,?,'placa_br',?,?,?,?,?,'planilha','carga',?)""",
                         (cnpj, num, k, t, item, v, sit, 1 if res else 0, res, AGORA))
        for num, k, item, acao, comp in (("8711", "BYL2170", "74", "ENTRA", "2026-04"),
                                         ("8711", "CLU3E28", "73", "ENTRA", "2026-11"),
                                         ("8711", "ZZZ0A00", "50", "ENTRA", "2026-04"),
                                         ("8711", "ZZZ0A00", "50", "SAI", "2026-11")):
            conn.execute("""INSERT INTO carteira_ficha (cnpj, numero, placa_chave, item, acao,
                                competencia, fonte, por, criado_em)
                            VALUES (?,?,?,?,?,?,'planilha','carga',?)""",
                         (CNPJ, num, k, item, acao, comp, AGORA))
        conn.commit()


semear()
app = FastAPI()
app.include_router(rota.router)
app.dependency_overrides[_auth.get_usuario_painel] = lambda: {"login": "zz_teste_c1", "owner": True}
c = TestClient(app)

print("\n[0] o banco é o temporário e as rotas herdam a tranca da aba")
checar("DB_PATH é o temporário", DB, storage.DB_PATH)
checar("o router tem as 5 rotas", 5, len(rota.router.routes))
checar("a tranca é do router (vale para toda rota)", True, any(
    getattr(d.dependency, "__qualname__", "").startswith("requer_aba")
    for d in rota.router.dependencies))

print("\n[1] a competência: as linhas da planilha + as placas só do contrato")
r = c.get(f"{P}/{CNPJ}", params={"competencia": COMP})
checar("200", 200, r.status_code)
d = r.json()
por = {(l["placa"]): l for l in d["placas"]}
checar("o nome do cliente vem junto", "MOTO HELP ENTREGAS RAPIDAS LTDA", d["nome"])
checar("BYL 2170: Ativa, cobrar ligado, R$ 79,90", ("Ativa", True, "79,90"),
       (por["BYL 2170"]["situacao"], por["BYL 2170"]["cobrar"], por["BYL 2170"]["valor"]))
checar("BYL 2170 entrou em 04/2026", "2026-04", por["BYL 2170"]["entrou"])
checar("CUB 0764 (RD): na planilha, fora do contrato, e cobra", ("Na planilha, fora do contrato", True),
       (por["CUB 0764 (RD)"]["situacao"], por["CUB 0764 (RD)"]["cobrar"]))
checar("a linha sem placa aparece e cobra", ("Linha da planilha sem placa", True),
       (por["(em branco)"]["situacao"], por["(em branco)"]["cobrar"]))
checar("a encerrada não cobra e diz quando saiu", ("Encerrada", False, "2026-11", None),
       (por["ZZZ 0A00"]["situacao"], por["ZZZ 0A00"]["cobrar"], por["ZZZ 0A00"]["saiu"],
        por["ZZZ 0A00"]["valor"]))
checar("a rescindida do contrato: sem valor, não cobra, saiu pelo termo 8810",
       ("Rescindida", False, None, "termo 8810"),
       (por["QQQ1A11"]["situacao"], por["QQQ1A11"]["cobrar"], por["QQQ1A11"]["valor"],
        por["QQQ1A11"]["saiu"]))
checar("a ativa só do contrato aparece, sem valor e sem cobrar",
       ("No contrato, fora da planilha", False, None),
       (por["NOV9Z99"]["situacao"], por["NOV9Z99"]["cobrar"], por["NOV9Z99"]["valor"]))
checar("o outro cliente não vaza", False, "OUT 1A11" in por)
res = d["resumo"]
checar("saldo líquido = placas ainda no contrato (5)", 5, res["saldo_liquido"])
checar("entraram em 11/2026: 1", 1, res["entraram"])
checar("saíram em 11/2026: 1", 1, res["sairam"])
checar("com cobrar ligado: 4", 4, res["com_cobrar"])
# 79,90 + 81,91 (81,9055 arredondado) + 79,90 + 84,90 = 326,61 -- em centavos inteiros
checar("valor mensal somado em centavos", "326,61", res["valor"])

print("\n[2] marcar sem a tabela instalada recusa, com a frase")
r = c.post(f"{P}/{CNPJ}/cobrar", json={"numero": "8711", "placa_chave": "BYL2170", "item": "74",
                                       "cobrar": False, "competencia": COMP})
checar("400", 400, r.status_code)
checar("e diz o porquê", True, "não foi instalada" in r.text)
checar("a leitura avisa que a marcação não está disponível", False,
       c.get(f"{P}/{CNPJ}", params={"competencia": COMP}).json()["marcacao_disponivel"])

print("\n[3] com a tabela: desligar grava quem e quando, e a soma acompanha")
with sqlite3.connect(DB) as conn:
    c1.criar(conn)
    c1.criar(conn)  # idempotente
    conn.commit()
r = c.post(f"{P}/{CNPJ}/cobrar", json={"numero": "8711", "placa_chave": "BYL2170", "item": "74",
                                       "cobrar": False, "competencia": COMP})
checar("200", 200, r.status_code)
j = r.json()
checar("gravou", True, j["gravou"])
checar("a linha relida está desligada, por quem marcou", (False, "zz_teste_c1"),
       (j["linha"]["cobrar"], (j["linha"]["marcacao"] or {}).get("por")))
checar("a soma tirou os R$ 79,90", "246,71", j["resumo"]["valor"])
r = c.post(f"{P}/{CNPJ}/cobrar", json={"numero": "8711", "placa_chave": "BYL2170", "item": "74",
                                       "cobrar": False, "competencia": COMP})
checar("repetir o mesmo estado não grava de novo", False, r.json()["gravou"])
h = c.get(f"{P}/{CNPJ}/cobrar/historico",
          params={"numero": "8711", "placa_chave": "BYL2170", "item": "74"}).json()["historico"]
checar("o histórico tem 1 marcação", 1, len(h))
checar("a marcação não é retroativa: 10/2026 segue cobrando", True,
       {l["placa"]: l for l in c.get(f"{P}/{CNPJ}", params={"competencia": "2026-10"})
        .json()["placas"]}["BYL 2170"]["cobrar"])
checar("e vale para a frente: 12/2026 desligada", False,
       {l["placa"]: l for l in c.get(f"{P}/{CNPJ}", params={"competencia": "2026-12"})
        .json()["placas"]}["BYL 2170"]["cobrar"])
r = c.post(f"{P}/{CNPJ}/cobrar", json={"numero": "", "placa_chave": "NOV9Z99", "item": "",
                                       "cobrar": True, "competencia": COMP})
checar("ligar a placa só do contrato grava", (200, True), (r.status_code, r.json()["linha"]["cobrar"]))
checar("e ela entra no 'com cobrar', sem inventar valor", (4, 1),
       (r.json()["resumo"]["com_cobrar"], r.json()["resumo"]["com_cobrar_sem_valor"]))
r = c.post(f"{P}/{CNPJ}/cobrar", json={"numero": "9999", "placa_chave": "OUT1A11", "item": "1",
                                       "cobrar": False, "competencia": COMP})
checar("linha de outro cliente é recusada", 400, r.status_code)
r = c.post(f"{P}/{CNPJ}/cobrar", json={"numero": "8711", "placa_chave": "BYL2170", "item": "74"})
checar("sem 'cobrar' é recusado", 400, r.status_code)
with sqlite3.connect(DB) as conn:
    checar("linhas_desligadas() entrega a linha para a pré-fatura", True,
           (CNPJ, "8711", "BYL2170", "74") in c1.linhas_desligadas(conn, COMP))

print("\n[4] os termos: tipo, par MOVISAT/INSTITUTO contado uma vez, saldo por termo")
d = c.get(f"{P}/{CNPJ}/termos").json()
t = {(x["numero"], x["empresa"]): x for x in d["termos"]}
checar("4 termos do cliente, na ordem do número", ["246", "246", "8711", "8810"],
       [x["numero"] for x in d["termos"]])
checar("tipo legível", ("Contrato", "Rescisão"), (t[("8711", "MOVISAT")]["tipo"], t[("8810", "MOVISAT")]["tipo"]))
checar("o 246 MOVISAT conta as placas dos dois (2)", 2, t[("246", "MOVISAT")]["placas"])
checar("o 246 INSTITUTO aponta o par e conta 0", (0, "246"),
       (t[("246", "INSTITUTO")]["placas"], t[("246", "INSTITUTO")]["par_numero"]))
checar("o 8711: entraram 4, 1 saiu depois, saldo 3", 3, t[("8711", "MOVISAT")]["placas"])
r = c.get(f"{P}/{CNPJ}/termos/1", params={"competencia": COMP})
checar("o termo aberto: 200", 200, r.status_code)
j = r.json()
checar("entraram 4, saíram 1 pelo 8810, saldo 3", (4, 1, ["8810"], 3),
       (j["entraram"], j["sairam"], j["sairam_por"], j["saldo"]))
pl = {x["placa"]: x for x in j["placas"]}
checar("a placa que saiu diz por qual termo", "8810", pl["QQQ1A11"]["saiu_termo"])
checar("o valor do termo soma só as do saldo com cobrar (81,91; BYL desligada)", "81,91", j["valor"])
checar("termo de outro cliente: 404", 404, c.get(f"{P}/{CNPJ}/termos/5").status_code)
checar("CNPJ que não existe: 404", 404, c.get(f"{P}/22333444000155").status_code)

print(f"\n{'=' * 60}\n{ok} OK, {len(falhas)} falhas")
for f in falhas:
    print(f"  - {f}")
sys.exit(1 if falhas else 0)
