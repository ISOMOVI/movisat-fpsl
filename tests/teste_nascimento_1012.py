# -*- coding: utf-8 -*-
"""O card que nasce na etapa certa — lado do FPSL (10/12, D21 dele).

🔵 *"os cards já nasçam nas etapas devidas e se tiver disparos automáticos,
5 seg depois do card nascer, já dispara também — isso deve ser em código"*.

O que se prende aqui:
  · as DUAS gerações (Operações e Gerar OS) passam pelo mesmo
    `nascimento_movizap`: a OS sai com a etapa do mapa e o MoviZap é avisado;
  · só a operacional que nasceria em 16487 muda; financeira e situação
    escolhida pelo perfil ficam;
  · MoviZap fora do ar NÃO derruba nem segura a geração: nasce em 16487.

🚨 Nenhuma chamada de verdade: o Harmonit e o MoviZap são dublês na borda
(`harmonit_post` e `httpx.AsyncClient`).
"""
import asyncio
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import httpx  # noqa: E402
import pytest  # noqa: E402

from fpsl_weso.painel import movizap_ponte  # noqa: E402
from fpsl_weso.painel import nascimento_movizap as nm  # noqa: E402
from fpsl_weso.painel.operacoes_config import SITUACAO_NOVA_ID  # noqa: E402
from fpsl_weso.painel.routers import operacoes_router as OPS  # noqa: E402
from fpsl_weso.painel.routers import os_router as GER  # noqa: E402

CONTRATO_NOVO = 7457


def _op(**k):
    base = {"cliente_id": 1, "placa": "TST1A23", "tipo_id": 57,
            "problema_id": CONTRATO_NOVO, "situacao_id": SITUACAO_NOVA_ID,
            "produto_servico_id": 1, "prioridade_id": 382, "descricao": "x",
            "materiais": [], "rotulo": "teste"}
    base.update(k)
    return base


@pytest.fixture(autouse=True)
def limpo(monkeypatch):
    nm._limpar_cache()
    monkeypatch.setattr(movizap_ponte, "configurada", lambda: True)
    monkeypatch.setattr(movizap_ponte, "_base", lambda: "http://movizap.teste")
    monkeypatch.setattr(movizap_ponte, "_segredo", lambda: "s")
    yield
    nm._limpar_cache()


class _Cliente:
    """Dublê do `httpx.AsyncClient`: guarda o que foi pedido."""
    pedidos: list = []
    mapa = {str(CONTRATO_NOVO): 251}
    estoura = False

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, headers=None):
        if _Cliente.estoura:
            raise httpx.ConnectError("fora")
        _Cliente.pedidos.append(("GET", url, None))
        return httpx.Response(200, json={"mapa": _Cliente.mapa})

    async def post(self, url, json=None, headers=None):
        if _Cliente.estoura:
            raise httpx.ConnectError("fora")
        _Cliente.pedidos.append(("POST", url, json))
        return httpx.Response(200, json={"registrado": True})


@pytest.fixture
def mz(monkeypatch):
    _Cliente.pedidos = []
    _Cliente.estoura = False
    _Cliente.mapa = {str(CONTRATO_NOVO): 251}
    monkeypatch.setattr(httpx, "AsyncClient", _Cliente)
    return _Cliente


def _harmonit(monkeypatch, modulo):
    salvos = []

    async def post(caminho, corpo):
        salvos.append((caminho, dict(corpo)))
        return {"id": 555, "numeroOrdem": 99911001}
    monkeypatch.setattr(modulo, "harmonit_post", post)
    return salvos


# ── a regra ──────────────────────────────────────────────────────────────────

def test_operacional_padrao_vai_para_a_etapa_do_mapa(mz):
    op = _op()
    asyncio.run(nm.aplicar_etapa_inicial(op))
    assert op["situacao_id"] == 251


