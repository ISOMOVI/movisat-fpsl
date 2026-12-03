"""As duas abas novas do dinheiro: Financeiro (`REC_1.1`) e Cobrança (`COB_1.1`).
02/12/2026.

🚨 ROTA NOVA PEDE REQUISIÇÃO. As três rotas são chamadas por HTTP e o corpo é
lido; contar `@router.get` provaria que eu escrevi o decorador.

🚨 E A TRANCA SE PROVA SEPARADA DA ROTA. As duas abas têm permissões
**diferentes** (`receita` e `cobranca`), e o caso 4 exige que quem tem uma não
alcance a outra: reusar permissão por comodidade daria o poder de carona, que é
o que a CAR_1.1 recusou em 28/10.

OS CASOS:
1. `/receita/topo` responde e traz o estado do espelho, com a data.
2. `/receita/serie` devolve uma linha por competência, com `agendado` marcando
   a cauda do carnê -- procedência, nunca previsão.
3. `/cobranca/macros` devolve as quatro macros; as três sem dado vêm `None`
   **com o motivo em `espelho`**, nunca zero.
4. 🚨 A tranca: quem tem `receita` recebe **403** na Cobrança, e vice-versa.
5. A rotina de inadimplência vem **desligada**, e nenhuma rota aqui a liga.
6. `competencia` fora de formato é recusada pela própria rota.

Roda na VPS:  venv/bin/python tests/teste_receita_router.py
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="receita_router_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage                                        # noqa: E402

storage.DB_PATH = DB

from fpsl_weso.painel import carteira_tabelas as ct                  # noqa: E402
from fpsl_weso.painel import contratos_tabelas                       # noqa: E402
from fpsl_weso.painel import car_tabelas                             # noqa: E402

ok, falhas = 0, []
AGORA = "2026-12-02T00:00:00Z"


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


def semear():
    with sqlite3.connect(DB) as conn:
        contratos_tabelas.criar(conn)
        contratos_tabelas.migrar(conn)
        car_tabelas.criar(conn)
        car_tabelas.migrar(conn)
        ct.criar(conn)
        ct.migrar(conn)
        conn.execute("""CREATE TABLE IF NOT EXISTS config
                        (chave TEXT PRIMARY KEY, valor TEXT)""")
        for chave, valor in (("inadimplencia_sync", "false"),
                             ("inadimplencia_grace_days", "7"),
                             ("faturado_sync_ativa", "false"),
                             ("faturado_sync_manual_em", "2026-10-30T12:17:38"),
                             ("rotina_inadimplencia_resultado", "desligada")):
            conn.execute("INSERT OR REPLACE INTO config (chave, valor) VALUES (?,?)",
                         (chave, valor))
        conn.execute("""INSERT OR IGNORE INTO contrato_cliente
                        (cnpj, nome, nome_fonte, atualizado_em)
                        VALUES (?,?,?,?)""",
                     ("12345678000199", "zz Cliente de Teste", "manual", "2026-12-02"))
        conn.execute("""INSERT INTO carteira_contrato
                        (cnpj, numero, termo_id, dia_vencimento, dias_distintos,
                         situacao, vigente_desde, fonte, por, criado_em)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     ("12345678000199", "ZZ-1", None, 10, 1, "ATIVO", "2026-11",
                      ct.PLANILHA, "teste", AGORA))
        conn.execute("""INSERT INTO carteira_placa
                        (cnpj, numero, placa_chave, placa_texto, placa_tipo, item,
                         valor_vigente, vigente_desde, parcela_fim, reservado,
                         reservado_motivo, situacao, fonte, por, criado_em)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     ("12345678000199", "ZZ-1", "ABC1D23", "ABC 1D23", ct.PLACA_BR,
                      "1", "100,00", "2026-11", 9, 0, None, "COBRAVEL",
                      ct.PLANILHA, "teste", AGORA))
        # 11/2026 executado, 12/2026 agendado, e uma CANCELADA que fica fora
        for comp, futura, valor, sit in (("2026-11", 0, "100,00", None),
                                         ("2026-12", 1, "100,00", None),
                                         ("2026-12", 1, "0",
                                          "CANCELADA em 27/10/2026 - sem cobranca")):
            conn.execute("""INSERT INTO carteira_executado
                            (cnpj, numero, placa_chave, placa_texto, item,
                             competencia, parcela, vencimento, valor,
                             situacao_planilha, futura, importado_em, por)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         ("12345678000199", "ZZ-1",
                          "ABC1D23" if sit is None else "XYZ9Z99",
                          "ABC 1D23", "1" if sit is None else "2", comp,
                          "9", None, valor, sit, futura, AGORA, "teste"))


