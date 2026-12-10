"""Operações, 09/12/2026 (Bloco 5 do plano): nenhuma FIN nasce sem a OP.

🔵 O que ele decidiu em 09/12:
  · o serviço do cabeçalho é AMARRADO por perfil -- *"nenhuma é criada de
    qualquer jeito"*;
  · toda OP gerada pelo FPSL (termo e Venda) nasce em 16487 "Pendente de ação
    da Movisat";
  · o novo titular nasce com o checklist em branco;
  · P4: a Solução Técnica sem os passos do checklist;
  · P6: descrição de veículo acima de 50 não vai à WESO.

🚨 O defeito real (termo 8973, 08/12): serviço 0 → o Harmonit recusou a OP e a
FINANCEIRA nasceu sozinha. Escrito ANTES do conserto (M17.1).

🚨 BANCO TEMPORÁRIO e nenhuma chamada ao Harmonit ou à WESO: as funções que
escreveriam viram dublês que ACUSAM se forem chamadas.
"""
import asyncio
import pathlib
import sys
import tempfile

RAIZ = pathlib.Path("/home/claude/fpsl_weso")
sys.path.insert(0, str(RAIZ))

import pytest                                                      # noqa: E402
from fastapi import HTTPException                                  # noqa: E402

from fpsl_weso import storage                                      # noqa: E402

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
storage.DB_PATH = pathlib.Path(_tmp.name)

from fpsl_weso.painel import operacoes_config as cfg               # noqa: E402
from fpsl_weso.painel import operacoes_os as oos                   # noqa: E402
from fpsl_weso.painel import templates_config as tcfg              # noqa: E402
from fpsl_weso.painel.routers import operacoes_router as R         # noqa: E402


# ── 16487 e o checklist ──────────────────────────────────────────────────────

def test_toda_op_nasce_em_16487_nas_duas_geracoes():
    assert cfg.SITUACAO_NOVA_ID == 16487
    assert tcfg.SITUACAO_NOVA_ID == 16487, "a segunda geração (os_router) ficou em outra"


def test_a_venda_tambem_nasce_em_16487():
    assert cfg.PERFIS["venda"]["situacao_id"] == 16487


def test_novo_titular_nasce_com_checklist_em_branco():
    assert cfg.PERFIS["transferencia_novo_titular"]["checklist"] == ""


# ── o serviço amarrado ───────────────────────────────────────────────────────

@pytest.mark.parametrize("perfil,sid,passa", [
    ("transferencia_novo_titular", 0, False),       # o 8973
    ("transferencia_novo_titular", None, False),
    ("transferencia_novo_titular", 13645, True),
    ("transferencia_novo_titular", 6966, False),    # serviço de outro perfil
    ("contrato_novo", 141363, True),
    ("rescisao", 6968, True),
    ("substituicao", 6967, True),                   # mantido por ele em 09/12
    ("substituicao", 54845, False),
    ("ressarcimento_com_termo", 48028, True),
    ("venda", 606999, True),                        # vem do termo: só "nunca 0"
    ("venda", 0, False),
])
def test_recusa_de_servico(perfil, sid, passa):
    assert (cfg.recusa_de_servico(perfil, sid) is None) is passa


def test_todo_perfil_ativo_ou_tem_lista_ou_e_escolha_livre_declarada():
    livres = {"venda", "manutencao_upgrade"}
    for nome in cfg.ativos():
        assert nome in cfg.SERVICOS_DO_PERFIL or nome in livres, nome


def test_a_tela_recebe_a_lista_com_o_padrao_primeiro():
    r = asyncio.run(R.listar_perfis())
    por = {p["id"]: p for p in r["perfis"]}
    assert [s["id"] for s in por["transferencia_novo_titular"]["servicos"]] == [13645]
    assert por["rescisao"]["servicos"][0]["id"] == 7277
    assert por["venda"]["servicos"] == []


