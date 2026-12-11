"""C2 (10/12/2026) — o Gerar com o cliente aberto: seleção item a item,
junto/separado e o lançamento novo, na tela E NO LOTE.

🚨 GRAVA, e só num banco TEMPORÁRIO (o bloco [0] para se não for). Escrito
ANTES do código: sem `c2_gerar_1012`, sem a linha avulsa no `car_lote` e sem o
`aplicar` no `car_router._montar_lote`, os blocos falham.

Roda na VPS:  venv/bin/python tests/teste_c2_gerar_1012.py
"""
import copy
import pathlib
import sqlite3
import sys
import tempfile
from datetime import date

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="c2_gerar_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage                                        # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI                                          # noqa: E402
from fastapi.testclient import TestClient                            # noqa: E402

from fpsl_weso.painel import auth as _auth                           # noqa: E402
from fpsl_weso.painel import car_lote as lote                        # noqa: E402
from fpsl_weso.painel import car_motor as motor                      # noqa: E402
from fpsl_weso.painel import car_tabelas as tabelas                  # noqa: E402
from fpsl_weso.painel import contratos_tabelas                       # noqa: E402
from fpsl_weso.painel import c2_gerar_1012 as c2                     # noqa: E402
from fpsl_weso.painel.routers import c2_gerar_1012_router as rc2     # noqa: E402
from fpsl_weso.painel.routers import car_router                      # noqa: E402

COMP = motor.competencia_de(date.today())
ANO, MES = int(COMP[:4]), int(COMP[5:])
PROX = f"{ANO + (MES == 12)}-{(MES % 12) + 1:02d}"
ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}\n       esperado: {esperado!r}\n       obtido:   {obtido!r}")


def pre_alfa():
    return {"competencia": COMP, "faturado": {"por_cliente": {}}, "clientes": [{
        "cnpj": "111", "nome": "ALFA", "placas": 3, "faturado": {}, "contratos": [
            {"termo_id": 1, "numero": "8711", "cancelado": False, "placas": 2, "em_uso": 2,
             "linhas": [{"placa": "AAA1A11", "placa_chave": "AAA1A11", "valor": "79,90"},
                        {"placa": "BBB2B22", "placa_chave": "BBB2B22", "valor": "84,90"}]},
            {"termo_id": 2, "numero": "8720", "cancelado": True, "placas": 1, "em_uso": 0,
             "linhas": [{"placa": "CCC3C33", "placa_chave": "CCC3C33", "valor": "50,00"}]},
            {"termo_id": None, "numero": "99", "so_na_planilha": True, "cancelado": False,
             "placas": 1, "linhas": [{"placa": "(em branco)", "placa_chave": None,
                                      "carteira_id": 7, "valor": "10,00", "so_na_planilha": True},
                                     {"placa": "DDD4D44", "placa_chave": "DDD4D44", "valor": None}]},
        ]}]}


def var_alfa():
    return {"totais": {}, "por_cliente": {"111": {
        "cnpj": "111", "cliente": "ALFA", "total": "120,00",
        "os": [{"numero_os": 17011, "total": "120,00", "itens": [{"descricao": "INSTALAÇÃO"}]}]}}}


def montar(conn, comp=COMP, pre=None, var=None):
    pre = pre or pre_alfa()
    var = var or var_alfa()
    c2.aplicar(conn, pre, var, comp, {"222": "BETA"})
    saida = lote.montar(pre, var, vencimento="2026-12-15")
    c2.marcar_documentos(conn, saida, comp)
    return saida


print("\n[0] o banco é o temporário")
checar("storage.DB_PATH aponta o temporário", True, storage.DB_PATH == DB)

print("\n[1] SEM as tabelas: a leitura segue, a escrita recusa, o lote não muda")
with sqlite3.connect(DB) as conn:
    checar("nenhuma tabela", set(), c2.tabelas_existentes(conn))
    checar("nada desmarcado", {}, c2.desmarcados(conn, COMP))
    s = montar(conn)
    checar("lote intacto: 3 linhas (2 contratos + OS; o cancelado fora)", 3, len(s["lancamentos"]))
    checar("mensalidade por contrato: 79,90 + 84,90 e 10,00 da planilha", {"164,80", "10,00"},
           {l["valor"] for l in s["lancamentos"] if l["tipo"] == "mensalidade"})
    try:
        c2.salvar_selecao(conn, COMP, "111", [], "junto", "zz")
        checar("salvar sem tabela recusa", "TabelasAusentes", "passou")
    except c2.TabelasAusentes:
        checar("salvar sem tabela recusa", "TabelasAusentes", "TabelasAusentes")