def test_tipo_fora_do_mapa_fica_em_16487(mz):
    op = _op(problema_id=7474)
    asyncio.run(nm.aplicar_etapa_inicial(op))
    assert op["situacao_id"] == SITUACAO_NOVA_ID


def test_financeira_e_situacao_escolhida_NAO_mudam(mz):
    fin = _op(eh_financeira=True)
    outra = _op(situacao_id=15746)
    asyncio.run(nm.aplicar_etapa_inicial(fin))
    asyncio.run(nm.aplicar_etapa_inicial(outra))
    assert fin["situacao_id"] == SITUACAO_NOVA_ID and outra["situacao_id"] == 15746


def test_MOVIZAP_FORA_nasce_em_16487_e_nao_levanta(mz):
    mz.estoura = True
    op = _op()
    asyncio.run(nm.aplicar_etapa_inicial(op))
    assert op["situacao_id"] == SITUACAO_NOVA_ID
    assert asyncio.run(nm.avisar_nascimento(op, 1, 99911001)) is False


def test_o_mapa_e_lido_uma_vez_por_lote(mz):
    for _ in range(5):
        asyncio.run(nm.aplicar_etapa_inicial(_op()))
    assert [p[0] for p in mz.pedidos] == ["GET"]


def test_ponte_nao_configurada_nao_chama_nada(mz, monkeypatch):
    monkeypatch.setattr(movizap_ponte, "configurada", lambda: False)
    op = _op()
    asyncio.run(nm.aplicar_etapa_inicial(op))
    assert asyncio.run(nm.avisar_nascimento(op, 1, 99911001)) is False
    assert op["situacao_id"] == SITUACAO_NOVA_ID and mz.pedidos == []


# ── as DUAS gerações ────────────────────────────────────────────────────────

@pytest.mark.parametrize("modulo", [OPS, GER], ids=["operacoes", "gerar_os"])
def test_as_DUAS_geracoes_nascem_na_etapa_e_avisam_o_movizap(mz, monkeypatch, modulo):
    salvos = _harmonit(monkeypatch, modulo)
    resultado, numero = asyncio.run(modulo._criar_uma_os(_op(), "solucao"))
    assert resultado["ok"] and numero == 99911001
    cabecalho = [c for caminho, c in salvos if caminho.endswith("SalvarOrdemServico")][0]
    assert cabecalho["situacaoId"] == 251
    avisos = [p for p in mz.pedidos if p[0] == "POST"]
    assert len(avisos) == 1
    assert avisos[0][1].endswith("/api/ponte-fpsl/nascimento")
    assert avisos[0][2] == {"numero_os": 99911001, "os_id": 555,
                            "situacao_id": 251, "problema_id": CONTRATO_NOVO}


@pytest.mark.parametrize("modulo", [OPS, GER], ids=["operacoes", "gerar_os"])
def test_as_DUAS_geracoes_seguem_com_o_MOVIZAP_FORA(mz, monkeypatch, modulo):
    mz.estoura = True
    salvos = _harmonit(monkeypatch, modulo)
    resultado, numero = asyncio.run(modulo._criar_uma_os(_op(), "solucao"))
    assert resultado["ok"] and numero == 99911001
    cabecalho = [c for caminho, c in salvos if caminho.endswith("SalvarOrdemServico")][0]
    assert cabecalho["situacaoId"] == SITUACAO_NOVA_ID


@pytest.mark.parametrize("modulo", [OPS, GER], ids=["operacoes", "gerar_os"])
def test_OS_que_FALHOU_no_Harmonit_nao_avisa_nascimento(mz, monkeypatch, modulo):
    from fastapi import HTTPException

    async def recusa(caminho, corpo):
        raise HTTPException(502, "Harmonit fora")
    monkeypatch.setattr(modulo, "harmonit_post", recusa)
    resultado, numero = asyncio.run(modulo._criar_uma_os(_op(), "solucao"))
    assert resultado["ok"] is False and numero is None
    assert [p for p in mz.pedidos if p[0] == "POST"] == []
