"""A leitura da carteira e as duas rotas novas da aba Contratos. 02/12/2026.

🚨 ROTA NOVA PEDE REQUISIÇÃO, e não contagem de rota registrada: a parte 3
deste teste chama as duas rotas por HTTP e lê o corpo. Contar `@router.get`
provaria que eu escrevi o decorador, não que a rota responde.

OS CASOS:
1. `existe: false` quando a carga nunca rodou -- e isso **não** é zero. "A
   carteira não foi carregada" e "a carteira está vazia" são afirmações
   diferentes, e confundir as duas foi o defeito do espelho do Harmonit.
2. `soma_vigente` é `None`, nunca `'0,00'`, quando nada tem valor.
3. A soma ignora `CALADA` e `ENCERRADA`: pela decisão dele de 02/12 nada se
   cobra por inferência.
4. 🚨 A SÉRIE SOMA COM PIPE, NÃO COM VÍRGULA. A primeira versão usava
   `GROUP_CONCAT(valor)`, e os valores têm vírgula decimal: `117,54` virava
   `117` + `54`. Duas placas de 117,54 têm de dar **235,08**, nunca 171,00.
5. O corte se declara: `mostrando` e `de` sempre vêm, e `de` conta o total.
6. 🚨 **NENHUM RÓTULO É FRASE.** Regra dele, 02/12: *"certificar que os
   comentarios, explicações e lixos de tela não atrapalham eles"*. Todo rótulo
   que esta camada manda para a tela tem no máximo 3 palavras.
7. As duas rotas respondem 200 e devolvem o que a tela consome.

Roda na VPS:  venv/bin/python tests/teste_carteira_leitura.py
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# 🚨 O banco temporário é apontado ANTES de qualquer import do painel.
TMP = tempfile.mkdtemp(prefix="carteira_leitura_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage                                        # noqa: E402

storage.DB_PATH = DB

from fpsl_weso.painel import carteira_tabelas as ct                  # noqa: E402
from fpsl_weso.painel import carteira_leitura as cl                  # noqa: E402
from fpsl_weso.painel import contratos_tabelas                       # noqa: E402

ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


AGORA = "2026-12-02T00:00:00Z"


def semear(com_valores=True):
    with sqlite3.connect(DB) as conn:
        contratos_tabelas.criar(conn)
        contratos_tabelas.migrar(conn)
        ct.criar(conn)
        ct.migrar(conn)
        conn.execute("""INSERT OR IGNORE INTO contrato_cliente
                        (cnpj, nome, nome_fonte, atualizado_em)
                        VALUES (?,?,?,?)""",
                     ("10549698000152", "zz Cervejaria de Teste", "manual", "2026-12-02"))
        conn.execute("""INSERT INTO carteira_contrato
                        (cnpj, numero, termo_id, dia_vencimento, dias_distintos,
                         situacao, vigente_desde, fonte, por, criado_em)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     ("10549698000152", "206", 2982, 5, 3, "ATIVO", "2026-11",
                      ct.PLANILHA, "teste", AGORA))
        # duas cobráveis de 117,54, uma calada e uma encerrada
        placas = (("FHY3600", "FHY3G00", "1", "117,54", "COBRAVEL", None),
                  ("FXZ 6A93", "FXZ6A93", "3", "117,54", "COBRAVEL", None),
                  ("GHH 9D61", "GHH9D61", "2", "117,54", "ENCERRADA", ct.RESERVA_SEM_CTR),
                  ("JJJ 1A11", "JJJ1A11", "4", "50,00", "CALADA", None))
        for texto, chave, item, valor, situacao, motivo in placas:
            conn.execute("""INSERT INTO carteira_placa
                            (cnpj, numero, placa_chave, placa_texto, placa_tipo, item,
                             valor_vigente, vigente_desde, parcela_fim, reservado,
                             reservado_motivo, situacao, fonte, por, criado_em)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         ("10549698000152", "206", chave, texto, ct.PLACA_BR, item,
                          valor if com_valores else None, "2026-11", 9,
                          1 if motivo else 0, motivo, situacao,
                          ct.PLANILHA, "teste", AGORA))
        # 🚨 duas linhas de 117,54 na MESMA competência: é o caso do pipe
        for item, valor in (("1", "117,54"), ("3", "117,54")):
            conn.execute("""INSERT INTO carteira_executado
                            (cnpj, numero, placa_chave, placa_texto, item, competencia,
                             parcela, vencimento, valor, situacao_planilha, futura,
                             importado_em, por)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                         ("10549698000152", "206", "X" + item, "X" + item, item,
                          "2026-11", "9", None, valor, None, 0, AGORA, "teste"))
        conn.execute("""INSERT INTO carteira_executado
                        (cnpj, numero, placa_chave, placa_texto, item, competencia,
                         parcela, vencimento, valor, situacao_planilha, futura,
                         importado_em, por)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     ("10549698000152", "206", "X1", "X1", "1", "2026-12",
                      "10", None, "117,54", None, 1, AGORA, "teste"))
        for acao, comp, de, para in ((ct.ENTRA, "2026-03", None, "112,5486"),
                                     (ct.VALOR, "2026-06", "112,5486", "117,54"),
                                     (ct.SAI, "2026-10", "117,54", None)):
            conn.execute("""INSERT INTO carteira_ficha
                            (cnpj, numero, placa_chave, item, acao, valor_de,
                             valor_para, competencia, fonte, motivo, por, criado_em)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                         ("10549698000152", "206", "GHH9D61", "2", acao, de, para,
                          comp, ct.PLANILHA, None, "teste", AGORA))


