"""ENTRAR NA COBRANÇA — as placas ativas sem cobrança (10/12/2026, F12).

🔵 Dele: *"6+187 acho que sim"* (entram na cobrança). A ação é ferramenta: a
competência, o valor e o lote se decidem na tela; nada grava sem o resumo.

🚨 Escrito ANTES do filtro da pré-fatura (M17.1): sem ele, a linha que entra em
2027-01 já seria cobrada em 2026-12. Banco TEMPORÁRIO próprio, nunca o
`data/fpsl.db`.
"""
import pathlib
import sqlite3
import sys
import tempfile
from datetime import date
from urllib.parse import quote

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = tempfile.mkdtemp(prefix="c6_entrar_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import c6_entrar_cobranca_1012 as c6  # noqa: E402
from fpsl_weso.painel import car_prefatura as pf  # noqa: E402
from fpsl_weso.painel import car_tabelas  # noqa: E402
from fpsl_weso.painel import carteira_tabelas as ct  # noqa: E402
from fpsl_weso.painel import contratos_tabelas  # noqa: E402
from fpsl_weso.painel.routers import c6_entrar_cobranca_1012_router as rota  # noqa: E402

HOJE = date(2026, 12, 10)
A = "11111111000111"          # cliente com termo, uma placa já cobrada (100,00)
B = "22222222000122"          # cliente da placa de empréstimo
C = "33333333000133"          # dono anterior (outro cliente)
NUM = "2058"


def conn():
    c = sqlite3.connect(DB)
    contratos_tabelas.criar(c)
    contratos_tabelas.migrar(c)
    ct.criar(c)
    ct.migrar(c)
    car_tabelas.criar(c)
    car_tabelas.migrar(c)
    return c


def _placa(c, cnpj, k, sit="ATIVA", termo=NUM):
    c.execute("INSERT OR REPLACE INTO contrato_placa (cnpj, placa_chave, placa_texto, situacao,"
              " base, termo_vigente, desde, calculado_em) VALUES (?,?,?,?,?,?,?,?)",
              (cnpj, k, k, sit, "teste", termo, "2026-01-01", "x"))
    c.execute("INSERT INTO contrato_evento (termo_id, placa_chave, placa_texto, acao, fonte,"
              " criado_em) VALUES (?,?,?,?,?,?)",
              (1 if cnpj == A else 2, k, k, "ENTRA", "assinado", "x"))


def _cart(c, cnpj, k, valor, situacao="COBRAVEL", item="1", numero=NUM):
    c.execute("INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto, placa_tipo,"
              " item, valor_vigente, situacao, fonte, por, criado_em)"
              " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (cnpj, numero, k, k, "placa_br", item, valor, situacao, "planilha", "t", "x"))


def _cand(**kw):
    base = {"grupo": "187 · sem linha na planilha", "cliente": "CLIENTE A", "cnpj": A,
            "termo": NUM, "termo_id": "1", "tipo_termo": "ADITIVO",
            "ativa_no_contrato_desde": "2026-01-01", "planilha": "—",
            "fonte_do_valor": "valor único das placas do cliente",
            "linha_da_planilha_e_de_outro_cliente": "", "placa_em_2_contratos": ""}
    base.update(kw)
    base.setdefault("chave", base["placa"])
    return base


@pytest.fixture(autouse=True)
def base():
    pathlib.Path(DB).unlink(missing_ok=True)
    with conn() as c:
        for doc, nome in ((A, "CLIENTE A"), (B, "CLIENTE B"), (C, "CLIENTE ANTERIOR")):
            c.execute("INSERT INTO contrato_cliente (cnpj, nome, nome_fonte, atualizado_em)"
                      " VALUES (?,?,'teste','x')", (doc, nome))
        for tid, doc in ((1, A), (2, B)):
            c.execute("INSERT INTO contrato_termo (id, cnpj, numero, empresa, tipo, assinado,"
                      " assinado_em, origem, enviado_em) VALUES (?,?,?,'MOVISAT','CONTRATO',1,"
                      "'2026-01-01','teste','x')", (tid, doc, NUM if doc == A else "77"))
        _placa(c, A, "ABC1D23")
        _cart(c, A, "ABC1D23", "100,00")                 # já cobrada: fica fora da lista
        _placa(c, A, "NOV1A11")                          # sem linha: entra
        _placa(c, A, "PAR1A11")                          # planilha parou (CALADA)
        _cart(c, A, "PAR1A11", "72,2267", situacao="CALADA")
        _placa(c, A, "SEM1A11")                          # sem preço
        _placa(c, A, "VAZ1A11")                          # COBRÁVEL sem valor (termo sem preço)
        _cart(c, A, "VAZ1A11", None, item="")
        _placa(c, A, "SAI1A11", sit="RESCINDIDA")        # saiu do contrato: fica fora
        _placa(c, B, "EMP1A11", termo="77")              # empréstimo/teste: à parte
        _placa(c, B, "TRF1A11", termo="77")              # última linha em outro cliente
        _cart(c, C, "TRF1A11", "50,00", situacao="ENCERRADA", numero="900")
        c6.criar(c)
        c6.carregar_lista(c, [
            _cand(placa="NOV1A11", valor_proposto="89,90"),
            _cand(placa="PAR1A11", grupo="60 · planilha parou", valor_proposto="72,2267",
                  fonte_do_valor="o que a planilha cobrava desta placa (CALADA)",
                  planilha="CALADA 72,2267 (12/12)"),
            _cand(placa="SEM1A11", valor_proposto="",
                  fonte_do_valor="sem preço (cliente sem placa cobrável na planilha)"),
            _cand(placa="VAZ1A11", valor_proposto="89,90"),
            _cand(placa="SAI1A11", valor_proposto="89,90"),
            _cand(placa="ABC1D23", valor_proposto="100,00"),
            _cand(placa="EMP1A11", cnpj=B, cliente="CLIENTE B", tipo_termo="EMPRESTIMO_TESTE",
                  valor_proposto="60,00"),
            _cand(placa="TRF1A11", cnpj=B, cliente="CLIENTE B", valor_proposto="50,00",
                  linha_da_planilha_e_de_outro_cliente="sim"),
        ])
    yield


def _lista():
    with conn() as c:
        return c6.lista(c, HOJE)


def _entrar(itens, resumo=None, hoje=HOJE):
    with conn() as c:
        if resumo is None:
            resumo = c6.conferir(c, itens, hoje)["resumo"]
        return c6.entrar(c, itens, resumo, "Teste Financeiro", hoje)


def _linha(cnpj, k):
    with conn() as c:
        c.row_factory = sqlite3.Row
        r = c.execute("SELECT * FROM carteira_placa WHERE cnpj=? AND placa_chave=? "
                      "AND situacao='COBRAVEL' ORDER BY id DESC LIMIT 1", (cnpj, k)).fetchone()
        return dict(r) if r else None


def _conta():
    with conn() as c:
        return c.execute("SELECT COUNT(*), COUNT(DISTINCT situacao) FROM carteira_placa").fetchone()


# ── a lista ───────────────────────────────────────────────────────────────────
def test_carregar_a_lista_de_novo_nao_duplica():
    with conn() as c:
        n = c6.carregar_lista(c, [_cand(placa="NOV1A11", valor_proposto="89,90")])
    assert n == {"lidas": 1, "novas": 0, "ja_estavam": 1}


def test_lista_separa_e_tira_quem_nao_pode_entrar():
    d = _lista()
    assert d["competencia_padrao"] == "2026-12"
    nas = {p["placa"] for p in d["placas"]}
    assert nas == {"NOV1A11", "PAR1A11", "SEM1A11", "VAZ1A11"}
    apart = {p["placa"]: p["motivo_separada"] for p in d["separadas"]}
    assert set(apart) == {"EMP1A11", "TRF1A11"}
    assert "empréstimo" in apart["EMP1A11"]
    assert "CLIENTE ANTERIOR" in apart["TRF1A11"]
    assert d["fora_da_lista"] == {"fora_do_contrato": 1, "ja_cobrada": 1}
    par = next(p for p in d["placas"] if p["placa"] == "PAR1A11")
    assert par["fonte"] == "da_placa" and par["valor_proposto"] == "72,2267"
    assert next(p for p in d["placas"] if p["placa"] == "SEM1A11")["fonte"] == "sem_preco"


def test_competencia_padrao_pula_a_fechada():
    with conn() as c:
        c.execute("INSERT INTO car_leitura (competencia, gerada_em, por, escopo) "
                  "VALUES ('2026-12','x','t','lote')")
        assert c6.competencia_padrao(c, HOJE) == "2027-01"


# ── conferir e as recusas ─────────────────────────────────────────────────────
def test_conferir_nao_grava_e_soma_em_decimal():
    antes = _conta()
    with conn() as c:
        r = c6.conferir(c, [
            {"cnpj": A, "placa_chave": "NOV1A11", "valor": "77,22", "competencia_inicio": "2026-12"},
            {"cnpj": A, "placa_chave": "PAR1A11", "valor": "72,2267",
             "competencia_inicio": "2026-12"}], HOJE)
    assert r["resumo"] == {"placas": 2, "soma": "149,45", "clientes": 1}
    assert _conta() == antes
    fontes = {p["placa"]: p["fonte_do_valor"] for p in r["placas"]}
    assert fontes["NOV1A11"] == "digitado na tela"
    assert "desta placa" in fontes["PAR1A11"]


@pytest.mark.parametrize("item,frase", [
    ({"placa_chave": "SEM1A11", "valor": ""}, "sem valor"),
    ({"placa_chave": "NOV1A11", "valor": "0"}, "maior que zero"),
    ({"placa_chave": "NOV1A11", "valor": "abc"}, "valor inválido"),
    ({"placa_chave": "NOV1A11", "valor": "89,90", "competencia_inicio": "2026-11"}, "começa em"),
    ({"placa_chave": "NOV1A11", "valor": "89,90", "competencia_inicio": "12/2026"}, "inválida"),
    ({"placa_chave": "ABC1D23", "valor": "89,90"}, "já tem linha cobrável"),
    ({"placa_chave": "SAI1A11", "valor": "89,90"}, "não está mais ativa"),
    ({"placa_chave": "ZZZ9Z99", "valor": "89,90"}, "não está na lista"),
])
def test_recusas(item, frase):
    it = {"cnpj": A, "competencia_inicio": "2026-12", **item}
    with conn() as c, pytest.raises(c6.Recusa, match=frase):
        c6.conferir(c, [it], HOJE)


def test_competencia_fechada_para_o_cliente_e_recusada():
    with conn() as c:
        c.execute("INSERT INTO car_leitura (competencia, cnpj, gerada_em, por, escopo) "
                  "VALUES ('2027-01',?,'x','t','lote')", (A,))
        with pytest.raises(c6.Recusa, match="já foi fechada"):
            c6.conferir(c, [{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90",
                             "competencia_inicio": "2027-01"}], HOJE)


def test_lote_e_tudo_ou_nada():
    antes = _conta()
    with pytest.raises(c6.Recusa):
        _entrar([{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90",
                  "competencia_inicio": "2026-12"},
                 {"cnpj": A, "placa_chave": "SEM1A11", "valor": "",
                  "competencia_inicio": "2026-12"}],
                resumo={"placas": 2, "soma": "89,90"})
    assert _conta() == antes


def test_resumo_que_nao_bate_nao_grava():
    antes = _conta()
    it = [{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90", "competencia_inicio": "2026-12"}]
    with pytest.raises(c6.Recusa, match="não bate"):
        _entrar(it, resumo={"placas": 1, "soma": "88,90"})
    assert _conta() == antes


# ── entrar, a pré-fatura e o desfazer ─────────────────────────────────────────
def test_entrar_grava_linha_ficha_e_registro():
    r = _entrar([{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89.90",
                  "competencia_inicio": "2026-12"}])
    assert r["resumo"]["soma"] == "89,90"
    l = _linha(A, "NOV1A11")
    assert l["valor_vigente"] == "89,90" and l["fonte"] == c6.FONTE
    assert l["por"] == "Teste Financeiro" and l["item"] == "" and l["numero"] == NUM
    with conn() as c:
        assert c.execute("SELECT acao, valor_para, competencia FROM carteira_ficha "
                         "WHERE placa_chave='NOV1A11'").fetchall() == [("ENTRA", "89,90", "2026-12")]
    d = _lista()
    assert "NOV1A11" not in {p["placa"] for p in d["placas"]}
    e = next(x for x in d["entraram"] if x["placa"] == "NOV1A11")
    assert e["por"] == "Teste Financeiro" and e["competencia_inicio"] == "2026-12"


def test_planilha_parou_entra_em_linha_nova_sem_tocar_na_calada():
    _entrar([{"cnpj": A, "placa_chave": "PAR1A11", "valor": "72,2267",
              "competencia_inicio": "2026-12"}])
    with conn() as c:
        linhas = c.execute("SELECT situacao, item, valor_vigente, fonte FROM carteira_placa "
                           "WHERE placa_chave='PAR1A11' ORDER BY id").fetchall()
    assert linhas == [("CALADA", "1", "72,2267", "planilha"),
                      ("COBRAVEL", "", "72,2267", c6.FONTE)]


def _valor_na_prefatura(comp, k):
    with conn() as c:
        p = pf.montar(c, comp, A)
    for cli in p["clientes"]:
        for ct_ in cli["contratos"]:
            for l in ct_["linhas"]:
                if l.get("placa_chave") == k:
                    return l["valor"]
    return "ausente"


def test_aparece_na_prefatura_SO_a_partir_da_competencia_escolhida():
    assert _valor_na_prefatura("2027-01", "NOV1A11") in (None, "ausente")
    _entrar([{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90",
              "competencia_inicio": "2027-01"}])
    assert _valor_na_prefatura("2027-01", "NOV1A11") == "89,90"
    assert _valor_na_prefatura("2026-12", "NOV1A11") in (None, "ausente")
    with conn() as c:
        assert (A, "NOV1A11") in pf.valores_da_carteira(c, "2027-01")
        assert (A, "NOV1A11") not in pf.valores_da_carteira(c, "2026-12")
        assert any(l["placa_chave"] == "NOV1A11" for l in pf.linhas_da_planilha(c, "2027-01")[A])
        assert not any(l["placa_chave"] == "NOV1A11"
                       for l in pf.linhas_da_planilha(c, "2026-12")[A])


def test_cartao_expectativa_respeita_a_competencia_de_inicio():
    """O cartão Expectativa (Resumo do Financeiro) soma o fixo da carteira: a
    placa que entra em 01/2027 não pode estar na Expectativa de 12/2026."""
    from fpsl_weso.painel import receita_leitura as rl
    with conn() as c:
        antes = rl.cartoes(c, hoje=date(2026, 12, 10))["expectativa"]
    _entrar([{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90",
              "competencia_inicio": "2027-01"}])
    with conn() as c:
        dez = rl.cartoes(c, hoje=date(2026, 12, 10))["expectativa"]
        jan = rl.cartoes(c, hoje=date(2027, 1, 10))["expectativa"]
    assert (dez["placas"], dez["fixo"]) == (antes["placas"], antes["fixo"])
    assert jan["placas"] == antes["placas"] + 1
    assert jan["fixo"] != antes["fixo"] and "189,90" in jan["fixo"]


# ── a marcação "cobrar" da F7 (`car_cobrar_flag`) passa a valer ───────────────
def _marcar(cnpj, numero, k, item, a_partir, cobrar=0):
    from fpsl_weso.painel import c1_cliente_1012 as c1
    with conn() as c:
        c1.criar(c)
        c.execute("INSERT INTO car_cobrar_flag (cnpj, numero, placa_chave, item, cobrar, "
                  "a_partir, por, criado_em) VALUES (?,?,?,?,?,?,'t','x')",
                  (cnpj, numero, k, item, cobrar, a_partir))


def _lote(comp):
    import json
    from fpsl_weso.painel import car_lote
    with conn() as c:
        pre = pf.montar(c, comp, A)
    return json.dumps(car_lote.montar(pre, {"por_cliente": {}}), ensure_ascii=False)


def test_cobrar_desligado_tira_da_prefatura_do_lote_e_da_expectativa():
    from fpsl_weso.painel import receita_leitura as rl
    with conn() as c:
        exp_antes = rl.cartoes(c, hoje=date(2027, 1, 10))["expectativa"]
    assert "100,00" in _lote("2027-01")
    _marcar(A, NUM, "ABC1D23", "1", "2027-01")
    assert _valor_na_prefatura("2026-12", "ABC1D23") == "100,00"     # antes da marcação
    assert _valor_na_prefatura("2027-01", "ABC1D23") == "ausente"
    assert "100,00" in _lote("2026-12")
    assert "100,00" not in _lote("2027-01")
    with conn() as c:
        assert (A, "ABC1D23") not in pf.valores_da_carteira(c, "2027-01")
        assert not any(l["placa_chave"] == "ABC1D23"
                       for l in pf.linhas_da_planilha(c, "2027-01").get(A, []))
        dez = rl.cartoes(c, hoje=date(2026, 12, 10))["expectativa"]
        jan = rl.cartoes(c, hoje=date(2027, 1, 10))["expectativa"]
    assert jan["placas"] == exp_antes["placas"] - 1 and jan["fixo"] != exp_antes["fixo"]
    assert dez["placas"] == exp_antes["placas"]


def test_religar_volta_a_cobrar_da_competencia_religada():
    _marcar(A, NUM, "ABC1D23", "1", "2027-01")
    _marcar(A, NUM, "ABC1D23", "1", "2027-03", cobrar=1)
    assert _valor_na_prefatura("2027-02", "ABC1D23") == "ausente"
    assert _valor_na_prefatura("2027-03", "ABC1D23") == "100,00"


def test_placa_so_do_contrato_desligada_sai_da_prefatura():
    _marcar(A, "", "SEM1A11", "", "2027-01")
    assert _valor_na_prefatura("2026-12", "SEM1A11") is None
    assert _valor_na_prefatura("2027-01", "SEM1A11") == "ausente"


def test_sem_a_tabela_da_marcacao_nada_muda():
    with conn() as c:
        assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='car_cobrar_flag'").fetchone()
    assert _valor_na_prefatura("2027-01", "ABC1D23") == "100,00"


def test_desfazer_apaga_a_linha_criada_e_anula_a_ficha():
    r = _entrar([{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90",
                  "competencia_inicio": "2026-12"}])
    rid = r["entraram"][0]["id"]
    with conn() as c:
        c6.desfazer(c, rid, "Teste Financeiro")
        assert c.execute("SELECT COUNT(*) FROM carteira_placa WHERE placa_chave='NOV1A11'"
                         ).fetchone()[0] == 0
        acoes = [a for (a,) in c.execute("SELECT acao FROM carteira_ficha "
                                         "WHERE placa_chave='NOV1A11' ORDER BY id")]
        assert acoes == ["ENTRA", "ANULA"]
        with pytest.raises(c6.Recusa, match="já foi desfeita"):
            c6.desfazer(c, rid, "Teste Financeiro")
    assert "NOV1A11" in {p["placa"] for p in _lista()["placas"]}


def test_reativada_volta_ao_que_era():
    with conn() as c:
        antes = c.execute("SELECT id, situacao, valor_vigente, fonte, por FROM carteira_placa "
                          "WHERE placa_chave='VAZ1A11'").fetchall()
    r = _entrar([{"cnpj": A, "placa_chave": "VAZ1A11", "valor": "89,90",
                  "competencia_inicio": "2026-12"}])
    assert _linha(A, "VAZ1A11")["id"] == antes[0][0]          # reaproveitou, não duplicou
    with conn() as c:
        c6.desfazer(c, r["entraram"][0]["id"], "t")
        depois = c.execute("SELECT id, situacao, valor_vigente, fonte, por FROM carteira_placa "
                           "WHERE placa_chave='VAZ1A11'").fetchall()
    assert depois == antes


def test_desfazer_recusado_depois_de_fechada():
    r = _entrar([{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90",
                  "competencia_inicio": "2026-12"}])
    with conn() as c:
        c.execute("INSERT INTO car_leitura (competencia, gerada_em, por, escopo) "
                  "VALUES ('2026-12','x','t','lote')")
        with pytest.raises(c6.Recusa, match="já foi fechada"):
            c6.desfazer(c, r["entraram"][0]["id"], "t")


def test_a_carga_da_planilha_nao_apaga_linha_da_carteira():
    """📏 A linha que entra sobrevive porque a carga é de UMA passada (D26) e não
    apaga. Se alguém puser DELETE na carga, as entradas somem: este teste avisa."""
    fontes = (RAIZ / "fpsl_weso/painel/carteira_importar.py").read_text(encoding="utf-8") \
        + (RAIZ / "importar_carteira_vps.py").read_text(encoding="utf-8")
    codigo = "\n".join(l for l in fontes.splitlines() if not l.lstrip().startswith(("#", "Desfazer")))
    assert "DELETE FROM carteira_placa" not in codigo


# ── rotas ─────────────────────────────────────────────────────────────────────
CHAVE = "zz-chave-c6"
CAB = {"X-Ponte-Key": CHAVE, "X-Ponte-Usuario": quote("Teste Entrada")}


@pytest.fixture()
def cliente():
    settings.ponte_fpsl_segredo = CHAVE
    app = FastAPI()
    app.include_router(rota.router)
    with TestClient(app) as cl:
        yield cl


def test_rotas_ponta_a_ponta(cliente):
    P = "/painel/api/car/entrar-cobranca-1012"
    r = cliente.get(P + "/lista", headers=CAB)
    assert r.status_code == 200, r.text
    comp = r.json()["competencia_padrao"]
    itens = [{"cnpj": A, "placa_chave": "NOV1A11", "valor": "89,90", "competencia_inicio": comp}]
    r = cliente.post(P + "/conferir", headers=CAB, json={"itens": itens})
    assert r.status_code == 200, r.text
    resumo = r.json()["resumo"]
    r = cliente.post(P + "/entrar", headers=CAB, json={"itens": itens, "resumo": resumo})
    assert r.status_code == 400 and "confirme" in r.text
    r = cliente.post(P + "/entrar", headers=CAB,
                     json={"itens": itens, "resumo": resumo, "confirmado": True})
    assert r.status_code == 200, r.text
    rid = r.json()["entraram"][0]["id"]
    assert "Teste Entrada" in _linha(A, "NOV1A11")["por"]
    r = cliente.post(P + "/entrar", headers=CAB,
                     json={"itens": itens, "resumo": resumo, "confirmado": True})
    assert r.status_code == 400 and "já entrou" in r.text
    r = cliente.post(P + "/desfazer", headers=CAB, json={"id": rid})
    assert r.status_code == 200, r.text
    assert _linha(A, "NOV1A11") is None


def test_sem_chave_da_ponte_nao_entra(cliente):
    r = cliente.get("/painel/api/car/entrar-cobranca-1012/lista")
    assert r.status_code in (401, 403)


def test_sem_as_tabelas_503_com_a_frase(cliente):
    with conn() as c:
        c.execute("DROP TABLE car_entrada_candidata")
    r = cliente.get("/painel/api/car/entrar-cobranca-1012/lista", headers=CAB)
    assert r.status_code == 503 and "ainda não foi carregada" in r.text
