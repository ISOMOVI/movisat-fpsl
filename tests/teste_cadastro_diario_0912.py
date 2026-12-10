"""O Cadastro diário (09/12, mescla 2.2a): espelho + semeadura sem botão.

🚨 Escrito ANTES do script (M17.1). Banco temporário; o Harmonit é dublê.
"""
import asyncio
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))
TMP = tempfile.mkdtemp(prefix="cadastro_diario_")
DB = pathlib.Path(TMP) / "fpsl_teste.db"

from fpsl_weso import storage  # noqa: E402
storage.DB_PATH = DB


def _erp(caminho, params=None):
    async def _f(caminho, params=None):
        if params and params.get("skip", 0) > 0:
            return {"lista": [], "sumario": {"contador": 1}}
        return {"lista": [{"id": 998063, "nome": "ZZ PASTELARIA VELASCO", "nomeFantasia": "ZZ",
                           "cnpJ_CPF": "11.222.333/0001-44", "tipoPessoa": 1, "ativo": True,
                           "contatoPrincipal": {"email": "zz@x.com"}}],
                "sumario": {"contador": 1}}
    return _f


def test_espelho_e_semeadura_sem_botao(monkeypatch):
    import cadastro_diario as cd
    from fpsl_weso.painel.routers import cadastros_router as R

    async def nada():
        return None
    monkeypatch.setattr(cd, "start_harmonit_client", nada)
    monkeypatch.setattr(R, "harmonit_get", _erp(None))
    r = asyncio.run(cd.rodar())
    assert r["espelho"]["depois"] == 1
    assert r["semeadura"]["criadas"]["harmonit"] == 1
    conn = sqlite3.connect(str(DB))
    linha = conn.execute("SELECT razao, fonte, atualizado_por FROM cadastro_empresa "
                         "WHERE cnpj = '11222333000144'").fetchone()
    assert linha == ("ZZ PASTELARIA VELASCO", "harmonit", "rotina-cadastro")


def test_ficha_editada_a_mao_continua_preservada(monkeypatch):
    import cadastro_diario as cd
    from fpsl_weso.painel.routers import cadastros_router as R
    conn = sqlite3.connect(str(DB))
    conn.execute("UPDATE cadastro_empresa SET fonte='manual', razao='CORRIGIDO A MAO' "
                 "WHERE cnpj='11222333000144'")
    conn.commit()

    async def nada():
        return None
    monkeypatch.setattr(cd, "start_harmonit_client", nada)
    monkeypatch.setattr(R, "harmonit_get", _erp(None))
    r = asyncio.run(cd.rodar())
    assert r["semeadura"]["preservadas_manuais"] == 1
    assert sqlite3.connect(str(DB)).execute(
        "SELECT razao FROM cadastro_empresa WHERE cnpj='11222333000144'").fetchone()[0] == "CORRIGIDO A MAO"
