"""A fiação da Venda no router: código do termo, item único, nome do cliente.

🔵 Decisões dele, 04/12:
  · o produto sai da *"busca pelo código do termo"*, e *"se nao encontrar,
    operador escolhe na tela mas informa ele"*;
  · o número da venda vem *"Do termo, sempre"*.

🚨 TRAVA O QUE FALHA CALADO. Os três defeitos que estas travas impedem não dão
erro nenhum quando acontecem: código comparado como número não casa e o operador
acha que o termo não tinha código; termo com dois itens geraria UMA OS com um
deles escolhido por mim; e nome de cliente vindo da tela poria na OS um nome que
não é o do `cliente_id` gravado.
"""
import asyncio

import pytest
from fastapi import HTTPException

from fpsl_weso.painel.routers import operacoes_router as r


def rodar(coro):
    return asyncio.run(coro)


# ---- o código do termo contra a lista do Harmonit --------------------------

PRODUTOS = [
    {"id": 11, "codigo": "300031", "descricao": "CARTAO RFID"},
    {"id": 12, "codigo": "000450", "descricao": "LEITOR RFID"},
    {"id": 13, "codigo": 7788, "descricao": "CHIP"},
    {"id": 14, "codigo": "AC-10", "descricao": "ACESSORIO"},
]


def test_acha_o_codigo_exato():
    assert r._achar_por_codigo(PRODUTOS, "300031")["id"] == 11


def test_zero_a_esquerda_nao_impede():
    """🚨 O Harmonit já devolveu código como texto com zero à esquerda nesta
    aba. `"000450"` e `"450"` são o MESMO produto, e comparar cru diria que
    não."""
    assert r._achar_por_codigo(PRODUTOS, "450")["id"] == 12
    assert r._achar_por_codigo(PRODUTOS, "000450")["id"] == 12


def test_codigo_NUMERO_no_cadastro_e_TEXTO_no_termo():
    """🚨 ESTE É O VERDE FALSO CLÁSSICO: `"7788" == 7788` é False em Python, e
    ninguém vê erro -- a busca simplesmente não acha."""
    assert r._achar_por_codigo(PRODUTOS, "7788")["id"] == 13


def test_codigo_com_LETRA_nao_estoura():
    """⚠️ `int()` nos dois lados morreria aqui. O termo é documento de fora:
    não se escolhe o formato dele."""
    assert r._achar_por_codigo(PRODUTOS, "ac-10")["id"] == 14


def test_codigo_que_nao_existe_devolve_None_e_nao_o_primeiro():
    assert r._achar_por_codigo(PRODUTOS, "999999") is None


def test_codigo_vazio_nao_casa_com_nada():
    """🚨 Vazio casando com o primeiro da lista poria um produto qualquer na OS
    do cliente."""
    for vazio in ("", "   ", None, "0", "000"):
        assert r._achar_por_codigo(PRODUTOS, vazio) is None, vazio


# ---- a etapa 1 da Venda ----------------------------------------------------

TERMO = {"numero": "439", "data": "02/12/2026",
         "cliente_documento": "07.999.837/0002-16",
         "itens": [{"codigo": "300031", "descricao": "CARTAO RFID",
                    "quantidade": "5,000"}]}


def test_o_termo_vira_a_etapa_1_com_o_produto_que_casou(monkeypatch):
    monkeypatch.setattr(r, "_lista_do_harmonit",
                        lambda path: _corrotina(PRODUTOS))
    saida = rodar(r._extrair_venda(TERMO, []))
    assert saida["termo"] == "439"
    assert saida["produto"]["id"] == 11
    assert saida["produto"]["descricao"] == "CARTAO RFID"
    assert saida["sem_placas"] is True
    assert saida["avisos_extracao"] == []


def test_codigo_que_nao_casa_AVISA_e_nao_para(monkeypatch):
    """🔵 *"se nao encontrar, operador escolhe na tela mas informa ele"*: avisa,
    não recusa. Recusar tiraria do operador a saída que ele pediu."""
    monkeypatch.setattr(r, "_lista_do_harmonit",
                        lambda path: _corrotina([PRODUTOS[1]]))
    saida = rodar(r._extrair_venda(TERMO, []))
    assert saida["produto"] is None
    assert any("300031" in a for a in saida["avisos_extracao"])


def test_lista_que_NAO_RESPONDEU_nao_diz_que_o_codigo_nao_existe(monkeypatch):
    """🚨 `None` É "NÃO SEI", e é a régua desta aba inteira. Dizer "não achei o
    código" quando a rede falhou mandaria o operador mexer num cadastro que
    está certo."""
    monkeypatch.setattr(r, "_lista_do_harmonit", lambda path: _corrotina(None))
    saida = rodar(r._extrair_venda(TERMO, []))
    assert saida["produto"] is None
    assert any("não respondeu" in a for a in saida["avisos_extracao"])
    assert not any("Não achei" in a for a in saida["avisos_extracao"])


def test_termo_SEM_item_para(monkeypatch):
    monkeypatch.setattr(r, "_lista_do_harmonit",
                        lambda path: _corrotina(PRODUTOS))
    with pytest.raises(HTTPException) as e:
        rodar(r._extrair_venda({**TERMO, "itens": []}, []))
    assert e.value.status_code == 422


def test_termo_com_DOIS_itens_para_e_diz_quais(monkeypatch):
    """🚨 ESCOLHER UM SERIA EU DECIDINDO O QUE VAI NA OS DO CLIENTE. Ele ditou
    a descrição com UM produto e uma quantidade."""
    monkeypatch.setattr(r, "_lista_do_harmonit",
                        lambda path: _corrotina(PRODUTOS))
    dois = {**TERMO, "itens": TERMO["itens"] + [
        {"codigo": "000450", "descricao": "LEITOR RFID", "quantidade": "1,000"}]}
    with pytest.raises(HTTPException) as e:
        rodar(r._extrair_venda(dois, []))
    assert e.value.status_code == 400
    assert "2 itens" in e.value.detail
    # ⚠️ Diz QUAIS: "tem 2 itens" sem nomeá-los manda o operador abrir o PDF.
    assert "CARTAO RFID" in e.value.detail
    assert "LEITOR RFID" in e.value.detail


def test_o_aviso_da_extracao_NAO_SE_PERDE(monkeypatch):
    """⚠️ O leitor do termo já devolve avisos próprios. Trocar a lista em vez de
    somar apagaria o que o PDF não deu."""
    monkeypatch.setattr(r, "_lista_do_harmonit",
                        lambda path: _corrotina(PRODUTOS))
    com_aviso = {**TERMO, "avisos_extracao": []}
    saida = rodar(r._extrair_venda(com_aviso, ["aviso que vem de fora"]))
    assert "aviso que vem de fora" in saida["avisos_extracao"]


# ---- o nome do cliente -----------------------------------------------------

def test_sem_cliente_id_devolve_vazio_e_nao_consulta():
    """🚨 Vazio é resposta válida: `montar_venda` só põe o nome na descrição
    quando ele existe. A OS sai sem o nome, não com "None" no meio da frase."""
    assert rodar(r._nome_do_cliente(None)) == ""
    assert rodar(r._nome_do_cliente(0)) == ""
    assert rodar(r._nome_do_cliente("")) == ""


def _corrotina(valor):
    async def _f(*a, **k):
        return valor
    return _f()
