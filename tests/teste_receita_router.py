"""As duas abas novas do dinheiro: Financeiro (`REC_1.1`) e Cobrança (`COB_1.1`).
02/12/2026.

🚨 ROTA NOVA PEDE REQUISIÇÃO. As três rotas são chamadas por HTTP e o corpo é
lido; contar `@router.get` provaria que eu escrevi o decorador.

🚨 E A TRANCA SE PROVA SEPARADA DA ROTA. Em 02/12 as duas abas tinham
permissões **diferentes** (`receita` e `cobranca`) e o caso 5 exigia que quem
tivesse uma não alcançasse a outra. 🔵 Em 03/12 ele decidiu a E3 -- *"por
módulo, sem exceção -- quem recebe, recebe todas"* --, as duas passaram a pedir
`financeiro`, e as permissões próprias deixaram de existir.

⚠️ O CASO 5 FOI VIRADO, NÃO APAGADO. Hoje ele prova o lado novo: `financeiro`
abre as duas, `operacoes` (que 7 das 9 contas têm) não abre nenhuma, e as três
permissões mortas não abrem mais nada. Apagá-lo deixaria a consolidação sem
guarda; mantê-lo como estava o deixaria vermelho guardando regra revogada.

OS CASOS:
1. `/receita/topo` responde e traz o estado do espelho, com a data.
2. `/receita/serie` devolve uma linha por competência, com `agendado` marcando
   a cauda do carnê -- procedência, nunca previsão.
3. `/cobranca/macros` devolve as quatro macros; as três sem dado vêm `None`
   **com o motivo em `espelho`**, nunca zero.
4. A rotina de inadimplência vem **desligada**, e nenhuma rota aqui a liga.
5. 🚨 A tranca (E3, 03/12): `financeiro` abre as duas; `operacoes` leva **403**
   nas duas; e `receita`, `cobranca` e `contas_receber` não abrem mais nada.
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
como(["financeiro"])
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
como(["financeiro"])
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

print("\n[5] a tranca: `financeiro` abre as duas, e sem ela não se abre nenhuma")
# 🚨 ESTE BLOCO FOI VIRADO EM 03/12, E O QUE ELE PROVAVA ANTES ERA O CONTRÁRIO.
# Em 02/12 ele prendia a tranca CRUZADA: quem tinha `receita` levava 403 na
# Cobrança, quem tinha `cobranca` levava 403 no Financeiro, e a `financeiro`
# da despesa não abria nenhuma das duas.
#
# 🔵 A E3 de 03/12 matou as três permissões: *"por módulo, sem exceção -- quem
# recebe, recebe todas"*. Deixar o bloco antigo seria pior que apagá-lo: ele
# ficaria VERMELHO guardando uma regra revogada, e a leitura cara seria achar
# que a troca quebrou alguma coisa. Deixar sem bloco nenhum seria pior ainda --
# a tranca some e ninguém vê.
como(["financeiro"])
checar("quem tem financeiro abre o Financeiro", 200,
       cliente.get("/painel/api/receita/topo").status_code)
checar("e abre a Cobrança também", 200,
       cliente.get("/painel/api/cobranca/macros?competencia=2026-12").status_code)
# ⚠️ A PORTA CONTINUA FECHADA PARA QUEM NÃO TEM, e é isto que faz a troca ser
# consolidação e não abertura. `operacoes` é a permissão que 7 das 9 contas
# têm hoje: se ela abrisse qualquer uma destas duas, a E3 teria dado a receita
# da empresa para o painel inteiro.
como(["operacoes"])
checar("quem não tem financeiro leva 403 no Financeiro", 403,
       cliente.get("/painel/api/receita/topo").status_code)
checar("e 403 na Cobrança", 403,
       cliente.get("/painel/api/cobranca/macros?competencia=2026-12").status_code)
# 🚨 E AS TRÊS MORTAS NÃO PODEM ABRIR NADA. Se alguém devolver `requer_aba`
# para uma delas, ou se uma conta antiga guardar o id na coluna `abas`, isto
# fica vermelho -- que é o aviso que a migração do `storage.py` complementa.
for _morta in ("receita", "cobranca", "contas_receber"):
    como([_morta])
    checar(f"`{_morta}` não abre mais o Financeiro", 403,
           cliente.get("/painel/api/receita/topo").status_code)
    checar(f"`{_morta}` não abre mais a Cobrança", 403,
           cliente.get("/painel/api/cobranca/macros?competencia=2026-12").status_code)

print("\n[6] competência fora de formato é recusada pela rota")
como(["financeiro"])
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
