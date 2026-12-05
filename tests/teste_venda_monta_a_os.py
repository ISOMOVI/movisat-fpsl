"""A OS da Venda, montada SEM rede e SEM banco. 2026-12-04.

🚨 O QUE ESTA TRAVA PRENDE, e é a frase dele: *"a descrição interna deverá
ficar como: 'ENTREGA MATERIAL: 05 CARTÕES RFID | VENDA 349 | MAGARIO
DISTRIBUIDORA DE FRUTAS LTDA | O.S: 17197'"*.

⚠️ DUAS DIFERENÇAS CONSCIENTES contra a frase dele, as duas decididas por ele
em 04/12 depois de eu medir:

  1. **439, não 349.** O documento diz `Venda 439`; a OS 17197, feita à mão,
     escreveu 349. 🔵 *"Do termo, sempre"*.
  2. **"CARTAO RFID", não "CARTÕES RFID".** O termo escreve no singular e sem
     acento. Pluralizar seria inventar dado; o que se formata é só o `05`.

🚨 O `| O.S: nnnnn` NÃO ESTÁ AQUI de propósito: ele é anexado pelo
`numero_na_descricao` depois que o Harmonit devolve o número.
"""
import pytest
from fastapi import HTTPException

from fpsl_weso.painel import operacoes_config as cfg
from fpsl_weso.painel import operacoes_os as oos

CLIENTE = "MAGARIO DISTRIBUIDORA DE FRUTAS LTDA"
# 📏 O item como o leitor do termo real o devolve (`ler_termo_venda`, medido no
# "venda 349.pdf"): quantidade "5,000", descrição "CARTAO RFID".
ITEM = {"descricao": "CARTAO RFID", "quantidade": "5,000",
        "valor_unitario": "30,00"}


def _corpo(**extra):
    base = dict(perfil="venda", cliente_id=31568, termo="439",
                produto_servico_id=606999, placas=[], itens=[ITEM])
    base.update(extra)
    return oos.MontarInput(**base)


def test_a_descricao_e_a_que_ele_dictou():
    ops = oos.montar_venda(_corpo(), cfg.PERFIS["venda"], CLIENTE)
    assert len(ops) == 1
    assert ops[0]["descricao"] == (
        "ENTREGA MATERIAL: 05 CARTAO RFID | VENDA 439 | "
        "MAGARIO DISTRIBUIDORA DE FRUTAS LTDA")


def test_o_cabecalho_e_o_da_os_real():
    ops = oos.montar_venda(_corpo(), cfg.PERFIS["venda"], CLIENTE)
    op = ops[0]
    assert op["tipo_id"] == 1784          # "Ordem de Serviço", como a 17197
    assert op["problema_id"] == 7549      # ENTREGA MATERIAL
    assert op["situacao_id"] == cfg.SITUACAO_NOVA_ID
    assert op["produto_servico_id"] == 606999   # o que veio do termo
    assert op["cliente_id"] == 31568


def test_dois_materiais_como_na_os_real():
    """📏 A 17197 tem n_materiais = 2: o serviço do cabeçalho e o ENTREGA OS."""
    mats = oos.montar_venda(_corpo(), cfg.PERFIS["venda"], CLIENTE)[0]["materiais"]
    assert len(mats) == 2
    assert mats[0]["harmonit_id"] == 606999
    assert mats[-1]["harmonit_id"] == cfg.ENTREGA_OS_ID
    # 🚨 Nada a cobrar: a venda já é cobrada no sistema de vendas.
    assert not any(m.get("cobrar") for m in mats)


def test_quantidade_do_termo_nao_vira_zero():
    """🚨 `parse_qtd("5,000")` devolve ZERO sem estourar, e a OS sairia
    "00 CARTAO RFID" sem erro nenhum. Por isso o montador usa `parse_valor`."""
    assert oos.parse_qtd("5,000") == 0          # a armadilha, documentada
    assert int(oos.parse_valor("5,000")) == 5   # o caminho usado
    ops = oos.montar_venda(_corpo(), cfg.PERFIS["venda"], CLIENTE)
    assert "05 CARTAO RFID" in ops[0]["descricao"]


def test_mais_de_um_item_recusa():
    """🔵 *"Mais de 1 item no termo -> para e avisa"*."""
    with pytest.raises(HTTPException) as e:
        oos.montar_venda(_corpo(itens=[ITEM, ITEM]), cfg.PERFIS["venda"], CLIENTE)
    assert e.value.status_code == 400
    assert "UM item" in e.value.detail


def test_sem_item_recusa():
    with pytest.raises(HTTPException) as e:
        oos.montar_venda(_corpo(itens=[]), cfg.PERFIS["venda"], CLIENTE)
    assert e.value.status_code == 400


def test_sem_numero_da_venda_recusa():
    with pytest.raises(HTTPException) as e:
        oos.montar_venda(_corpo(termo=""), cfg.PERFIS["venda"], CLIENTE)
    assert e.value.status_code == 400


def test_sem_nome_de_cliente_a_descricao_encurta():
    """⚠️ Nem "None", nem separador vazio."""
    d = oos.montar_venda(_corpo(), cfg.PERFIS["venda"], "")[0]["descricao"]
    assert d == "ENTREGA MATERIAL: 05 CARTAO RFID | VENDA 439"


def test_o_despacho_do_montar_leva_para_a_venda():
    """O `montar` genérico não pode cair no laço por placa com a Venda."""
    ops = oos.montar(_corpo(), cfg.PERFIS["venda"], [], [], [],
                     cliente_nome=CLIENTE)
    assert len(ops) == 1
    assert ops[0]["rotulo"] == "Venda (entrega de material)"
