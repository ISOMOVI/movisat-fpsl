"""16/12: aviso prévio PAGO (retirada imediata) × CUMPRIDO (retirada depois do prazo).

🔵 Dele, 16/12, sobre o termo 8985 (OS 17241 nasceu para 15/03/2027 num termo de retirada
imediata): *"proponha regra de distinção"* -> *"ajuste então"*.
📏 As frases abaixo são as dos termos reais (8985, 8976, 8965, 8925, 8919, 8942).
Sem rede e sem banco.
"""
import pathlib
import sys
from datetime import date

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fpsl_weso.painel import operacoes_config as cfg  # noqa: E402
from fpsl_weso.painel import operacoes_os as oos  # noqa: E402

RESCISAO = cfg.PERFIS["rescisao"]["tipo_id"]
AVISO_90 = {"descricao": "90 DIAS DE AVISO PRÉVIO DE CANCELAMENTO", "valor_unitario": 74.61}
AVISO_30 = {"descricao": "(90) 30 DIAS DE AVISO PREVIO DE CANCELAMENTO", "valor_unitario": 0}
OUTRO = {"descricao": "TAXA DE RETIRADA", "valor_unitario": 299}

T_8985 = ("Mediante solicitação opto pela opção selecionada abaixo:\nCancelamento e retirada imediata, "
          "realizando pagamento referente a 90 dias de aviso prévio e a taxa de retirada dos\nequipamentos.")
T_8976 = ("opto pela opção selecionada abaixo:\nCUMPRINDO AVISO PREVIO\nCancelamento cumprindo o aviso "
          "prévio de 90 dias a partir da data de assinatura deste documento, realizando os devidos\n"
          "pagamentos da mensalidade e pagamento da taxa de retirada dos equipamentos.")
T_8965 = ("RETIRADA IMEDIATA\nCancelamento e retirada imediata, realizando pagamento referente a 30 dias "
          "de aviso prévio, a multa contratual e a taxa de retirada dos equipamentos.")
T_8925 = ("RETIRADA IMEDIATA\nCancelamento e retirada imediata, realizando pagamento referente a 90 (60) "
          "dias de aviso prévio, e a taxa de retirada dos equipamentos.")
T_8919 = "realizando pagamento referente a 90 dias de aviso prévio e a taxa de retirada dos equipamentos."
T_8942 = "Cancelamento do veiculo abaixo referenciado que passará a fazer parte do contrato nº 8934"


@pytest.mark.parametrize("texto,modo", [
    (T_8985, "imediata"), (T_8965, "imediata"), (T_8925, "imediata"), (T_8919, "imediata"),
    (T_8976, "cumprindo"), (T_8942, None), ("", None), (None, None),
    (T_8985 + "\n" + T_8976, None),          # os dois no mesmo texto: não adivinha
])
def test_a_opcao_do_termo_diz_o_modo(texto, modo):
    assert oos.modo_do_aviso(texto) == modo


def _ops():
    return [{"placa": "GHA0188", "tipo_id": RESCISAO, "descricao": "Retirada"},
            {"placa": "(financeira)", "tipo_id": RESCISAO, "eh_financeira": True}]


def test_AVISO_PAGO_nao_empurra_a_previsao():
    """O caso da 17241: retirada imediata nasce com a data de criação."""
    ops = oos.aplicar_previsao_da_rescisao(_ops(), [AVISO_90], hoje=date(2026, 12, 16), modo="imediata")
    assert all("data_previsao" not in o for o in ops)


def test_AVISO_CUMPRIDO_empurra_geracao_mais_dias_menos_um():
    ops = oos.aplicar_previsao_da_rescisao(_ops(), [AVISO_90], hoje=date(2026, 12, 10), modo="cumprindo")
    assert ops[0]["data_previsao"] == "2027-03-09T08:00:00"      # a 17226, do 8976
    assert "data_previsao" not in ops[1]


def test_SEM_MODO_nao_empurra_e_a_geracao_fica_BLOQUEADA():
    ops = oos.aplicar_previsao_da_rescisao(_ops(), [AVISO_90], hoje=date(2026, 12, 16))
    assert all("data_previsao" not in o for o in ops)
    assert oos.falta_escolher_o_aviso(ops, [AVISO_90], None) is True
    assert oos.falta_escolher_o_aviso(ops, [AVISO_90], "qualquer") is True


def test_nao_falta_escolher_com_modo_sem_aviso_ou_fora_da_rescisao():
    assert oos.falta_escolher_o_aviso(_ops(), [AVISO_90], "imediata") is False
    assert oos.falta_escolher_o_aviso(_ops(), [AVISO_90], "cumprindo") is False
    assert oos.falta_escolher_o_aviso(_ops(), [OUTRO], None) is False
    assert oos.falta_escolher_o_aviso([{"tipo_id": 999}], [AVISO_90], None) is False
    assert oos.falta_escolher_o_aviso([_ops()[1]], [AVISO_90], None) is False   # só financeira


def test_o_modo_so_vale_na_rescisao():
    assert oos.modo_valido("imediata", RESCISAO) == "imediata"
    assert oos.modo_valido("imediata", 999) is None
    assert oos.modo_valido("outro", RESCISAO) is None and oos.modo_valido(None, RESCISAO) is None


def test_o_texto_da_OS_diz_qual_e_o_caso():
    pago = oos.contexto_do_termo([AVISO_90], "imediata")
    assert pago == "Aviso prévio: 90 dias, pago (retirada imediata) — R$ 74,61."
    cumprindo = oos.contexto_do_termo([AVISO_90], "cumprindo", hoje=date(2026, 12, 10))
    assert cumprindo == "Aviso prévio: 90 dias, cumprindo (retirada a partir de 09/03/2027) — R$ 74,61."
    assert oos.contexto_do_termo([AVISO_30], "cumprindo", hoje=date(2026, 12, 9)) == \
        "Aviso prévio: 90/30 dias, cumprindo (retirada a partir de 07/01/2027)."
    # fora da rescisão (sem modo) o texto de sempre não muda
    assert oos.contexto_do_termo([AVISO_90]) == "Aviso prévio: 90 dias conforme termo — R$ 74,61."
    assert oos.contexto_da_os("Obs da tela.", [AVISO_90], "imediata").splitlines() == [
        "Obs da tela.", "Aviso prévio: 90 dias, pago (retirada imediata) — R$ 74,61."]


def test_a_previa_a_geracao_e_a_leitura_usam_a_regra():
    fonte = (pathlib.Path(__file__).resolve().parent.parent / "fpsl_weso" / "painel" / "routers"
             / "operacoes_router.py").read_text(encoding="utf-8")
    assert fonte.count("_modo_do_aviso(body, pre)") >= 5
    assert "raise HTTPException(422, oos.PEDIDO_DO_AVISO)" in fonte
    assert '"aviso_modo": oos.modo_do_aviso(campos.get("texto_bruto"))' in fonte
    tela = (pathlib.Path(__file__).resolve().parent.parent / "frontend" / "operacoes.html").read_text(encoding="utf-8")
    assert "aviso_modo: avisoEscolhido ||" in tela and "blocoDoAviso(d.aviso)" in tela
