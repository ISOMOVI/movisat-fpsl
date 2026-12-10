"""A ponte de CADASTRO (09/12/2026, mescla 2.2b): o MoviZap lê as entidades do FPSL.

🚨 Escrito ANTES da rota (M17.1). Banco temporário, apontado antes de qualquer
import do pacote; nada toca o `data/fpsl.db`.
"""
import pathlib
import sqlite3
import sys
import tempfile

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = tempfile.mkdtemp(prefix="cadastro_ponte_")
DB = pathlib.Path(TMP) / "fpsl_teste.db"

from fpsl_weso import storage  # noqa: E402
storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import cadastro_tabelas as tabelas  # noqa: E402

CHAVE = "zz-chave-de-teste-cadastro"


@pytest.fixture(scope="module")
def cliente():
    from fpsl_weso.routers import cadastro_ponte
    conn = sqlite3.connect(str(DB))
    tabelas.criar(conn)
    tabelas.migrar(conn)
    conn.executemany(
        "INSERT INTO cadastro_empresa (cnpj, tipo_pessoa, razao, fantasia, email, ativo, "
        "fonte, harmonit_id, atualizado_em, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [("11222333000144", 1, "ZZ TESTE LTDA", "ZZ", "zz@x.com", 1, "harmonit", 998063,
          "2026-12-09T10:00:00", "2026-12-01"),
         ("55666777000188", 1, "ZZ CONTRATO SA", None, None, 1, "contrato", None,
          "2026-12-01T10:00:00", "2026-12-01")])
    conn.commit()
    conn.close()
    app = FastAPI()
    app.include_router(cadastro_ponte.router)
    return TestClient(app)


@pytest.fixture(autouse=True)
def chave(monkeypatch):
    monkeypatch.setattr(settings, "ponte_fpsl_segredo", CHAVE)


def test_sem_chave_e_401(cliente):
    assert cliente.get("/api/cadastro/entidades").status_code in (401, 422)
    assert cliente.get("/api/cadastro/entidades",
                       headers={"X-Ponte-Key": "errada"}).status_code == 401


def test_devolve_as_entidades_com_a_origem(cliente):
    r = cliente.get("/api/cadastro/entidades", headers={"X-Ponte-Key": CHAVE})
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 2
    por = {e["documento"]: e for e in d["entidades"]}
    assert por["11222333000144"]["origem"] == "harmonit"
    assert por["11222333000144"]["harmonit_id"] == 998063
    assert por["55666777000188"]["origem"] == "contrato"
    assert por["55666777000188"]["harmonit_id"] is None
    assert "cnpj" not in por["11222333000144"]


def test_desde_filtra_pela_atualizacao(cliente):
    r = cliente.get("/api/cadastro/entidades?desde=2026-12-05",
                    headers={"X-Ponte-Key": CHAVE})
    assert [e["documento"] for e in r.json()["entidades"]] == ["11222333000144"]


def test_a_rota_esta_registrada_no_app_de_verdade():
    """🚨 PEDIR A ROTA, NÃO CONTAR A LISTA: os routers incluídos viram
    `_IncludedRouter` e não aparecem em `app.routes` (é por isso que a
    varredura de sombra só via 17 das 37). Sem a rota, o app real dá 404."""
    import main  # o app do FPSL, o mesmo do `uvicorn main:app`
    r = TestClient(main.app).get("/api/cadastro/entidades", headers={"X-Ponte-Key": "errada"})
    assert r.status_code == 401, r.status_code