print("\n[2] o script cria as 3, e de novo não muda nada")
with sqlite3.connect(DB) as conn:
    checar("1ª vez cria as 3", sorted(c2.TABELAS), sorted(c2.criar_tabelas(conn)))
    checar("2ª vez nenhuma", [], c2.criar_tabelas(conn))
    conn.commit()

print("\n[3] o cliente aberto (puro): cada lado item a item")
ca = c2.cliente_aberto(pre_alfa()["clientes"][0], var_alfa()["por_cliente"]["111"], [],
                       {"m:1:BBB2B22"}, None, COMP)
checar("mensalidade: 4 linhas (o cancelado não aparece)", 4, len(ca["mensalidade"]))
checar("a desmarcada vem sem faturar", False,
       next(x for x in ca["mensalidade"] if x["placa"] == "BBB2B22")["faturar"])
checar("placa sem valor: sem caixa (não faturável)", False,
       next(x for x in ca["mensalidade"] if x["placa"] == "DDD4D44")["faturavel"])
checar("linha da planilha sem placa: chave pela linha da carteira", "m:n99:c7",
       next(x for x in ca["mensalidade"] if x["placa"] == "(em branco)")["chave"])
checar("serviços: a OS com o item", ("os:17011", "INSTALAÇÃO"),
       (ca["servicos"][0]["chave"], ca["servicos"][0]["item"]))
checar("totais em centavos: 79,90 + 10,00 + 120,00", (4, 3, 20990),
       (ca["totais"]["itens"], ca["totais"]["selecionados"], ca["totais"]["selecionados_centavos"]))
checar("modo padrão: junto", "junto", ca["modo"])

print("\n[4] o lançamento novo: validação")
with sqlite3.connect(DB) as conn:
    for nome, args in (("valor com ponto decimal", ("Instalação", None, 1, "100.50", "unica")),
                       ("valor zero", ("Instalação", None, 1, "0,00", "unica")),
                       ("quantidade 0", ("Instalação", None, 0, "100,00", "unica")),
                       ("item vazio", ("", None, 1, "100,00", "unica")),
                       ("recorrência inventada", ("Instalação", None, 1, "100,00", "anual"))):
        try:
            c2.lancar(conn, COMP, "111", *args, "zz")
            checar(f"recusa {nome}", "DadoInvalido", "passou")
        except c2.DadoInvalido:
            checar(f"recusa {nome}", "DadoInvalido", "DadoInvalido")
    checar("1.234,56 vira 123456 centavos", 123456, c2.valor_em_centavos("R$ 1.234,56"))
    l1 = c2.lancar(conn, COMP, "111", "Instalação simples", "aaa-1a11", 2, "50,00", "unica", "zz")
    l2 = c2.lancar(conn, COMP, "111", "Adicional 4G", None, 1, "15,00", "mensal", "zz")
    l3 = c2.lancar(conn, COMP, "222", "KM deslocamento", None, 30, "1,00", "unica", "zz")
    conn.commit()
    ls = c2.lancamentos_do_mes(conn, COMP, "111")
    checar("2 lançamentos do ALFA no mês", 2, len(ls))
    checar("placa normalizada e total = 2 × 50,00", ("AAA1A11", "100,00", 10000),
           (ls[0]["placa"], ls[0]["valor"], ls[0]["valor_centavos"]))
    checar("no mês seguinte só o MENSAL segue", [l2],
           [x["id"] for x in c2.lancamentos_do_mes(conn, PROX, "111")])

