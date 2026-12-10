"""A identidade da ponte nas rotas do PAINEL (09/12/2026).

🔵 Dele, 09/12: as telas do Financeiro, Contratual e Cadastro migram para o
MoviZap e *"escrita já"* pela ponte. O MoviZap chama as MESMAS rotas que o
HTML do FPSL chama (`/painel/api/...`), com a `X-Ponte-Key` e o NOME de quem
age (`X-Ponte-Usuario`), e o FPSL grava esse nome como autor.

🚨 Escrito ANTES do código (M17.1). App mínimo: só a dependência é medida.
"""
import pathlib
import sys
from urllib.parse import quote

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi import Depends, FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import auth  # noqa: E402

CHAVE = "zz-chave-de-teste-identidade"


@pytest.fixture(scope="module")
def cliente():
    antes = settings.ponte_fpsl_segredo
    settings.ponte_fpsl_segredo = CHAVE
    app = FastAPI()

    @app.get("/aba")
    async def aba(u: dict = Depends(auth.requer_aba("financeiro"))):
        return {"login": u["login"], "ponte": u.get("ponte", False)}

    @app.get("/owner")
    async def owner(u: dict = Depends(auth.get_owner_painel)):
        return {"login": u["login"]}

    with TestClient(app) as c:
        yield c
    settings.ponte_fpsl_segredo = antes


def cab(chave=CHAVE, nome="Iago Souza"):
    h = {"X-Ponte-Key": chave}
    if nome is not None:
        h["X-Ponte-Usuario"] = quote(nome)
    return h


def test_chave_e_nome_passam_e_o_autor_e_quem_age(cliente):
    r = cliente.get("/aba", headers=cab(nome="Érika Gonçalves"))
    assert r.status_code == 200, r.text
    assert r.json() == {"login": "movizap:Érika Gonçalves", "ponte": True}


def test_chave_errada_e_401(cliente):
    assert cliente.get("/aba", headers=cab(chave="errada")).status_code == 401


def test_sem_nome_de_quem_age_e_401(cliente):
    assert cliente.get("/aba", headers=cab(nome=None)).status_code == 401


def test_nome_vazio_e_401(cliente):
    assert cliente.get("/aba", headers=cab(nome="   ")).status_code == 401


def test_sem_nada_continua_recusando_como_antes(cliente):
    assert cliente.get("/aba").status_code == 401


def test_ponte_sem_segredo_configurado_nao_abre(cliente):
    settings.ponte_fpsl_segredo = ""
    try:
        assert cliente.get("/aba", headers=cab(chave="")).status_code == 401
    finally:
        settings.ponte_fpsl_segredo = CHAVE


def test_a_ponte_nao_gerencia_usuarios_do_fpsl(cliente):
    # 🚨 Gestão de contas do FPSL é do owner DE LÁ: a ponte não alcança.
    assert cliente.get("/owner", headers=cab()).status_code == 403
