# -*- coding: utf-8 -*-
"""OS ANTERIOR AO CORTE QUE TEM PEDIDO, e o VALOR que acompanha a OS (11/12).

🔵 Dele (11/12): *"Se tiver alguma OS antes [do corte] exiba ela neste, mas
informe isso - e se houver pedido de tecnico de OS antes da data corte,
consulte apenas ela - para as proximas"* · e, sobre o valor: a referência é o
pedido + o orçamento; a OS é corrigida e o quadro tem de enxergar a correção.

📏 O que foi medido antes: a OS 17220 foi corrigida no Harmonit (80 -> 100) e o
artefato seguiu com 80, porque o valor só era lido no nascimento; as OS 17006,
17007 e 17008 (13/10) tinham pedido aberto e estavam escondidas pelo corte.

🚨 POR HTTP também (`feedback_rota_nova_pede_teste_http`): a porta é a mesma
`POST /api/pagamento/varrer`, com `os_do_pedido`.
🚨 BANCO TEMPORÁRIO, apontado ANTES de qualquer import do pacote.
"""
import json
import pathlib
import sys
import tempfile

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="pagamento_pedido_")
DB = pathlib.Path(TMP) / "fpsl_teste.db"

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import pagamento_tabelas  # noqa: E402
from fpsl_weso.painel.templates_config import (KM_DESLOCAMENTO_ID,  # noqa: E402
                                               PAGAMENTO_TECNICO_ID)
from fpsl_weso.routers import pagamento_ponte  # noqa: E402
from fpsl_weso.services import pagamento_servico  # noqa: E402


CHAVE = "zz-chave-de-teste"
CAB = {"X-Ponte-Key": CHAVE}
VELASCO = 998063
FRANCK = 14262
CORTE = "2026-11-01"


@pytest.fixture(autouse=True)
def segredo(monkeypatch):
    monkeypatch.setattr(settings, "ponte_fpsl_segredo", CHAVE)


@pytest.fixture
def cliente():
    app = FastAPI()
    app.include_router(pagamento_ponte.router)
    return TestClient(app)


def _materiais(pagamento, km):
    return json.dumps([{"idProduto": PAGAMENTO_TECNICO_ID, "valorTotal": pagamento},
                       {"idProduto": KM_DESLOCAMENTO_ID, "valorTotal": km}])


def _os(conn, numero, data_previsao, *, pagamento=120.0, km=10.0):
    conn.execute(
        "INSERT INTO os_historico (numero_os, cliente_id, materiais_json, "
        "  tecnicos_json, termo, data_previsao, atualizado_em, visto_em, "
        "  excluida, situacao_id) "
        "VALUES (?, ?, ?, ?, '8952', ?, "
        "        '2026-11-23T12:00:00+00:00', '2026-11-23T12:00:00+00:00', "
        "        0, 15694)",
        (numero, VELASCO, _materiais(pagamento, km),
         json.dumps([{"usuarioId": FRANCK, "nomeTecnico": "Franck"}]),
         data_previsao))


def _mudar_a_os(numero, pagamento, km):
    with storage._connect() as conn:
        conn.execute("UPDATE os_historico SET materiais_json = ? WHERE numero_os = ?",
                     (_materiais(pagamento, km), numero))
        conn.commit()


