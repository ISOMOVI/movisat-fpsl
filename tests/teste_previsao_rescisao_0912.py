"""P3 (09/12): a OP de RESCISÃO com aviso prévio nasce com a data de previsão.

🔵 Dele, 09/12: previsão = *"data da geração"* + dias concedidos − 1.
📏 `(90) 30 DIAS DE AVISO PREVIO DE CANCELAMENTO`: o modelo traz 90 e a
cláusula concedeu 30 (`docs/fpsl/28_Operacoes.md`, caso 8848) -- os dias
CONCEDIDOS são o ÚLTIMO número da linha.
📏 O Harmonit aceita `dataPrevisaoEntrega` (ISO) na própria `SalvarOrdemServico`
-- a ponte já grava assim (`routers/os_ponte.py`).

Escrito ANTES do código (M17.1). O Harmonit é um duplo na BORDA.
"""
import asyncio
import pathlib
import sys
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fpsl_weso.painel import operacoes_config as cfg  # noqa: E402
from fpsl_weso.painel import operacoes_os as oos  # noqa: E402
from fpsl_weso.painel.routers import operacoes_router as R  # noqa: E402

AVISO_30 = {"descricao": "(90) 30 DIAS DE AVISO PREVIO DE CANCELAMENTO", "valor_unitario": 0}
AVISO_90 = {"descricao": "90 DIAS DE AVISO PREVIO DE CANCELAMENTO", "valor_unitario": 0}
OUTRO = {"descricao": "PLANO PRO", "valor_unitario": 80}
RESCISAO = cfg.PERFIS["rescisao"]["tipo_id"]


def test_dias_concedidos_sao_o_ultimo_numero():
    assert oos.dias_concedidos_do_aviso([OUTRO, AVISO_30]) == 30
    assert oos.dias_concedidos_do_aviso([AVISO_90]) == 90
    assert oos.dias_concedidos_do_aviso([OUTRO]) is None


def test_previsao_e_geracao_mais_dias_menos_um_as_8h():
    assert oos.previsao_da_rescisao(30, date(2026, 12, 9)) == "2027-01-07T08:00:00"
    assert oos.previsao_da_rescisao(1, date(2026, 12, 9)) == "2026-12-09T08:00:00"


def _ops():
    return [
        {"placa": "AAA1A11", "tipo_id": RESCISAO, "descricao": "Retirada"},
        {"placa": "AAA1A11", "tipo_id": RESCISAO, "eh_financeira": True, "descricao": "Fin"},
        {"placa": "BBB2B22", "tipo_id": 999, "descricao": "Outra"},
    ]


def test_so_a_op_de_rescisao_ganha_a_data():
    ops = _ops()
    oos.aplicar_previsao_da_rescisao(ops, [AVISO_30], hoje=date(2026, 12, 9), modo="cumprindo")
    assert ops[0]["data_previsao"] == "2027-01-07T08:00:00"
    assert "data_previsao" not in ops[1], "a financeira não leva previsão"
    assert "data_previsao" not in ops[2], "outro tipo não leva previsão"


def test_sem_aviso_no_termo_nada_muda():
    ops = _ops()
    oos.aplicar_previsao_da_rescisao(ops, [OUTRO], hoje=date(2026, 12, 9))
    assert all("data_previsao" not in o for o in ops)


def _payload_enviado(op, monkeypatch):
    enviados = []

    async def falso(path, payload):
        enviados.append((path, payload))
        return {"id": 1, "numeroOrdem": 99}

    monkeypatch.setattr(R, "harmonit_post", falso)
    asyncio.run(R._criar_uma_os(op, ""))
    return [p for caminho, p in enviados if caminho.endswith("SalvarOrdemServico")][0]


def _op_base(**extra):
    return {"cliente_id": 1, "tipo_id": RESCISAO, "problema_id": 7502, "situacao_id": 16487,
            "produto_servico_id": 7277, "prioridade_id": 382, "descricao": "Retirada",
            "placa": "AAA1A11", "materiais": [], **extra}


def test_a_gravacao_envia_dataPrevisaoEntrega(monkeypatch):
    p = _payload_enviado(_op_base(data_previsao="2027-01-07T08:00:00"), monkeypatch)
    assert p["dataPrevisaoEntrega"] == "2027-01-07T08:00:00"


def test_sem_previsao_o_campo_nao_vai(monkeypatch):
    p = _payload_enviado(_op_base(), monkeypatch)
    assert "dataPrevisaoEntrega" not in p