print("\n[5] O LOTE: o lançamento entra, a seleção sai, junto/separado marca")
with sqlite3.connect(DB) as conn:
    s = montar(conn)
    av = [l for l in s["lancamentos"] if l["tipo"] == "avulso"]
    checar("3 linhas avulsas no lote (2 do ALFA, 1 do BETA)", 3, len(av))
    a1 = next(l for l in av if l["lancamento_id"] == l1)
    checar("descrição do lançamento, não 'Ordem de Serviço Nr. None'",
           "Instalação simples · placa AAA1A11 · 2 × 50,00", a1["descricao"])
    checar("única = serviço", ("Prestação de Serviços", "Serviços"), (a1["centro_custo"], a1["categoria"]))
    a2 = next(l for l in av if l["lancamento_id"] == l2)
    checar("mensal = mensalidade", ("Mensalidades", "Boleto"), (a2["centro_custo"], a2["categoria"]))
    beta = next(d for d in s["documentos"] if d["cnpj"] == "222")
    checar("cliente só com lançamento ganha documento, com o nome", ("BETA", True, "30,00"),
           (beta["nome"], beta["geravel"], beta["total"]))
    alfa = next(d for d in s["documentos"] if d["cnpj"] == "111")
    checar("total do ALFA: 174,80 + 120,00 + 100,00 + 15,00", "409,80", alfa["total"])
    checar("todas as linhas: documento único (junto)", {"unico"}, {l["documento"] for l in s["lancamentos"]})

    c2.salvar_selecao(conn, COMP, "111", ["m:1:BBB2B22", "os:17011", f"l:{l2}"], "separado", "zz")
    conn.commit()
    s = montar(conn)
    linhas = [l for l in s["lancamentos"] if l["cnpj"] == "111"]
    checar("mensalidade sem a placa desmarcada: 79,90 e 10,00", {"79,90", "10,00"},
           {l["valor"] for l in linhas if l["tipo"] == "mensalidade"})
    checar("a OS desmarcada saiu", [], [l for l in linhas if l["tipo"] == "servico"])
    checar("o lançamento desmarcado saiu, o outro ficou", [l1],
           [l["lancamento_id"] for l in linhas if l["tipo"] == "avulso"])
    checar("separado: mensalidade e serviços em documentos próprios",
           {("mensalidade", "mensalidade"), ("avulso", "servicos")},
           {(l["tipo"], l["documento"]) for l in linhas})
    checar("o BETA (sem seleção) segue junto", {"unico"},
           {l["documento"] for l in s["lancamentos"] if l["cnpj"] == "222"})
    checar("salvar de novo TROCA a seleção (não soma)", 1,
           c2.salvar_selecao(conn, COMP, "111", ["os:17011"], None, "zz")["desmarcados"])
    checar("e o modo ficou", {"111": "separado"}, c2.modos(conn, COMP))
    try:
        c2.salvar_selecao(conn, COMP, "111", ["x:1"], None, "zz")
        checar("chave desconhecida recusa", "DadoInvalido", "passou")
    except c2.DadoInvalido:
        checar("chave desconhecida recusa", "DadoInvalido", "DadoInvalido")
    c2.anular(conn, l1, "zz")
    conn.commit()
    checar("anulado sai do mês (e não é apagado)", ([l2], 1),
           ([x["id"] for x in c2.lancamentos_do_mes(conn, COMP, "111")],
            conn.execute("SELECT COUNT(*) FROM car_lancamento WHERE id = ?", (l1,)).fetchone()[0]))
    conn.execute("DELETE FROM car_gerar_selecao")
    conn.execute("DELETE FROM car_gerar_modo")
    conn.execute("DELETE FROM car_lancamento")
    conn.commit()


print("\n[6] HTTP: a rota real, com o lote real do car_router")


def semear():
    with sqlite3.connect(DB) as conn:
        contratos_tabelas.criar(conn)
        contratos_tabelas.migrar(conn)
        tabelas.criar(conn)
        tabelas.migrar(conn)
        conn.execute("""INSERT INTO contrato_cliente (cnpj, nome, nome_fonte, atualizado_em)
                        VALUES (?,?,?,?)""", ("12345678000199", "zz Cliente de Teste", "manual", "2026-10-28"))
        conn.execute("""INSERT INTO contrato_termo (id, cnpj, numero, empresa, tipo, assinado,
                                                    assinado_em, origem, enviado_por, enviado_em)
                        VALUES (9001,'12345678000199','ZZ-1','MOVISAT','contrato_novo',1,
                                '2026-01-01','upload','teste','2026-01-01T00:00:00Z')""")
        conn.execute("""INSERT INTO contrato_evento (termo_id, placa_chave, placa_texto, acao, fonte, criado_em)
                        VALUES (9001,'ABC1D23','ABC1D23','ENTRA','assinado','2026-01-01T00:00:00Z')""")
        conn.execute("""CREATE TABLE IF NOT EXISTS clientes (harmonit_id INTEGER PRIMARY KEY,
                            cnpjcpf TEXT NOT NULL, criado_em TEXT)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS os_historico (numero_os INTEGER PRIMARY KEY,
                            situacao_id INTEGER, status_str TEXT, cliente_id INTEGER, data_previsao TEXT,
                            materiais_json TEXT, os_id INTEGER, excluida INTEGER NOT NULL DEFAULT 0)""")
        conn.execute("INSERT INTO clientes VALUES (990001, '12345678000199', '2026-11-03')")
        conn.execute("""INSERT INTO os_historico VALUES (99001, 15746, 'Finalizado', 990001, ?,
                        '[{"descricao": "INSTALACAO", "cobrar": true, "valor": 120.0, "valorTotal": 120.0}]',
                        880001, 0)""", (f"15/{COMP[5:7]}/{COMP[0:4]} 10:00:00",))
        conn.commit()


