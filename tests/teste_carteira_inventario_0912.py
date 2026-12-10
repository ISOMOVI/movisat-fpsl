"""O inventário de cobrança se faz com a movimentação (09/12/2026, pend. 5 e 14).

🔵 Dele: *"os valores que serão cobrados deverão estar gerados na ficha de cada
cliente e daí disponíveis conforme a movimentação"*; aprovou executar hoje e a
tela de pareamento.

🚨 Escrito ANTES do código (M17.1). Banco TEMPORÁRIO próprio (nunca o
`data/fpsl.db`): gravar termo aqui escreve PDF e linhas, como na produção.

Lista do que passa a escrever (antes do código):
  gravar termo  -> carteira_placa (ENTRA/encerra) + carteira_ficha (com termo_id)
  falha nisso   -> carteira_inventario_falha (o termo grava mesmo assim)
  pareamento    -> carteira_placa (fonte 'pareamento') + carteira_ficha
"""
import asyncio
import pathlib
import sqlite3
import sys
import tempfile
from datetime import date, timedelta
from urllib.parse import quote

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = tempfile.mkdtemp(prefix="inventario_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import car_prefatura as pf  # noqa: E402
from fpsl_weso.painel import carteira_inventario as inv  # noqa: E402
from fpsl_weso.painel import carteira_tabelas as ct  # noqa: E402
from fpsl_weso.painel import contratos_registro as reg  # noqa: E402
from fpsl_weso.painel import contratos_tabelas  # noqa: E402
from fpsl_weso.painel.routers import car_router  # noqa: E402

A = "11111111000111"
B = "22222222000122"
UNICO = "33333333000133"
VARIOS = "44444444000144"
PASSADO = "2026-10-01"


def conn():
    c = sqlite3.connect(DB)
    contratos_tabelas.criar(c)
    contratos_tabelas.migrar(c)
    ct.criar(c)
    ct.migrar(c)
    return c


def semear(cnpj, numero, placa, valor, situacao="COBRAVEL", item="1"):
    with conn() as c:
        c.execute(
            """INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto,
                   placa_tipo, item, valor_vigente, situacao, fonte, por, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (cnpj, numero, inv.chave(placa), placa, "placa_br", item, valor,
             situacao, "planilha", "teste", "2026-12-02T00:00:00+00:00"))


_n = [9000]


def gravar(cnpj, eventos, tipo="ADITIVO", assinado_em=PASSADO):
    _n[0] += 1
    lido = {"numero": str(_n[0]), "perfil": tipo, "eventos": eventos}
    r = asyncio.run(reg.gravar_termo(
        cnpj, lido, assinado=True, assinado_em=assinado_em, origem="upload",
        enviado_por="teste", conteudo=f"%PDF-{_n[0]}".encode()))
    return r["termo_id"]


def linha(cnpj, placa):
    with conn() as c:
        c.row_factory = sqlite3.Row
        r = c.execute("SELECT * FROM carteira_placa WHERE cnpj=? AND placa_chave=? "
                      "ORDER BY id DESC LIMIT 1", (cnpj, inv.chave(placa))).fetchone()
        return dict(r) if r else None


def fichas(termo_id):
    with conn() as c:
        return c.execute("SELECT acao, placa_chave, valor_de, valor_para, fonte "
                         "FROM carteira_ficha WHERE termo_id=? ORDER BY id",
                         (termo_id,)).fetchall()


def test_instalacao_entra_com_o_valor_do_item_do_termo():
    tid = gravar(A, [{"acao": "ENTRA", "placa": "AAA1B23", "valor_mensal": "89,90"}])
    l = linha(A, "AAA1B23")
    assert l["situacao"] == "COBRAVEL" and l["valor_vigente"] == "89,90"
    assert l["fonte"] == "termo"
    assert fichas(tid) == [("ENTRA", inv.chave("AAA1B23"), None, "89,90", "termo")]


def test_sem_valor_no_termo_herda_o_valor_unico_do_cliente():
    semear(UNICO, "100", "UNI1A11", "61,90")
    semear(UNICO, "100", "UNI1A12", "61,90", item="2")
    gravar(UNICO, [{"acao": "ENTRA", "placa": "UNI1A13"}])
    l = linha(UNICO, "UNI1A13")
    assert l["valor_vigente"] == "61,90"
    assert "único" in (l["valor_motivo"] or "")


def test_sem_valor_e_cliente_com_valores_diferentes_fica_SEM_VALOR_nunca_zero():
    semear(VARIOS, "200", "VAR1A11", "61,90")
    semear(VARIOS, "200", "VAR1A12", "89,90", item="2")
    gravar(VARIOS, [{"acao": "ENTRA", "placa": "VAR1A13"}])
    l = linha(VARIOS, "VAR1A13")
    assert l["situacao"] == "COBRAVEL"
    assert l["valor_vigente"] is None


def test_substituicao_tira_a_antiga_e_a_nova_entra_com_o_MESMO_valor():
    semear(A, "300", "OLD1A11", "70,00")
    tid = gravar(A, [{"acao": "SAI", "placa": "OLD1A11"},
                     {"acao": "ENTRA", "placa": "NEW1B22"}], tipo="SUBSTITUICAO")
    assert linha(A, "OLD1A11")["situacao"] == "ENCERRADA"
    nova = linha(A, "NEW1B22")
    assert nova["valor_vigente"] == "70,00" and nova["situacao"] == "COBRAVEL"
    acoes = [f[0] for f in fichas(tid)]
    assert acoes.count("SAI") == 1 and acoes.count("ENTRA") == 1


def test_rescisao_com_aviso_vencido_encerra_e_a_ficha_guarda_o_valor_que_saiu():
    # Mesma régua do motor de contratos: fim = assinatura + 90 dias de aviso.
    gravar(A, [{"acao": "ENTRA", "placa": "RES1A11", "valor_mensal": "65,00"}],
           assinado_em="2025-12-01")
    tid = gravar(A, [{"acao": "RESCINDE", "placa": "RES1A11"}], tipo="RESCISAO",
                 assinado_em="2026-01-10")
    assert linha(A, "RES1A11")["situacao"] == "ENCERRADA"
    assert ("SAI", inv.chave("RES1A11"), "65,00", None, "termo") in fichas(tid)


def test_rescisao_em_aviso_previo_cobra_ate_a_data_de_fim():
    hoje = date.today()
    gravar(A, [{"acao": "ENTRA", "placa": "FUT1A11", "valor_mensal": "65,00"}],
           assinado_em="2025-12-01")
    gravar(A, [{"acao": "RESCINDE", "placa": "FUT1A11"}], tipo="RESCISAO",
           assinado_em=hoje.isoformat())
    fim = (hoje + timedelta(days=90)).isoformat()
    l = linha(A, "FUT1A11")
    assert l["situacao"] == "COBRAVEL" and l["encerra_em"] == fim
    with conn() as c:
        agora = pf.valores_da_carteira(c, competencia=date.today().strftime("%Y-%m"))
        depois = pf.valores_da_carteira(c, competencia="2099-01")
    assert (A, inv.chave("FUT1A11")) in agora
    assert (A, inv.chave("FUT1A11")) not in depois


def test_rescisao_ANTIGA_anexada_hoje_nao_encerra_placa_que_voltou_depois():
    # O lote de assinados (`contratos_assinados.py`) anexa PDF a termo antigo.
    # Se a placa voltou por um termo posterior, o motor a sustenta: não encerra.
    gravar(A, [{"acao": "ENTRA", "placa": "REE1A11", "valor_mensal": "60,00"}],
           assinado_em="2026-06-01")
    with conn() as c:
        c.execute("INSERT INTO contrato_termo (cnpj, numero, empresa, tipo, assinado, "
                  "assinado_em, origem, enviado_por, enviado_em) VALUES (?,?,?,?,?,?,?,?,?)",
                  (A, "1", "MOVISAT", "RESCISAO", 1, "2025-02-01", "carga", "t", "x"))
        tid = c.execute("SELECT max(id) FROM contrato_termo").fetchone()[0]
        c.execute("INSERT INTO contrato_evento (termo_id, placa_chave, placa_texto, acao, "
                  "fonte, criado_em) VALUES (?,?,?,?,?,?)",
                  (tid, inv.chave("REE1A11"), "REE1A11", "RESCINDE", "assinado", "x"))
        reg.recalcular(c, A)
        r = inv.aplicar_termo(c, tid, "teste")
    assert linha(A, "REE1A11")["situacao"] == "COBRAVEL"
    assert r["ignoradas"] >= 1


def test_transferencia_sai_do_cedente_e_entra_no_novo_titular_com_o_mesmo_valor():
    semear(A, "500", "TRF1C33", "55,00")
    gravar(B, [{"acao": "ENTRA", "placa": "TRF1C33"}])
    assert linha(B, "TRF1C33")["valor_vigente"] == "55,00"
    assert linha(A, "TRF1C33")["situacao"] == "ENCERRADA"


def test_regravar_o_mesmo_termo_nao_duplica():
    tid = gravar(A, [{"acao": "ENTRA", "placa": "IDE1A11", "valor_mensal": "50,00"}])
    with conn() as c:
        antes = c.execute("SELECT count(*) FROM carteira_ficha").fetchone()[0]
        inv.aplicar_termo(c, tid, "teste")
        inv.aplicar_termo(c, tid, "teste")
        depois = c.execute("SELECT count(*) FROM carteira_ficha").fetchone()[0]
        n = c.execute("SELECT count(*) FROM carteira_placa WHERE placa_chave=?",
                      (inv.chave("IDE1A11"),)).fetchone()[0]
    assert antes == depois and n == 1


def test_falha_no_inventario_nao_impede_o_termo_e_fica_registrada(monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("defeito de teste")
    monkeypatch.setattr(inv, "aplicar_termo", quebra)
    tid = gravar(A, [{"acao": "ENTRA", "placa": "FAL1A11", "valor_mensal": "10,00"}])
    with conn() as c:
        assert c.execute("SELECT count(*) FROM contrato_termo WHERE id=?", (tid,)).fetchone()[0] == 1
        f = c.execute("SELECT erro FROM carteira_inventario_falha WHERE termo_id=?", (tid,)).fetchone()
    assert f and "defeito de teste" in f[0]
    assert linha(A, "FAL1A11") is None


# ── rotas ────────────────────────────────────────────────────────────────────
CHAVE = "zz-chave-inventario"


@pytest.fixture(scope="module")
def cliente():
    settings.ponte_fpsl_segredo = CHAVE
    app = FastAPI()
    app.include_router(car_router.router)
    with TestClient(app) as c:
        yield c


CAB = {"X-Ponte-Key": CHAVE, "X-Ponte-Usuario": quote("Teste Pareamento")}


def test_rota_do_inventario_traz_placas_e_historico(cliente):
    r = cliente.get(f"/painel/api/car/inventario/{A}", headers=CAB)
    assert r.status_code == 200, r.text
    d = r.json()
    chaves = {p["placa_chave"] for p in d["placas"]}
    assert inv.chave("AAA1B23") in chaves
    assert any(f["acao"] == "ENTRA" for f in d["ficha"])
    assert "falhas" in d


def test_pareamento_sugere_pela_substituicao_e_casa_e_desfaz(cliente):
    P = "55555555000155"
    semear(P, "600", "PLA1A11", "71,00")   # linha da planilha sem placa ativa
    semear(P, "600", "OUT1A11", "93,00", item="2")
    # O contrato tem a placa NOVA ativa, sem valor; a troca está num termo
    # gravado ANTES do inventário existir (sem ficha): simula com eventos diretos.
    with conn() as c:
        c.execute("INSERT INTO contrato_termo (cnpj, numero, empresa, tipo, assinado, "
                  "origem, enviado_por, enviado_em) VALUES (?,?,?,?,?,?,?,?)",
                  (P, "77", "MOVISAT", "SUBSTITUICAO", 1, "carga", "t", "x"))
        tid = c.execute("SELECT max(id) FROM contrato_termo").fetchone()[0]
        for acao, pl in (("SAI", "PLA1A11"), ("ENTRA", "NOV1A11")):
            c.execute("INSERT INTO contrato_evento (termo_id, placa_chave, placa_texto, acao, "
                      "fonte, criado_em) VALUES (?,?,?,?,?,?)",
                      (tid, inv.chave(pl), pl, acao, "assinado", "x"))
        c.execute("INSERT INTO contrato_placa (cnpj, placa_chave, placa_texto, situacao, base, "
                  "calculado_em) VALUES (?,?,?,?,?,?)",
                  (P, inv.chave("NOV1A11"), "NOV1A11", "ATIVA", "assinado", "x"))
    r = cliente.get("/painel/api/car/pareamento", headers=CAB)
    assert r.status_code == 200, r.text
    cli = next(x for x in r.json()["clientes"] if x["cnpj"] == P)
    sem = next(x for x in cli["contrato_sem_par"] if x["placa_chave"] == inv.chave("NOV1A11"))
    assert sem["sugestao"] and sem["sugestao"]["regra"] == "substituicao"
    linha_id = sem["sugestao"]["carteira_placa_id"]

    r = cliente.post("/painel/api/car/pareamento", headers=CAB,
                     json={"cnpj": P, "placa_contrato": "NOV1A11", "carteira_placa_id": linha_id})
    assert r.status_code == 200, r.text
    nova = linha(P, "NOV1A11")
    assert nova["valor_vigente"] == "71,00" and nova["fonte"] == "pareamento"
    assert "Teste Pareamento" in nova["por"]
    casadas = cliente.get("/painel/api/car/pareamento", headers=CAB).json()["casadas"]
    assert any(c["cnpj"] == P and c["placa_chave"] == inv.chave("NOV1A11") for c in casadas)
    # casar de novo a mesma linha é recusado
    r2 = cliente.post("/painel/api/car/pareamento", headers=CAB,
                      json={"cnpj": P, "placa_contrato": "NOV1A11", "carteira_placa_id": linha_id})
    assert r2.status_code == 400

    r = cliente.post("/painel/api/car/pareamento/desfazer", headers=CAB,
                     json={"cnpj": P, "placa_contrato": "NOV1A11"})
    assert r.status_code == 200, r.text
    assert linha(P, "NOV1A11") is None
    with conn() as c:
        assert c.execute("SELECT pareada_placa FROM carteira_placa WHERE id=?",
                         (linha_id,)).fetchone()[0] is None
