"""Estoque (09/12/2026) no FPSL: espelho do Harmonit, saldo, Compras,
Inventário e Relatórios. As telas moram no MoviZap (`EST_1.1`..`EST_1.5`).

🔵 Decisões dele, 09/12: saldo *"pode nascer zerado"* (as planilhas vêm
depois); Compras *"ambos, mas nasce desligada o do harmonit, mas deixe
pronto"*; correções *"nasce zerado, depois conciliamos"*; "Rotativo" e
"Reutilizáveis" são ESTADOS do aparelho.

🚨 Escrito ANTES do código (M17.1). Banco TEMPORÁRIO, app mínimo, entrando
pela identidade da ponte. O Harmonit é um duplo na BORDA (`estoque.harmonit_*`);
o duplo de escrita ESTOURA se for chamado com o interruptor desligado.
"""
import pathlib
import sys
import tempfile
from urllib.parse import quote

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = tempfile.mkdtemp(prefix="estoque_")
DB = str(pathlib.Path(TMP) / "fpsl_teste.db")

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import estoque  # noqa: E402
from fpsl_weso.painel.routers import estoque_router  # noqa: E402

CHAVE = "zz-chave-estoque"
H = {"X-Ponte-Key": CHAVE, "X-Ponte-Usuario": quote("Iago Teste")}

LOCAIS = [
    {"id": 1068, "descricao": "Novos", "tipo": "Outros", "principal": False, "inativo": 0},
    {"id": 1069, "descricao": "Rotativo", "tipo": "Outros", "principal": False, "inativo": 0},
    {"id": 107, "descricao": "Reutilizaveis", "tipo": "Outros", "principal": False, "inativo": 0},
    {"id": 489, "descricao": "Equipamentos danificados", "tipo": "Outros", "principal": False, "inativo": 0},
    {"id": 72, "descricao": "Estoque sem contabilidade", "tipo": "Outros", "principal": False, "inativo": 0},
]
PRODUTOS = [
    {"id": 1, "codigo": "300039", "descricao": "ADESIVO RFID", "descricaoResumida": "Adesivo RFID",
     "tipoStr": "Revenda", "situacaoStr": "Ativo", "grupo": "ACESSÓRIOS", "grupoN1Id": 10,
     "grupoN2Id": 0, "grupoN3Id": 0, "unidadeMedida": "Unidade", "centro": "Venda de Produtos"},
    {"id": 2, "codigo": "200001", "descricao": "RASTREADOR ST310U", "descricaoResumida": "ST310U",
     "tipoStr": "Revenda", "situacaoStr": "Ativo", "grupo": "ST310U", "grupoN1Id": 20,
     "grupoN2Id": 21, "grupoN3Id": 0, "unidadeMedida": "Unidade", "centro": "Venda de Produtos"},
    {"id": 3, "codigo": "999", "descricao": "SEM GRUPO", "descricaoResumida": "X",
     "tipoStr": "Uso", "situacaoStr": "Ativo", "grupo": None, "grupoN1Id": 0,
     "grupoN2Id": 0, "grupoN3Id": 0, "unidadeMedida": "Unidade", "centro": None},
]
RASTREADORES = [
    {"id": 7, "equipamento": "907011861", "instalado": False, "simCardId": 70, "numeroChip": "8955A",
     "numeroLinha": "551190", "modeloEquipamentoId": 33, "modeloEquipamento": "SUNTECH 8 FIOS",
     "veiculoId": 0, "placa": ""},
    {"id": 8, "equipamento": "907011862", "instalado": True, "simCardId": 71, "numeroChip": "8955B",
     "numeroLinha": "551191", "modeloEquipamentoId": 33, "modeloEquipamento": "SUNTECH 8 FIOS",
     "veiculoId": 5, "placa": "ABC1D23"},
]
CHIPS = [
    {"id": 70, "numeroChip": "8955A", "numeroLinha": "551190", "operadoraId": 0},
    {"id": 71, "numeroChip": "8955B", "numeroLinha": "551191", "operadoraId": 0},
    {"id": 72, "numeroChip": "8955C", "numeroLinha": "551192", "operadoraId": 0},
]


@pytest.fixture(scope="module")
def chamadas():
    return []


@pytest.fixture(scope="module")
def c(chamadas):
    antes = settings.ponte_fpsl_segredo
    settings.ponte_fpsl_segredo = CHAVE

    async def falso_get(path, params=None):
        chamadas.append(("GET", path))
        if path.startswith("/EstoqueLocal"):
            return {"data": LOCAIS}
        if path.startswith("/Produto/ObterProdutos"):
            skip = int((params or {}).get("skip", 0))
            return {"data": {"totalRegistros": len(PRODUTOS), "data": PRODUTOS[skip:skip + 500]}}
        raise AssertionError(f"GET inesperado {path}")

    async def falso_post(path, body):
        chamadas.append(("POST", path))
        if path.startswith("/Rastreador/ObterRastreadores"):
            return {"data": RASTREADORES}
        if path.startswith("/SIMCard/ObterSIMCards"):
            return {"data": CHIPS}
        raise AssertionError(f"ESCRITA no Harmonit: {path}")

    estoque.harmonit_get = falso_get
    estoque.harmonit_post = falso_post
    app = FastAPI()
    app.include_router(estoque_router.router)
    with TestClient(app) as cli:
        yield cli
    settings.ponte_fpsl_segredo = antes