semear()
car_router._weso = lambda: ({}, None)        # o cache da WESO de produção não entra no teste
app = FastAPI()
app.include_router(car_router.router)
app.include_router(rc2.router)
app.dependency_overrides[_auth.get_usuario_painel] = lambda: {"login": "zz_teste_c2", "owner": True}
c = TestClient(app)
app_sem = FastAPI()
app_sem.include_router(rc2.router)
sem_login = TestClient(app_sem)
P = "/painel/api/car/gerar-1012"
CNPJ = "12345678000199"

checar("4 rotas no router da frente", 4, len(rc2.router.routes))
checar("sem token: 401", 401, sem_login.get(f"{P}/cliente?cnpj={CNPJ}").status_code)
r = c.get(f"{P}/cliente?competencia={COMP}&cnpj={CNPJ}")
checar("cliente aberto: 200", 200, r.status_code)
d = r.json()
checar("nome, OS e gravável", ("zz Cliente de Teste", ["os:99001"], True),
       (d["nome"], [x["chave"] for x in d["servicos"]], d["gravavel"]))
r = c.post(f"{P}/lancamento", json={"competencia": COMP, "cnpj": CNPJ, "item": "Instalação simples",
                                    "quantidade": 1, "valor": "100,00", "recorrencia": "unica"})
checar("lançar: 200 e já volta no cliente", (200, 1), (r.status_code, len(r.json()["lancamentos"])))
lid = r.json()["lancamentos"][0]["id"]
checar("autor do token", "zz_teste_c2", r.json()["lancamentos"][0]["por"])
checar("valor com ponto: 400", 400, c.post(f"{P}/lancamento", json={
    "competencia": COMP, "cnpj": CNPJ, "item": "X item", "valor": "100.50"}).status_code)
g = c.get(f"/painel/api/car/gerar?competencia={COMP}").json()
checar("o /gerar já traz OS + lançamento", {("servico", "120,00"), ("avulso", "100,00")},
       {(l["tipo"], l["valor"]) for l in g["lancamentos"]})
r = c.post(f"{P}/selecao", json={"competencia": COMP, "cnpj": CNPJ, "desmarcar": ["os:99001"], "modo": "separado"})
checar("salvar seleção: 200, OS desmarcada, modo separado", (200, False, "separado"),
       (r.status_code, r.json()["servicos"][0]["faturar"], r.json()["modo"]))
g = c.get(f"/painel/api/car/gerar?competencia={COMP}").json()
checar("o /gerar respeita a seleção", [("avulso", "100,00", "servicos")],
       [(l["tipo"], l["valor"], l["documento"]) for l in g["lancamentos"]])
f = c.post("/painel/api/car/gerar/fechar", json={"competencia": COMP, "vencimento": "2026-12-15"})
checar("fechar leva o que a tela mostra: 1 linha, 100,00", (200, 1, "100,00"),
       (f.status_code, f.json()["totais"]["lancamentos"], f.json()["totais"]["total"]))
r = c.post(f"{P}/lancamento/{lid}/anular", json={"competencia": COMP})
checar("anular: 200 e some do cliente", (200, 0), (r.status_code, len(r.json()["lancamentos"])))
checar("anular o que não existe: 404", 404, c.post(f"{P}/lancamento/999999/anular", json={}).status_code)

print()
print("=" * 52)
print(f"{ok} verificações OK, {len(falhas)} falha(s)")
if falhas:
    for f_ in falhas:
        print("  FALHOU:", f_)
    sys.exit(1)