def test_gerar_com_servico_zero_nao_cria_NENHUMA_os(monkeypatch):
    escritas = []

    async def preparar(body):
        return {"pendentes": [], "perfil": cfg.PERFIS[body.perfil]}

    async def gravar(*a, **k):
        escritas.append("gravar")
        return {}

    async def criar(*a, **k):
        escritas.append("criar")
        return {}, None

    monkeypatch.setattr(R, "_preparar", preparar)
    monkeypatch.setattr(R, "_gravar_as_os", gravar)
    monkeypatch.setattr(R, "_criar_uma_os", criar)
    body = oos.MontarInput(perfil="transferencia_novo_titular", cliente_id=1,
                           produto_servico_id=0, placas=[], confirmar=True)
    with pytest.raises(HTTPException) as e:
        asyncio.run(R.gerar_os(body))
    assert e.value.status_code == 422
    assert escritas == [], "a geração escreveu antes de recusar"


# ── P4 e P6 ──────────────────────────────────────────────────────────────────

def test_p4_a_solucao_tecnica_nao_leva_os_passos_do_checklist():
    src = (RAIZ / "fpsl_weso/painel/routers/operacoes_router.py").read_text(encoding="utf-8")
    assert 'op.get("checklist"' not in src
    assert 'pre["perfil"].get("checklist"' not in src


def test_p6_descricao_acima_de_50_nao_chama_a_weso(monkeypatch):
    chamou = []

    async def ler_lote(lote):
        return {"perfil": "aditivo", "documento": "1"}

    async def marcar(*a, **k):
        chamou.append("marcar_etapa")

    monkeypatch.setattr(R.reg, "ler_lote", ler_lote)
    monkeypatch.setattr(R.reg, "marcar_etapa", marcar)
    body = R.PlacaInput(lote="L", placa="ABC1D23", descricao="X" * 51)
    with pytest.raises(HTTPException) as e:
        asyncio.run(R.criar_uma_placa(body))
    assert e.value.status_code == 422
    assert chamou == [], "passou do limite e seguiu para gravar"


# ── o retroativo: "gerar só as operacionais" (09/12) ─────────────────────────

def _gerar_com(monkeypatch, dup, **kw):
    criadas = []

    async def preparar(body):
        return {"pendentes": [], "perfil": cfg.PERFIS[body.perfil], "resolvidos": [],
                "ctx": {"falhas": []}, "avisos": []}

    async def ja_gerado(body, perfil):
        return dup

    async def criar(op, solucao, numero_na_descricao=False):
        criadas.append(op.get("rotulo"))
        return {"ok": True, "rotulo": op.get("rotulo"), "placa": op.get("placa")}, 1

    async def nada(*a, **k):
        return []

    monkeypatch.setattr(R, "_preparar", preparar)
    monkeypatch.setattr(R, "_ja_gerado", ja_gerado)
    monkeypatch.setattr(R, "_criar_uma_os", criar)
    monkeypatch.setattr(R, "_montar_tudo", lambda body, pre: [
        {"rotulo": "OP", "placa": "ABC1D23"},
        {"rotulo": "FIN", "placa": "(financeira)", "eh_financeira": True}])
    monkeypatch.setattr(R, "_gravar_pendencias", nada)
    monkeypatch.setattr(R, "_corrigir_tipos_veiculo", nada)
    body = oos.MontarInput(perfil="transferencia_novo_titular", cliente_id=1,
                           produto_servico_id=13645, placas=[], confirmar=True, **kw)
    return criadas, body


def test_so_operacionais_em_termo_NOVO_e_recusado(monkeypatch):
    criadas, body = _gerar_com(monkeypatch, None, so_operacionais=True)
    with pytest.raises(HTTPException) as e:
        asyncio.run(R.gerar_os(body))
    assert e.value.status_code == 422
    assert criadas == []


def test_so_operacionais_no_termo_ja_gerado_nao_cria_a_FIN(monkeypatch):
    dup = {"trava": True, "termo": "8973", "existentes": [{"numero": 17215, "os_id": 957001}]}
    criadas, body = _gerar_com(monkeypatch, dup, so_operacionais=True, confirmar_duplicado=True)
    asyncio.run(R.gerar_os(body))
    assert criadas == ["OP"], criadas
