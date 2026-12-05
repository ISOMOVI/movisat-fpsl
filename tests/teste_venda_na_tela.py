# -*- coding: utf-8 -*-
"""A Venda DESENHADA na tela, com o script da página rodando.

🔵 Dele, 04/12: *"será enviado o termo da venda"* · *"busca pelo código do
termo"* · *"se nao encontrar, operador escolhe na tela mas informa ele"*.

🚨 O DEFEITO QUE ISTO IMPEDE: a Venda cair no resumo de veículos. O
`desenharLeitura` conta `r.veiculos`, e termo de venda não tem veículo nenhum --
a tela diria *"0 veículo(s)"* e calaria o produto, a quantidade e qual produto
do Harmonit casou com o código do termo. O operador geraria a OS às cegas.

🚨 E É `node`, NÃO LEITURA DE FONTE. Um `let` repetido já matou a `CTR_1.1`
inteira com a página em 200 e a suíte verde: HTML só prova se o `<script>` roda.
"""
import json
import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def tela():
    s = subprocess.run(
        ["node", str(RAIZ / "tests" / "exercitar_venda_na_tela.js"),
         str(RAIZ / "frontend" / "operacoes.html")],
        capture_output=True, text=True, timeout=180,
        env={**os.environ})
    assert s.returncode == 0, s.stderr[-800:]
    d = json.loads(s.stdout or "{}")
    assert not d.get("erros"), d["erros"]
    return d


class TestOProdutoQueCASOU:
    def test_o_resumo_diz_venda_quantidade_e_produto(self, tela):
        """⚠️ O número sai do TERMO, não do nome do arquivo: no exemplo dele o
        arquivo se chama "venda 349" e o documento diz 439."""
        r = tela["achou"]["resumo"]
        assert "venda <strong>439</strong>" in r
        assert "<strong>5</strong> CARTAO RFID" in r
        assert "07.999.837/0002-16" in r

    def test_mostra_O_CODIGO_do_termo_ao_lado_do_produto(self, tela):
        """🔵 *"busca pelo código do termo"* -- e o de-para é por CÓDIGO.
        🚨 Mostrar só o nome faria o operador acreditar no de-para sem poder
        conferi-lo: o código é o que liga o papel ao cadastro."""
        c = tela["achou"]["caixa"]
        assert "Produto do cabeçalho" in c
        assert "300031" in c
        assert "8821" in c

    def test_nao_e_caixa_de_erro_quando_casou(self, tela):
        assert "msg-erro" not in tela["achou"]["caixa"]


class TestOProdutoQueNAO_casou:
    def test_PARA_e_diz_o_codigo_que_nao_casou(self, tela):
        """🔵 *"se nao encontrar, operador escolhe na tela mas informa ele"*.
        🚨 Caixa vazia é indistinguível de "não fui ver"."""
        c = tela["nao_achou"]["caixa"]
        assert "msg-erro" in c
        assert "Não casei o produto do termo" in c
        assert "999999" in c
        assert "ITEM QUE NAO EXISTE" in c

    def test_e_diz_ONDE_escolher(self, tela):
        """⚠️ "não achei" sem dizer onde resolver deixa o operador parado. O
        campo existe: *Produto/Serviço do cabeçalho*, na etapa seguinte."""
        assert "Produto/Serviço do cabeçalho" in tela["nao_achou"]["caixa"]

    def test_o_resumo_continua_dizendo_o_que_o_termo_traz(self, tela):
        """🚨 Não casar o produto não apaga o resto do documento: a quantidade e
        a descrição do termo seguem na tela, que é com o que o operador escolhe
        o produto certo."""
        r = tela["nao_achou"]["resumo"]
        assert "venda <strong>440</strong>" in r
        assert "<strong>2</strong> ITEM QUE NAO EXISTE" in r


class TestOsOutrosPerfisNaoMudaram:
    def test_perfil_de_veiculo_segue_contando_veiculo(self, tela):
        """🚨 A TRAVA DO DESVIO. O caminho da Venda é um `if` no topo do
        `desenharLeitura`; se ele pegasse largo, os treze perfis de veículo
        perderiam o resumo deles -- e isso passaria calado, porque a contagem
        some em vez de dar erro."""
        r = tela["outro_perfil"]
        assert "<strong>3</strong> veículo(s)" in r
        assert "venda" not in r