@pytest.fixture(autouse=True)
def base():
    """Duas OS antes do corte (01/11), uma depois e uma sem valor."""
    with storage._connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS os_historico (
                numero_os INTEGER PRIMARY KEY, cliente_id INTEGER,
                data_previsao TEXT, atualizado_em TEXT, visto_em TEXT,
                excluida INTEGER DEFAULT 0, materiais_json TEXT,
                situacao_id INTEGER, tecnicos_json TEXT, termo TEXT,
                tipo INTEGER, status_str TEXT, n_oficinas INTEGER)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tecnicos (
                tecnico_id INTEGER PRIMARY KEY, nome TEXT NOT NULL,
                excluido INTEGER NOT NULL DEFAULT 0, atualizado_em TEXT)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS datascope_respostas (
                form_answer_id INTEGER PRIMARY KEY, numero_os INTEGER,
                form_state TEXT, updated_at TEXT, sincronizado_em TEXT)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                harmonit_id INTEGER PRIMARY KEY, cnpjcpf TEXT, criado_em TEXT)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS contrato_cliente (
                cnpj TEXT PRIMARY KEY, nome TEXT, nome_fonte TEXT,
                atualizado_em TEXT, atualizado_por TEXT)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tipos_os (
                tipo_id INTEGER PRIMARY KEY, nome TEXT, codigo TEXT,
                atualizado_em TEXT)
        """)
        pagamento_tabelas.criar(conn)
        for t in ("os_historico", "tecnicos", "datascope_respostas",
                  "clientes", "contrato_cliente", "tipos_os", "config",
                  "pagamento_artefato", "pagamento_lote", "pagamento_evento"):
            conn.execute("DELETE FROM %s" % t)
        conn.execute(
            "INSERT INTO tecnicos (tecnico_id, nome, excluido, atualizado_em) "
            "VALUES (?, 'Franck', 0, '2026-11-18')", (FRANCK,))
        _os(conn, 990100, "21/09/2026 09:00:00")              # antes do corte
        _os(conn, 990200, "13/10/2026 09:00:00")              # antes do corte
        _os(conn, 990400, "18/11/2026 09:00:00")              # depois
        _os(conn, 990500, "10/10/2026 09:00:00", pagamento=0.0, km=0.0)  # sem valor
        conn.commit()
    assert pagamento_servico.definir_desde(CORTE, por="teste")["ok"]
    yield


def _artefato(numero):
    with storage._connect() as conn:
        conn.row_factory = None
        r = conn.execute(
            "SELECT valor_pagamento, valor_km, por_pedido, coluna, lote_id "
            "  FROM pagamento_artefato WHERE numero_os = ?", (numero,)).fetchone()
    return r


def _no_quadro():
    q = pagamento_servico.quadro()
    return {a["numero_os"]: a for col in q["colunas"] for card in col["cards"]
            for a in card["artefatos"]}


def _eventos(acao):
    with storage._connect() as conn:
        return conn.execute(
            "SELECT de, para, por FROM pagamento_evento WHERE acao = ? ORDER BY id",
            (acao,)).fetchall()


# ------------------------------------------------------------ a coluna nova
def test_a_coluna_por_pedido_existe_e_entra_em_banco_antigo():
    with storage._connect() as conn:
        assert "por_pedido" in {r[1] for r in conn.execute(
            "PRAGMA table_info(pagamento_artefato)").fetchall()}
        # banco criado ANTES da coluna: o `criar` acrescenta, sem perder linha
        conn.execute("ALTER TABLE pagamento_artefato DROP COLUMN por_pedido")
        pagamento_tabelas.criar(conn)
        assert "por_pedido" in {r[1] for r in conn.execute(
            "PRAGMA table_info(pagamento_artefato)").fetchall()}
        conn.commit()


# ------------------------------------------------------- a regra do corte
def test_sem_pedido_a_os_anterior_ao_corte_nem_nasce():
    pagamento_servico.varrer(horas=None)
    assert _artefato(990100) is None and _artefato(990200) is None
    assert _artefato(990400) is not None


def test_com_pedido_a_os_anterior_ao_corte_entra_so_ela_e_o_quadro_informa():
    pagamento_servico.varrer(horas=None)
    r = pagamento_servico.trazer_do_pedido([990200], pedido="pedido #8258", por="Iago")
    assert r["ok"] is True and r["os"] == {990200: "no_quadro"}
    # 🚨 SÓ ELA: a outra anterior ao corte continua fora
    assert _artefato(990100) is None
    assert _artefato(990200)[2] == "pedido #8258"
    quadro = _no_quadro()
    assert quadro[990200]["antes_do_corte"] is True
    assert quadro[990200]["por_pedido"] == "pedido #8258"
    assert quadro[990400]["antes_do_corte"] is False
    assert quadro[990400]["por_pedido"] is None
    assert _eventos("trazer_por_pedido") == [(None, "pedido #8258", "Iago")]


def test_trazer_duas_vezes_nao_duplica_nem_regrava_a_marca():
    pagamento_servico.trazer_do_pedido([990200], pedido="pedido #1")
    pagamento_servico.trazer_do_pedido([990200], pedido="pedido #2")
    with storage._connect() as conn:
        assert conn.execute("SELECT count(*) FROM pagamento_artefato "
                            "WHERE numero_os = 990200").fetchone()[0] == 1
    assert _artefato(990200)[2] == "pedido #1"
    assert len(_eventos("trazer_por_pedido")) == 1


def test_os_depois_do_corte_pedida_nao_ganha_a_marca():
    r = pagamento_servico.trazer_do_pedido([990400], pedido="pedido #9")
    assert r["os"] == {990400: "no_quadro"}
    assert _artefato(990400)[2] is None
    assert _no_quadro()[990400]["antes_do_corte"] is False


def test_a_resposta_diz_o_que_houve_com_cada_os():
    r = pagamento_servico.trazer_do_pedido([990200, 990500, 123456], pedido="pedido #7")
    assert r["os"] == {990200: "no_quadro", 990500: "sem_valor", 123456: "fora_do_cache"}
    assert pagamento_servico.trazer_do_pedido([], pedido="x") == {"ok": True, "os": {}}


def test_a_rodada_restrita_nao_carimba_o_varrido_em():
    pagamento_servico.trazer_do_pedido([990200], pedido="pedido #7")
    assert pagamento_servico.varrido_em() == ""
    pagamento_servico.varrer(horas=None)
    assert pagamento_servico.varrido_em() != ""


def test_artefato_antigo_que_ja_existia_escondido_passa_a_aparecer_com_pedido():
    """As OS 17006-17008 nasceram ANTES de existir o corte e ficaram escondidas."""
    with storage._connect() as conn:
        conn.execute(
            "INSERT INTO pagamento_artefato (tecnico_id, tecnico_nome, numero_os, "
            " valor_pagamento, valor_km, data_os, coluna, criado_em, atualizado_em) "
            "VALUES (?, 'Franck', 990200, 120, 10, '13/10/2026 09:00:00', "
            "        'movimentacao', 'x', 'x')", (FRANCK,))
        conn.commit()
    assert 990200 not in _no_quadro()
    pagamento_servico.trazer_do_pedido([990200], pedido="pedido #8258")
    assert _no_quadro()[990200]["antes_do_corte"] is True


# --------------------------------------------------- o valor acompanha a OS
def test_o_valor_do_artefato_fora_de_lote_acompanha_a_os():
    pagamento_servico.varrer(horas=None)
    assert _artefato(990400)[:2] == (120.0, 10.0)
    _mudar_a_os(990400, 130.0, 35.3)
    resumo = pagamento_servico.varrer(horas=None)
    assert resumo["valor_atualizado"] == 1 and resumo["ja_existiam"] == 1
    assert _artefato(990400)[:2] == (130.0, 35.3)
    assert _eventos("atualizar_valor") == [("120.00 + 10.00", "130.00 + 35.30", "varredura")]
    # sem mudança na OS, a rodada seguinte não gera evento
    assert pagamento_servico.varrer(horas=None)["valor_atualizado"] == 0
    assert len(_eventos("atualizar_valor")) == 1


def test_a_varredura_nao_muda_o_valor_de_artefato_em_lote():
    pagamento_servico.varrer(horas=None)
    with storage._connect() as conn:
        conn.execute("INSERT INTO pagamento_lote (id, tecnico_id, coluna, criado_em, atualizado_em) "
                     "VALUES (77, ?, 'validacao', 'x', 'x')", (FRANCK,))
        conn.execute("UPDATE pagamento_artefato SET coluna = 'validacao', lote_id = 77 "
                     "WHERE numero_os = 990400")
        conn.commit()
    _mudar_a_os(990400, 230.0, 10.0)
    assert pagamento_servico.varrer(horas=None)["valor_atualizado"] == 0
    assert _artefato(990400)[:2] == (120.0, 10.0)
    # o gesto explícito muda, e deixa o antes e o depois no log
    r = pagamento_servico.atualizar_valor_em_lote(990400, por="Iago")
    assert r["ok"] is True and r["mudou"] is True
    assert _artefato(990400)[:2] == (230.0, 10.0)
    assert _eventos("atualizar_valor") == [("120.00 + 10.00", "230.00 + 10.00", "Iago")]
    assert pagamento_servico.atualizar_valor_em_lote(990400)["mudou"] is False


def test_depois_do_arquivo_do_procfy_o_valor_nao_muda_nem_por_gesto():
    pagamento_servico.varrer(horas=None)
    with storage._connect() as conn:
        conn.execute("INSERT INTO pagamento_lote (id, tecnico_id, coluna, criado_em, atualizado_em) "
                     "VALUES (78, ?, 'procfy', 'x', 'x')", (FRANCK,))
        conn.execute("UPDATE pagamento_artefato SET coluna = 'procfy', lote_id = 78 "
                     "WHERE numero_os = 990400")
        conn.commit()
    _mudar_a_os(990400, 230.0, 10.0)
    r = pagamento_servico.atualizar_valor_em_lote(990400, por="Iago")
    assert r["ok"] is False and "procfy" in r["motivo"]
    assert _artefato(990400)[:2] == (120.0, 10.0)


def test_os_que_ficou_sem_valor_nao_zera_o_artefato():
    pagamento_servico.varrer(horas=None)
    _mudar_a_os(990400, 0.0, 0.0)
    pagamento_servico.varrer(horas=None)
    assert _artefato(990400)[:2] == (120.0, 10.0)


# ------------------------------------------------------------------ a rota
def test_a_rota_recusa_sem_a_chave_e_com_a_chave_errada(cliente):
    # ⚠️ 422 sem o header (é obrigatório do Pydantic), a régua desta ponte.
    r = cliente.post("/api/pagamento/varrer", json={"os_do_pedido": [990200]})
    assert r.status_code == 422, r.text
    r = cliente.post("/api/pagamento/varrer", headers={"X-Ponte-Key": "errada"},
                     json={"os_do_pedido": [990200]})
    assert r.status_code in (401, 403), r.text
    assert _artefato(990200) is None


def test_a_rota_traz_a_os_do_pedido(cliente):
    r = cliente.post("/api/pagamento/varrer", headers=CAB,
                     json={"os_do_pedido": [990200, 123456], "pedido": "pedido #8258",
                           "por": "Iago"})
    assert r.status_code == 200, r.text
    assert r.json()["os"] == {"990200": "no_quadro", "123456": "fora_do_cache"}
    q = cliente.get("/api/pagamento/quadro", headers=CAB).json()
    achados = {a["numero_os"]: a for col in q["colunas"] for card in col["cards"]
               for a in card["artefatos"]}
    assert achados[990200]["antes_do_corte"] is True
    assert achados[990200]["por_pedido"] == "pedido #8258"
    assert 990100 not in achados


def test_a_rota_sem_os_do_pedido_segue_sendo_a_varredura_de_sempre(cliente):
    r = cliente.post("/api/pagamento/varrer", headers=CAB, json={"horas": None})
    assert r.status_code == 200, r.text
    assert r.json()["novos"] == 1 and "vistas" not in r.json()


def test_parametro_torto_da_422(cliente):
    r = cliente.post("/api/pagamento/varrer", headers=CAB, json={"os_do_pedido": "17006"})
    assert r.status_code == 422


def test_a_os_trazida_por_pedido_segue_acompanhada_pela_varredura_normal():
    """📏 Medido em 11/12: a 17006 entrou por pedido com o cache velho e a
    rodada normal a pulava pelo corte -- o valor congelava de novo."""
    pagamento_servico.trazer_do_pedido([990200], pedido="pedido #8258")
    _mudar_a_os(990200, 130.0, 35.3)
    resumo = pagamento_servico.varrer(horas=None)
    assert resumo["valor_atualizado"] == 1
    assert _artefato(990200)[:2] == (130.0, 35.3)
    # a outra anterior ao corte, sem pedido, continua não nascendo
    assert _artefato(990100) is None