# ── tranca ───────────────────────────────────────────────────────────────────
def test_sem_autenticacao_e_401(c):
    assert c.get("/painel/api/estoque/resumo").status_code == 401


def test_permissao_estoque_nao_e_concedivel_no_fpsl():
    from fpsl_weso.painel import abas
    assert abas.pode_acessar({"owner": False, "abas": ["estoque"]}, "estoque") is False
    assert abas.pode_acessar({"owner": True}, "estoque") is True


# ── nasce zerado e desligado ─────────────────────────────────────────────────
def test_interruptores_nascem_desligados(c):
    r = c.get("/painel/api/estoque/interruptores", headers=H)
    assert r.status_code == 200, r.text
    assert r.json() == {"espelho_ativo": False, "harmonit_compras_ativo": False}


def test_resumo_nasce_zerado_antes_do_espelho(c):
    r = c.get("/painel/api/estoque/resumo", headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["saldo_total"] == 0
    assert d["espelho"]["lido_em"] is None


# ── espelho (leitura) ────────────────────────────────────────────────────────
def test_atualizar_agora_le_o_harmonit_com_poucas_chamadas(c, chamadas):
    antes = len(chamadas)
    r = c.post("/painel/api/estoque/espelho/rodar", headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["locais"] == 5 and d["produtos"] == 3 and d["rastreadores"] == 2 and d["chips"] == 3
    feitas = chamadas[antes:]
    assert len(feitas) <= 6, feitas
    assert all(m == "GET" or "Obter" in p for m, p in feitas), "espelho só lê"


def test_resumo_depois_do_espelho(c):
    d = c.get("/painel/api/estoque/resumo", headers=H).json()
    assert d["rastreadores"] == {"total": 2, "instalados": 1, "fora_de_veiculo": 1}
    assert d["chips"] == {"total": 3, "em_rastreador": 2, "soltos": 1}
    assert d["produtos"]["total"] == 3 and d["produtos"]["sem_grupo"] == 1
    assert d["saldo_total"] == 0, "saldo nasce zerado mesmo com espelho"
    estados = {l["harmonit_id"]: l["estado"] for l in d["locais"]}
    assert estados[1069] == "rotativo" and estados[107] == "reutilizavel"
    assert estados[489] == "danificado" and estados[1068] == "novo"


def test_arvore_de_grupos(c):
    d = c.get("/painel/api/estoque/arvore", headers=H).json()
    nomes = {n["nome"] for n in d["grupos"]}
    assert "ACESSÓRIOS" in nomes
    assert d["sem_grupo"] == 1


def test_base_tecnologica_busca_por_serie_e_chip(c):
    d = c.get("/painel/api/estoque/base?tipo=rastreador&busca=907011861", headers=H).json()
    assert [x["equipamento"] for x in d["itens"]] == ["907011861"]
    d = c.get("/painel/api/estoque/base?tipo=chip&situacao=solto", headers=H).json()
    assert [x["numero_chip"] for x in d["itens"]] == ["8955C"]


# ── compras ──────────────────────────────────────────────────────────────────
def test_compra_em_centavos_e_recebida_entra_no_saldo_sem_chamar_o_harmonit(c, chamadas):
    r = c.post("/painel/api/estoque/compras", headers=H, json={
        "data": "2026-12-09", "fornecedor": "Fornecedor Teste", "item_tipo": "modelo",
        "item_ref": "33", "descricao": "SUNTECH 8 FIOS", "quantidade": 10,
        "valor_unitario": "123,45", "estado": "novo", "local_id": 1068})
    assert r.status_code == 200, r.text
    compra = r.json()
    assert compra["valor_unitario_centavos"] == 12345 and compra["valor_total_centavos"] == 123450
    antes = len(chamadas)
    r = c.post(f"/painel/api/estoque/compras/{compra['id']}/receber", headers=H,
               json={"series": [{"equipamento": "X1", "modelo_id": 33}]})
    assert r.status_code == 200, r.text
    assert r.json()["harmonit"]["enviado"] is False
    assert chamadas[antes:] == [], "interruptor desligado: nada vai ao Harmonit"
    s = c.get("/painel/api/estoque/saldos?estado=novo", headers=H).json()
    linha = [x for x in s["saldos"] if x["item_ref"] == "33"][0]
    assert linha["quantidade"] == 10


def test_compra_recebida_nao_recebe_duas_vezes(c):
    compra = c.get("/painel/api/estoque/compras", headers=H).json()["compras"][0]
    assert c.post(f"/painel/api/estoque/compras/{compra['id']}/receber", headers=H, json={}).status_code == 409


def test_valor_e_quantidade_invalidos_sao_422(c):
    base = {"data": "2026-12-09", "fornecedor": "F", "item_tipo": "produto", "item_ref": "1",
            "descricao": "x", "quantidade": 0, "valor_unitario": "1,00", "estado": "novo"}
    assert c.post("/painel/api/estoque/compras", headers=H, json=base).status_code == 422
    base.update(quantidade=1, valor_unitario="abc")
    assert c.post("/painel/api/estoque/compras", headers=H, json=base).status_code == 422
    base.update(valor_unitario="1,00", estado="perdido")
    assert c.post("/painel/api/estoque/compras", headers=H, json=base).status_code == 422


def test_com_o_interruptor_ligado_a_compra_vai_ao_harmonit(c, chamadas):
    assert c.put("/painel/api/estoque/interruptores", headers=H,
                 json={"harmonit_compras_ativo": True}).json()["harmonit_compras_ativo"] is True
    enviados = []

    async def post_ok(path, body):
        enviados.append((path, body))
        return {"data": {"id": 999}}

    antigo = estoque.harmonit_post
    estoque.harmonit_post = post_ok
    try:
        compra = c.post("/painel/api/estoque/compras", headers=H, json={
            "data": "2026-12-09", "fornecedor": "F", "item_tipo": "modelo", "item_ref": "33",
            "descricao": "SUNTECH 8 FIOS", "quantidade": 1, "valor_unitario": "10,00",
            "estado": "novo", "local_id": 1068}).json()
        r = c.post(f"/painel/api/estoque/compras/{compra['id']}/receber", headers=H, json={
            "series": [{"equipamento": "SN-1", "modelo_id": 33},
                       {"numero_chip": "8955Z", "numero_linha": "5511999", "operadora_id": 1}]})
        assert r.status_code == 200, r.text
        assert r.json()["harmonit"]["enviado"] is True
        assert [p for p, _ in enviados] == ["/Rastreador/Incluir", "/SIMCard/CadastrarOuAtualizar"]
    finally:
        estoque.harmonit_post = antigo
        c.put("/painel/api/estoque/interruptores", headers=H, json={"harmonit_compras_ativo": False})


def test_anular_compra_pede_motivo_e_recebida_nao_anula(c):
    compra = c.post("/painel/api/estoque/compras", headers=H, json={
        "data": "2026-12-09", "fornecedor": "F", "item_tipo": "produto", "item_ref": "1",
        "descricao": "ADESIVO", "quantidade": 2, "valor_unitario": "1,00", "estado": "novo"}).json()
    assert c.post(f"/painel/api/estoque/compras/{compra['id']}/anular", headers=H,
                  json={"motivo": ""}).status_code == 422
    assert c.post(f"/painel/api/estoque/compras/{compra['id']}/anular", headers=H,
                  json={"motivo": "pedido errado"}).status_code == 200
    recebida = [x for x in c.get("/painel/api/estoque/compras", headers=H).json()["compras"]
                if x["recebida_em"]][0]
    assert c.post(f"/painel/api/estoque/compras/{recebida['id']}/anular", headers=H,
                  json={"motivo": "x"}).status_code == 409


# ── inventário ───────────────────────────────────────────────────────────────
def test_inventario_grava_o_saldo_contado_e_o_historico(c):
    r = c.post("/painel/api/estoque/inventarios", headers=H, json={
        "estado": "novo", "local_id": 1068, "motivo": "contagem de dezembro",
        "itens": [{"item_tipo": "modelo", "item_ref": "33", "contado": 7},
                  {"item_tipo": "produto", "item_ref": "1", "contado": 50}]})
    assert r.status_code == 200, r.text
    s = {x["item_ref"]: x["quantidade"] for x in
         c.get("/painel/api/estoque/saldos?estado=novo", headers=H).json()["saldos"]}
    assert s["33"] == 7 and s["1"] == 50
    h = c.get("/painel/api/estoque/inventarios", headers=H).json()["inventarios"]
    assert h[0]["motivo"] == "contagem de dezembro" and h[0]["itens"] == 2
    mov = c.get("/painel/api/estoque/movimentos?item_ref=33", headers=H).json()["movimentos"]
    assert [m["origem"] for m in mov][:2] == ["inventario", "compra"]
    assert mov[0]["delta"] == 7 - 11


def test_inventario_sem_motivo_e_422(c):
    assert c.post("/painel/api/estoque/inventarios", headers=H, json={
        "estado": "novo", "motivo": "", "itens": [{"item_tipo": "produto", "item_ref": "1",
                                                    "contado": 1}]}).status_code == 422


# ── relatórios ───────────────────────────────────────────────────────────────
def test_relatorios(c):
    d = c.get("/painel/api/estoque/relatorios", headers=H).json()
    assert d["fora_de_veiculo_por_modelo"] == [{"modelo": "SUNTECH 8 FIOS", "quantidade": 1}]
    assert d["chips_soltos"] == 1
    assert {x["estado"]: x["quantidade"] for x in d["saldo_por_estado"]}["novo"] == 57
