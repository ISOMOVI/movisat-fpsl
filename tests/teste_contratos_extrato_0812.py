"""O extrato da aba Operações para a Movimentação (08/12/2026) — ver
`fpsl_weso/painel/contratos_extrato.py`.

🔵 Plano dele, 08/12: *"o grid é um extrato dessa movimentação da aba
'Operações'... tipos de termo, OS's criadas, quem, dia, hora, e resultado da
importação"*. A lista vem inteira; paginar e filtrar é da tela.

🚨 BANCO TEMPORÁRIO, DECLARADO EM `DB`. Sem `DB` no módulo o fixture autouse do
`conftest.py` reaponta `storage.DB_PATH` para a PRODUÇÃO antes de cada teste —
foi assim que, em 08/12, um teste gravou 5 OS falsas no `os_historico` real.
Toda semeadura passa pela guarda `_so_no_temporario()`.
"""
import pathlib
import sqlite3
import sys
import tempfile

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso import storage  # noqa: E402

DB = pathlib.Path(tempfile.mkdtemp(prefix="extrato_0812_")) / "fpsl.db"
storage.DB_PATH = DB
storage.init_db()

from fpsl_weso.painel import contratos_extrato as ext  # noqa: E402
from fpsl_weso.painel import operacoes_registro  # noqa: E402


def _so_no_temporario():
    assert storage.DB_PATH == DB, f"recusado: o banco é {storage.DB_PATH}"


@pytest.fixture(scope="module", autouse=True)
def base():
    storage.DB_PATH = DB
    _so_no_temporario()
    operacoes_registro._criar()           # o MESMO esquema da aba Operações
    _so_no_temporario()
    with sqlite3.connect(DB) as c:
        lotes = (("L1", "2026-12-08T12:03:46+00:00", "Claudia", "aditivo", "8971", 3, None),
                 ("L2", "2026-12-08T11:59:59+00:00", "Claudia", "transferencia_novo_titular", "8973", 4,
                  "2026-12-08T12:01:05+00:00"),
                 ("L3", "2026-12-07T20:35:18+00:00", "Thiago", "rescisao", "8965", 4,
                  "2026-12-07T21:10:38+00:00"),
                 ("L4", "2026-12-06T10:00:00+00:00", "Erika", "manutencao_local", None, 4,
                  "2026-12-06T10:05:00+00:00"))
        for l in lotes:
            c.execute("""INSERT INTO operacoes_lote (lote, criado_em, usuario, perfil, termo, etapa, encerrado_em)
                         VALUES (?,?,?,?,?,?,?)""", l)
        for lote, acao in (("L2", "criado"), ("L2", "falhou"), ("L3", "criado"), ("L3", "criado"),
                           ("L3", "criado_incompleto")):
            c.execute("""INSERT INTO operacoes_passo (lote, criado_em, etapa, sistema, acao)
                         VALUES (?, '2026-12-08T12:00:00+00:00', 4, 'harmonit', ?)""", (lote, acao))
        # passo de OUTRA etapa não pode contar como OS
        c.execute("""INSERT INTO operacoes_passo (lote, criado_em, etapa, sistema, acao)
                     VALUES ('L1', '2026-12-08T12:00:00+00:00', 3, 'harmonit', 'criado')""")
    yield


def _extrato():
    _so_no_temporario()
    with sqlite3.connect(DB) as c:
        return ext.extrato(c)


def test_um_item_por_lote_o_mais_recente_primeiro_e_lista_inteira():
    r = _extrato()
    assert r["total"] == 4 and [i["id"] for i in r["itens"]] == ["L1", "L2", "L3", "L4"]


def test_as_colunas_que_ele_pediu():
    item = _extrato()["itens"][0]
    assert {"perfil", "termo", "os_criadas", "os_falharam", "quem", "dia", "hora",
            "resultado"} <= set(item)
    assert (item["perfil"], item["termo"], item["quem"]) == ("aditivo", "8971", "Claudia")


def test_contagem_e_resultado():
    l1, l2, l3, l4 = _extrato()["itens"]
    # passo de outra etapa não conta como OS
    assert (l1["os_criadas"], l1["os_falharam"], l1["resultado"]) == (0, 0, "parado na etapa 3")
    # 🚨 encerrado com falha NÃO é sucesso — o caso real do termo 8973
    assert (l2["os_criadas"], l2["os_falharam"], l2["resultado"]) == (1, 1, "com falha")
    assert (l3["os_criadas"], l3["os_incompletas"], l3["resultado"]) == (3, 1, "incompleto")
    assert (l4["os_criadas"], l4["resultado"]) == (0, "concluído sem OS")


def test_dia_e_hora_de_brasilia():
    l1 = _extrato()["itens"][0]
    assert (l1["dia"], l1["hora"]) == ("08/12/2026", "09:03")  # 12:03Z
    assert ext._quando(None) == (None, None) and ext._quando("lixo") == (None, None)


# ─────────────── HTTP (rota nova pede teste HTTP) ───────────────

@pytest.fixture(scope="module")
def cliente():
    from fastapi.testclient import TestClient
    import main as app_main
    from fpsl_weso.painel import auth as _auth
    c = TestClient(app_main.app)

    def como(abas):
        app_main.app.dependency_overrides[_auth.get_usuario_painel] = lambda: {
            "id": 1, "login": "zz_teste", "email": "zz@exemplo.test",
            "owner": False, "abas": list(abas)}
    yield c, como
    app_main.app.dependency_overrides.clear()


def test_rota_responde_com_contratos_e_recusa_sem(cliente):
    _so_no_temporario()
    c, como = cliente
    como(["contratos"])
    r = c.get("/painel/api/contratos/visao/extrato-operacoes")
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 4 and r.json()["itens"][1]["resultado"] == "com falha"
    como(["operacoes"])
    assert c.get("/painel/api/contratos/visao/extrato-operacoes").status_code == 403
