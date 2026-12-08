"""A releitura das OS abertas e a varredura enxuta -- 08/12/2026.

🔵 Pedido dele, 08/12: o painel da Operação ficava desalinhado da situação da
OS no Harmonit (*"erro e desalinhamento com situação de OS"*), e a troca da
varredura vale *"se houver ganho e evitar consumo"*.

📏 O que motivou, medido em 08/12: a varredura de 5 min só acha OS NOVAS e o
resync relê situação/termo a cada 12 h -- a situação mudada direto no
Harmonit levava até 12 h para o painel. E metade das ~4.500 chamadas diárias ao
Harmonit eram a varredura perguntando por 10 OS à frente que não existem (os
buracos de numeração, em 755 OS, foram todos de 1 número).

🚨 Banco TEMPORÁRIO, como o resto da suíte do FPSL, e o Harmonit é dublê:
nada aqui lê ou escreve produção.
"""
import pathlib
import sys
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso import storage  # noqa: E402

# 🚨 A CONVENÇÃO DO `conftest.py` É O MÓDULO DECLARAR `DB`. Sem ela, o fixture
# autouse `_banco_do_modulo` reaponta `storage.DB_PATH` para a PRODUÇÃO antes de
# cada teste -- e foi o que aconteceu na 1ª versão deste arquivo (08/12): ele
# atribuía só `storage.DB_PATH`, e as OS falsas 90001-90005 foram gravadas no
# `os_historico` real (apagadas no mesmo minuto, conferidas por os_id e cliente).
DB = pathlib.Path(tempfile.mkdtemp(prefix="reler_abertas_")) / "fpsl.db"
storage.DB_PATH = DB
storage.init_db()

from fpsl_weso import rotinas  # noqa: E402
from fpsl_weso.painel.routers import os_scan_router as scan  # noqa: E402

BRT = timezone(timedelta(hours=-3))


def _previsao(dias_atras: int) -> str:
    return (datetime.now(BRT) - timedelta(days=dias_atras)).strftime("%d/%m/%Y 10:00:00")


async def _semear(numero, situacao, status_str, dias_atras, excluida=False):
    # 🚨 A GUARDA QUE TERIA PARADO O ESTRAGO DE 08/12: nunca semear fora do
    # banco temporário deste módulo.
    assert storage.DB_PATH == DB, f"recusado: o banco é {storage.DB_PATH}"
    await storage.salvar_os_historico(
        numero_os=numero, tipo=1, problema=1, produto_id=1, cliente_id=1,
        data_previsao=_previsao(dias_atras), oficinas=[], status=2,
        status_str=status_str, materiais=[], situacao_id=situacao, os_id=numero * 10,
        tecnicos=[], prioridade=None, termo=None)
    if excluida:
        await storage.marcar_os_excluida(numero)


def test_varredura_pergunta_so_3_a_frente():
    # 📏 Os buracos medidos foram todos de 1 número; 3 sobra folga.
    assert scan.LIMITE_BURACOS == 3


@pytest.mark.parametrize("quando, esperado", [
    (datetime(2026, 12, 8, 9, 0, tzinfo=BRT), True),     # segunda 09:00
    (datetime(2026, 12, 8, 7, 59, tzinfo=BRT), False),   # antes das 8
    (datetime(2026, 12, 8, 18, 0, tzinfo=BRT), False),   # 18:00 já é fora
    (datetime(2026, 12, 12, 10, 0, tzinfo=BRT), True),   # sábado
    (datetime(2026, 12, 13, 10, 0, tzinfo=BRT), False),  # domingo
    (datetime(2026, 12, 8, 13, 0, tzinfo=timezone.utc), True),  # 10:00 BRT
])
def test_horario_de_trabalho(quando, esperado):
    assert scan.em_horario(quando) is esperado


def test_o_laco_e_vigiado():
    # 🚨 O que não está em `LACOS` não é vigiado pelo `rotinas_mudas.py`.
    assert rotinas.LACOS["reler_abertas"] == ("Releitura das OS abertas", 1800)


async def test_seleciona_so_abertas_recentes_e_rele_com_o_harmonit(monkeypatch):
    await _semear(90001, 0, "Nova", 2)           # aberta, situação 0 -> entra
    await _semear(90002, 890, "Iniciada", 10)    # aberta -> entra
    await _semear(90003, 1316, "Finalizado", 3)  # finalizada -> fora
    await _semear(90004, 890, "Nova", 45)        # previsão velha -> fora
    await _semear(90005, 890, "Nova", 1, excluida=True)  # excluída -> fora

    alvos = dict(await scan.abertas_recentes())
    assert set(alvos) == {90001, 90002}

    # O Harmonit diz que a 90001 GANHOU situação (o caso que desalinhava).
    respostas = {
        90001: {"id": 900010, "situacaoId": 890, "statusStr": "Nova", "status": 2,
                "dataPrevisao": _previsao(2), "descricao": "Termo 8965"},
        90002: {"id": 900020, "situacaoId": 890, "statusStr": "Iniciada", "status": 2,
                "dataPrevisao": _previsao(10)},
    }
    pedidos = []

    async def harmonit_falso(caminho, params=None):
        pedidos.append(params["numeroOs"])
        return respostas[params["numeroOs"]]

    monkeypatch.setattr(scan, "harmonit_get", harmonit_falso)
    r = await scan.reler_abertas()

    assert sorted(pedidos) == [90001, 90002], "leu só as abertas recentes"
    assert r == {"abertas": 2, "relidas": 2, "situacao_mudou": 1,
                 "excluidas": 0, "erros": 0}
    with storage._connect() as conn:
        sit, termo = conn.execute(
            "SELECT situacao_id, termo FROM os_historico WHERE numero_os = 90001").fetchone()
    assert sit == 890, "a situação nova chegou ao cache que o painel lê"
    assert termo == "8965", "o termo vem pela mesma gravação do resync"
