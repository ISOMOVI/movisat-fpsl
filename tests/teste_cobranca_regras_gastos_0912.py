"""E6/E7 (09/12/2026): Regras de Cobrança e Gastos, no FPSL.

🔵 Dele, 09/12: *"Hoje, com padrão meu"*. As telas moram no MoviZap
(`COB_2.1`, `FIN_3.1`) e falam com estas rotas pela ponte.

🚨 Escrito ANTES do código (M17.1). Banco TEMPORÁRIO, app mínimo com os dois
routers, entrando pela identidade da ponte (`X-Ponte-Key` + nome).
"""
import pathlib
import sqlite3
import sys
import tempfile
from urllib.parse import quote

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = tempfile.mkdtemp(prefix="e6e7_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import cobranca_gastos_tabelas as tabelas  # noqa: E402
from fpsl_weso.painel.routers import cobranca_regras_router, gastos_router  # noqa: E402

CHAVE = "zz-chave-e6e7"


@pytest.fixture(scope="module")
def c():
    antes = settings.ponte_fpsl_segredo
    settings.ponte_fpsl_segredo = CHAVE
    # um centro de custo que o faturado já usa, para a lista vir do dado
    with sqlite3.connect(DB) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS car_faturado (id INTEGER PRIMARY KEY, centro_custo TEXT)")
        conn.executemany("INSERT INTO car_faturado (centro_custo) VALUES (?)",
                         [("Mensalidades",), ("Mensalidades",), ("(vários)",), (None,)])
    app = FastAPI()
    app.include_router(cobranca_regras_router.router)
    app.include_router(gastos_router.router)
    with TestClient(app) as cli:
        yield cli
    settings.ponte_fpsl_segredo = antes


H = {"X-Ponte-Key": CHAVE, "X-Ponte-Usuario": quote("Iago Teste")}


# ── tranca ───────────────────────────────────────────────────────────────────
def test_sem_autenticacao_e_401(c):
    assert c.get("/painel/api/cobranca/regras").status_code == 401
    assert c.get("/painel/api/gastos").status_code == 401


# ── regras de cobrança ───────────────────────────────────────────────────────
def test_nascem_cinco_regras_padrao_todas_desligadas(c):
    r = c.get("/painel/api/cobranca/regras", headers=H)
    assert r.status_code == 200, r.text
    regras = r.json()["regras"]
    assert [x["dias"] for x in regras] == [-3, 1, 7, 15, 30]
    assert [x["canal"] for x in regras] == ["whatsapp", "whatsapp", "email", "whatsapp", "email"]
    assert [x["acao"] for x in regras] == ["lembrete", "aviso", "aviso", "inadimplencia", "bloqueio_sugerido"]
    assert all(x["ativa"] is False for x in regras)


def test_semeadura_e_idempotente():
    with sqlite3.connect(DB) as conn:
        tabelas.criar(conn)
        tabelas.criar(conn)
        assert conn.execute("SELECT count(*) FROM cobranca_regra").fetchone()[0] == 5


def test_canal_ou_acao_fora_do_conjunto_e_422(c):
    base = {"nome": "x", "dias": 2, "canal": "sms", "acao": "aviso", "modelo": "Olá {{Nome}}"}
    assert c.post("/painel/api/cobranca/regras", headers=H, json=base).status_code == 422
    base.update(canal="email", acao="protestar")
    assert c.post("/painel/api/cobranca/regras", headers=H, json=base).status_code == 422


def test_chave_desconhecida_no_modelo_e_422(c):
    r = c.post("/painel/api/cobranca/regras", headers=H, json={
        "nome": "x", "dias": 2, "canal": "email", "acao": "aviso",
        "modelo": "Olá {{Nome}}, placa {{Placa}}"})
    assert r.status_code == 422
    assert "Placa" in r.text


def test_cria_edita_liga_e_o_autor_e_quem_age(c):
    r = c.post("/painel/api/cobranca/regras", headers=H, json={
        "nome": "Teste D+3", "dias": 3, "canal": "email", "acao": "aviso",
        "modelo": "Prezado {{Nome}}, {{Valor}} venceu em {{Vencimento}} ({{Competencia}})."})
    assert r.status_code == 200, r.text
    nova = r.json()
    assert nova["ativa"] is False and nova["por"] == "movizap:Iago Teste"
    r = c.put(f"/painel/api/cobranca/regras/{nova['id']}", headers=H, json={"ativa": True, "dias": 4})
    assert r.status_code == 200, r.text
    assert r.json()["ativa"] is True and r.json()["dias"] == 4


def test_remover_desativa_e_marca_nunca_apaga(c):
    alvo = c.get("/painel/api/cobranca/regras", headers=H).json()["regras"][0]
    c.put(f"/painel/api/cobranca/regras/{alvo['id']}", headers=H, json={"ativa": True})
    r = c.delete(f"/painel/api/cobranca/regras/{alvo['id']}", headers=H)
    assert r.status_code == 200
    assert r.json()["ativa"] is False and r.json()["removida_em"]
    vivas = {x["id"] for x in c.get("/painel/api/cobranca/regras", headers=H).json()["regras"]}
    assert alvo["id"] not in vivas
    todas = c.get("/painel/api/cobranca/regras?incluir_removidas=1", headers=H).json()["regras"]
    assert alvo["id"] in {x["id"] for x in todas}
    with sqlite3.connect(DB) as conn:
        assert conn.execute("SELECT count(*) FROM cobranca_regra WHERE id = ?", (alvo["id"],)).fetchone()[0] == 1


def test_editar_regra_inexistente_e_404(c):
    assert c.put("/painel/api/cobranca/regras/99999", headers=H, json={"ativa": True}).status_code == 404


def test_nada_aqui_envia_mensagem():
    # 🚨 Guardar a regra não é disparar: nenhum caminho de envio nestes módulos.
    for mod in ("cobranca_gastos_tabelas.py", "cobranca_gastos.py",
                "routers/cobranca_regras_router.py", "routers/gastos_router.py"):
        txt = (RAIZ / "fpsl_weso/painel" / mod).read_text(encoding="utf-8")
        for proibido in ("httpx", "requests", "evolution", "sendText", "smtplib", "create_task"):
            assert proibido not in txt, (mod, proibido)


# ── gastos ───────────────────────────────────────────────────────────────────
def _gasto(c, **kw):
    corpo = {"data": "2026-12-05", "descricao": "Chips do mês", "valor": "1.234,56",
             "categoria": "Chips e telecom", "centro_custo": "Operação",
             "fornecedor": "Operadora X", "forma_pagamento": "Boleto"}
    corpo.update(kw)
    return c.post("/painel/api/gastos", headers=H, json=corpo)


def test_categorias_e_centros(c):
    r = c.get("/painel/api/gastos/categorias", headers=H)
    assert r.status_code == 200
    d = r.json()
    assert d["categorias"] == list(tabelas.CATEGORIAS) and len(d["categorias"]) == 9
    assert "Mensalidades" in d["centros_custo"]
    assert "(vários)" not in d["centros_custo"] and None not in d["centros_custo"]
    for x in ("Operação", "Administrativo", "Comercial"):
        assert x in d["centros_custo"]


def test_valor_em_reais_vira_centavos_no_servidor(c):
    r = _gasto(c)
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["valor_centavos"] == 123456
    assert g["competencia"] == "2026-12"
    assert g["por"] == "movizap:Iago Teste"


@pytest.mark.parametrize("valor", ["0", "0,00", "-5,00", "abc", "1,234"])
def test_valor_invalido_ou_nao_positivo_e_422(c, valor):
    assert _gasto(c, valor=valor).status_code == 422


def test_categoria_ou_centro_fora_da_lista_e_422(c):
    assert _gasto(c, categoria="Viagem").status_code == 422
    assert _gasto(c, centro_custo="Marte").status_code == 422


def test_total_soma_centavos_exatos(c):
    _gasto(c, data="2026-11-03", valor="0,10", descricao="a")
    _gasto(c, data="2026-11-04", valor="0,20", descricao="b")
    d = c.get("/painel/api/gastos?competencia=2026-11", headers=H).json()
    assert d["total_centavos"] == 30
    assert len(d["gastos"]) == 2


def test_editar_e_anular_com_motivo(c):
    g = _gasto(c, data="2026-10-10", valor="100,00").json()
    r = c.put(f"/painel/api/gastos/{g['id']}", headers=H, json={"valor": "150,50", "descricao": "corrigido"})
    assert r.status_code == 200, r.text
    assert r.json()["valor_centavos"] == 15050 and r.json()["descricao"] == "corrigido"
    assert c.post(f"/painel/api/gastos/{g['id']}/anular", headers=H, json={"motivo": ""}).status_code == 422
    r = c.post(f"/painel/api/gastos/{g['id']}/anular", headers=H, json={"motivo": "lançado em dobro"})
    assert r.status_code == 200 and r.json()["anulado_em"]
    d = c.get("/painel/api/gastos?competencia=2026-10", headers=H).json()
    assert d["gastos"] == [] and d["total_centavos"] == 0
    d = c.get("/painel/api/gastos?competencia=2026-10&incluir_anulados=1", headers=H).json()
    assert len(d["gastos"]) == 1
    # anulado não se edita
    assert c.put(f"/painel/api/gastos/{g['id']}", headers=H, json={"valor": "1,00"}).status_code == 409


def test_filtro_por_categoria(c):
    _gasto(c, data="2026-09-01", categoria="Pessoal", valor="10,00")
    _gasto(c, data="2026-09-02", categoria="Impostos e taxas", valor="20,00")
    d = c.get("/painel/api/gastos?competencia=2026-09&categoria=Pessoal", headers=H).json()
    assert [g["categoria"] for g in d["gastos"]] == ["Pessoal"]
    assert d["total_centavos"] == 1000


def test_csv_com_bom_ponto_e_virgula_e_virgula_decimal(c):
    r = c.get("/painel/api/gastos/csv?competencia=2026-12", headers=H)
    assert r.status_code == 200
    assert r.content.startswith(b"\xef\xbb\xbf")
    texto = r.content.decode("utf-8-sig")
    assert texto.splitlines()[0].count(";") >= 5
    assert "1234,56" in texto
    assert "gastos_2026-12" in r.headers.get("content-disposition", "")