semear()

from fastapi.testclient import TestClient                            # noqa: E402
import main as app_main                                              # noqa: E402
from fpsl_weso.painel import auth as _auth                           # noqa: E402

cliente = TestClient(app_main.app)


def como(abas):
    app_main.app.dependency_overrides[_auth.get_usuario_painel] = lambda: {
        "id": 1, "email": "teste@movisat.com.br", "owner": False, "abas": list(abas)}


print("\n[1] /receita/topo")
como(["receita"])
r = cliente.get("/painel/api/receita/topo")
checar("responde 200", 200, r.status_code)
d = r.json()
checar("traz o executado da última competência", "2026-11",
       (d.get("executado") or {}).get("competencia"))
checar("traz o agendado seguinte", "2026-12", (d.get("agendado") or {}).get("competencia"))
esp = d.get("espelho") or {}
checar("o espelho vem com a data", "2026-10-30T12:17:38", esp.get("sincronizado_em"))
checar("e diz que a rotina está desligada", False, esp.get("rotina_ativa"))
# 🚨 A cobertura compara a carteira com a CTR, não com ela mesma: a versão
# anterior dividia cobráveis-com-valor por cobráveis e dava 100% sempre.
# Aqui o banco de teste tem 1 cobrável e 0 placa ATIVA na CTR -> None.
checar("cobertura é nula quando a CTR não tem placa ativa", None, d.get("cobertura"))
checar("e o cartão mostra o par de contagens", (1, 0),
       (d.get("placas_cobraveis"), d.get("placas_ativas_na_ctr")))

print("\n[2] /receita/serie")
r = cliente.get("/painel/api/receita/serie")
checar("responde 200", 200, r.status_code)
serie = {x["competencia"]: x for x in r.json()["serie"]}
checar("duas competências", 2, len(serie))
checar("11/2026 é executado", False, serie["2026-11"]["agendado"])
checar("12/2026 é agendado", True, serie["2026-12"]["agendado"])
# 🚨 A CANCELADA de 12/2026 fica FORA: o total do mês é 100,00, não 100,00 + 0
checar("a CANCELADA não entra na linha do mês", 1, serie["2026-12"]["linhas"])
checar("12/2026 soma 100,00", "100,00", serie["2026-12"]["total"])

print("\n[3] /cobranca/macros")
como(["cobranca"])
r = cliente.get("/painel/api/cobranca/macros?competencia=2026-12")
checar("responde 200", 200, r.status_code)
m = r.json()
checar("o contrato diz o total do mês", "100,00", m.get("contrato_diz"))
# 🚨 as três que dependem do espelho vêm NULAS, nunca zero
checar("erp_cobrou é nulo", None, m.get("erp_cobrou"))
checar("recebido é nulo", None, m.get("recebido"))
checar("em_aberto é nulo", None, m.get("em_aberto"))
checar("as cinco faixas vêm desenhadas", 5, len(m.get("faixas") or []))
checar("e vazias", [None] * 5, [f["clientes"] for f in m["faixas"]])
checar("a contraprova existe", True, (m.get("contraprova") or {}).get("existe"))

print("\n[4] a rotina vem desligada, e nenhuma rota aqui a liga")
ro = m.get("rotina") or {}
checar("desligada", False, ro.get("ligada"))
checar("carência de 7 dias", "7", ro.get("carencia_dias"))
rotas = {getattr(x, "path", "") for x in app_main.app.routes}
checar("não existe rota que ligue a rotina", [],
       [p for p in rotas if "inadimplencia" in p])

print("\n[5] a tranca: uma permissão não abre a outra aba")
como(["receita"])
checar("quem tem receita leva 403 na Cobrança", 403,
       cliente.get("/painel/api/cobranca/macros?competencia=2026-12").status_code)
como(["cobranca"])
checar("quem tem cobranca leva 403 no Financeiro", 403,
       cliente.get("/painel/api/receita/topo").status_code)
checar("e a `financeiro` da despesa não abre nenhuma das duas", 403,
       (como(["financeiro"]),
        cliente.get("/painel/api/receita/topo").status_code)[1])

print("\n[6] competência fora de formato é recusada pela rota")
como(["cobranca"])
checar("competência curta dá 422", 422,
       cliente.get("/painel/api/cobranca/macros?competencia=2026").status_code)
checar("sem competência dá 422", 422,
       cliente.get("/painel/api/cobranca/macros").status_code)

print("\n" + "=" * 52)
print("%d verificações OK, %d falha(s)" % (ok, len(falhas)))
if falhas:
    for f in falhas:
        print("   -", f)
    sys.exit(1)