print("\n[1] banco sem carga: `existe` é false, e isso não é zero")
with sqlite3.connect(DB) as c0:
    contratos_tabelas.criar(c0)
    r = cl.resumo(c0)
checar("resumo diz existe=False", False, r.get("existe"))
checar("resumo não inventa contagem", None, r.get("placas"))

semear()

print("\n[2] o resumo, com carga")
with sqlite3.connect(DB) as c1:
    r = cl.resumo(c1)
checar("existe", True, r["existe"])
checar("contratos", 1, r["contratos"])
checar("placas", 4, r["placas"])
checar("cobráveis", 2, r["cobraveis"])
checar("caladas", 1, r["caladas"])
checar("encerradas", 1, r["encerradas"])
checar("reservadas", 1, r["reservadas"])
# 🚨 só as COBRAVEIS somam: 117,54 + 117,54
checar("soma só das cobráveis", "235,08", r["soma_vigente"])
checar("o motivo da reserva vem com rótulo curto",
       "fora da CTR", list(r["por_motivo"])[0])

print("\n[3] a série do histograma: pipe, não vírgula")
with sqlite3.connect(DB) as c2:
    f = cl.ficha(c2, "10549698000152", "206")
serie = {x["competencia"]: x for x in f["serie"]}
# duas linhas de 117,54 em 11/2026 -> 235,08. Com vírgula daria 171,00.
checar("11/2026 soma 235,08 (e não 171,00)", "235,08", serie["2026-11"]["total"])
checar("11/2026 é executado", False, serie["2026-11"]["agendado"])
checar("12/2026 é agendado", True, serie["2026-12"]["agendado"])
checar("a movimentação vem em ordem de competência",
       ["2026-03", "2026-06", "2026-10"], [m["competencia"] for m in f["movimento"]])
checar("o valor tem os dois lados quando mudou",
       ("112,5486", "117,54"), (f["movimento"][1]["de"], f["movimento"][1]["para"]))

print("\n[4] a lista declara o corte")
with sqlite3.connect(DB) as c3:
    l = cl.linhas(c3, limite=2)
checar("mostrando", 2, l["mostrando"])
checar("de", 4, l["de"])
with sqlite3.connect(DB) as c4:
    l = cl.linhas(c4, situacao="calada")
checar("filtro por situação", 1, l["mostrando"])
with sqlite3.connect(DB) as c5:
    l = cl.linhas(c5, q="FHY")
checar("busca pela placa como veio", 1, l["mostrando"])
with sqlite3.connect(DB) as c6:
    l = cl.linhas(c6, q="cervejaria")
checar("busca pelo nome do cliente", 4, l["mostrando"])

print("\n[5] nulo nunca é zero")
TMP2 = tempfile.mkdtemp(prefix="carteira_sem_valor_")
DB2 = str(pathlib.Path(TMP2) / "x.db")
_antes = storage.DB_PATH
storage.DB_PATH = DB2
DBG, DB = DB, DB2
semear(com_valores=False)
with sqlite3.connect(DB2) as c7:
    r2 = cl.resumo(c7)
DB = DBG
storage.DB_PATH = _antes
checar("sem nenhum valor, soma_vigente é None (não '0,00')", None, r2["soma_vigente"])

print("\n[6] nenhum rótulo que vai para a tela é frase")
longos = {k: v for k, v in {**cl.MOTIVOS, **cl.SITUACOES, **cl.ACOES}.items()
          if len(str(v).split()) > 3}
checar("todo rótulo tem no máximo 3 palavras", {}, longos)

print("\n[7] as duas rotas respondem, por HTTP")
try:
    from fastapi.testclient import TestClient
    import main as app_main
    cliente = TestClient(app_main.app)
    # o painel exige login; o teste finge só o usuário, como o teste_car_router
    from fpsl_weso.painel import auth as _auth
    app_main.app.dependency_overrides[_auth.get_usuario_painel] = lambda: {
        "id": 1, "email": "teste@movisat.com.br", "owner": True, "abas": ["contratos"]}
    storage.DB_PATH = DBG
    r1 = cliente.get("/painel/api/contratos/carteira?limite=3")
    checar("GET /carteira responde 200", 200, r1.status_code)
    corpo = r1.json()
    checar("o corpo traz resumo", True, "resumo" in corpo)
    checar("o corpo traz a lista", True, "linhas" in corpo)
    checar("o corte vem declarado", True,
           "mostrando" in corpo and "de" in corpo)
    r2 = cliente.get("/painel/api/contratos/cliente/10549698000152/carteira")
    checar("GET /cliente/{cnpj}/carteira responde 200", 200, r2.status_code)
    ficha = r2.json()
    checar("a ficha traz movimento e série", True,
           bool(ficha.get("movimento")) and bool(ficha.get("serie")))
except Exception as e:                                               # noqa: BLE001
    falhas.append("as rotas por HTTP: %r" % (e,))
    print("  FALHA as rotas por HTTP: %r" % (e,))

print("\n" + "=" * 52)
print("%d verificações OK, %d falha(s)" % (ok, len(falhas)))
if falhas:
    for f_ in falhas:
        print("   -", f_)
    sys.exit(1)
