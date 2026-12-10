"""E1 (09/12): OS de retirada em "Atendimento finalizado" devolve o rastreador
ao estoque na WESO (regra 14: "inativar" = devolver ao estoque; NÃO se escreve
`status_veiculo` e NÃO se exclui o veículo).

🔵 Dele: *"O card estiver na etapa de 'Atendimento Finalizado' - então a oficina
feita de retirada desativa a placa e libera o ID na weso"*.

🚨 Escrito ANTES do código. Duplo na BORDA da WESO: nada chama a WESO de verdade.
"""
import asyncio
import json
import pathlib
import sqlite3
import sys
import tempfile
from urllib.parse import quote

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
TMP = tempfile.mkdtemp(prefix="retirada_weso_")
DB = pathlib.Path(TMP) / "fpsl_teste.db"

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import operacoes_equipamentos as eqp  # noqa: E402
from fpsl_weso.painel import retirada_weso as rw  # noqa: E402

FINAL = 15694


def oficina(placa, status):
    return {"id": 1, "veiculoId": "9", "veiculoPlaca": placa, "status": status}


def gravar_os(numero, situacao, oficinas):
    conn = sqlite3.connect(str(DB))
    conn.execute("INSERT OR REPLACE INTO os_historico (numero_os, situacao_id, oficinas_json, "
                 "visto_em, atualizado_em) VALUES (?,?,?,?,?)",
                 (numero, situacao, json.dumps(oficinas), "2026-12-09", "2026-12-09"))
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def base(monkeypatch):
    if DB.exists():
        DB.unlink()
    conn = sqlite3.connect(str(DB))
    conn.execute("""CREATE TABLE os_historico (numero_os INTEGER PRIMARY KEY, situacao_id INTEGER,
                    oficinas_json TEXT, visto_em TEXT, atualizado_em TEXT)""")
    conn.execute("CREATE TABLE config (chave TEXT PRIMARY KEY, valor TEXT)")
    conn.commit()
    conn.close()
    estado = {"liga": "0", "mudou": [], "situacao": "Instalado", "rid": 77, "mudar_ok": True}

    async def get_config(chave, default=""):
        return estado["liga"] if chave == rw.FLAG else default

    async def dados(placas, falhas=None):
        return {eqp._chave(p): {"rastreador_id": estado["rid"]} for p in placas} if estado["rid"] else {}

    async def situacao(rid):
        return estado["situacao"]

    async def mudar(rid, sit):
        estado["mudou"].append((rid, sit))
        return estado["mudar_ok"]

    monkeypatch.setattr(rw.storage, "get_config", get_config)
    monkeypatch.setattr(eqp, "dados_das_placas", dados)
    monkeypatch.setattr(eqp, "_situacao_do_rastreador", situacao)
    monkeypatch.setattr(eqp, "_mudar_situacao", mudar)
    return estado


def rodar():
    return asyncio.run(rw.rodar())


def registros(numero):
    return [r for r in asyncio.run(rw.registro()) if r["numero_os"] == numero]


def test_a_primeira_passada_so_grava_a_linha_de_base(base):
    gravar_os(100, FINAL, [oficina("AAA1A11", 2)])
    base["liga"] = "1"
    rodar()
    assert base["mudou"] == [], "OS que já estava finalizada antes NÃO é tocada"
    assert registros(100) == []


def test_desligado_so_simula_e_nao_chama_a_weso(base):
    rodar()  # linha de base vazia
    gravar_os(200, FINAL, [oficina("BBB2B22", 2)])
    rodar()
    assert base["mudou"] == []
    r = registros(200)
    assert r and r[0]["acao"] == "simulada" and r[0]["rastreador_id"] == 77


def test_ligado_devolve_ao_estoque_e_registra(base):
    rodar()
    gravar_os(300, FINAL, [oficina("CCC3C33", 2)])
    base["liga"] = "1"
    rodar()
    assert base["mudou"] == [(77, eqp.SITUACAO_LIVRE)]
    assert registros(300)[-1]["acao"] == "liberado"


def test_simulada_vira_real_quando_liga_e_nao_repete(base):
    rodar()
    gravar_os(400, FINAL, [oficina("DDD4D44", 2)])
    rodar()                      # desligado: simula
    base["liga"] = "1"
    rodar()                      # liga: faz
    rodar()                      # de novo: nada
    assert base["mudou"] == [(77, eqp.SITUACAO_LIVRE)]


def test_ja_em_estoque_nao_escreve(base):
    rodar()
    gravar_os(500, FINAL, [oficina("EEE5E55", 2)])
    base["liga"] = "1"
    base["situacao"] = eqp.SITUACAO_LIVRE
    rodar()
    assert base["mudou"] == []
    assert registros(500)[-1]["acao"] == "ja_em_estoque"


def test_sem_rastreador_conclui_sem_escrever(base):
    rodar()
    gravar_os(600, FINAL, [oficina("FFF6F66", 2)])
    base["liga"] = "1"
    base["rid"] = None
    rodar()
    assert base["mudou"] == []
    assert registros(600)[-1]["acao"] == "sem_rastreador"


def test_erro_da_weso_registra_e_nao_levanta(base):
    rodar()
    gravar_os(700, FINAL, [oficina("GGG7G77", 2)])
    base["liga"] = "1"
    base["mudar_ok"] = False
    r = rodar()
    assert registros(700)[-1]["acao"] == "erro"
    assert r["erros"] == 1


def test_ignora_fora_da_finalizada_e_sem_desinstalacao(base):
    rodar()
    gravar_os(800, 251, [oficina("HHH8H88", 2)])
    gravar_os(801, FINAL, [oficina("III9I99", 1)])
    base["liga"] = "1"
    rodar()
    assert base["mudou"] == []
    assert registros(800) == [] and registros(801) == []


def test_rotas_de_leitura_e_interruptor():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from fpsl_weso.painel.routers import retirada_router
    settings.ponte_fpsl_segredo = "zz-chave-retirada"
    app = FastAPI()
    app.include_router(retirada_router.router)
    cab = {"X-Ponte-Key": "zz-chave-retirada", "X-Ponte-Usuario": quote("teste")}
    with TestClient(app) as c:
        r = c.get("/painel/api/retirada-weso", headers=cab)
        assert r.status_code == 200, r.text
        assert "ativa" in r.json() and "registro" in r.json()
        assert c.get("/painel/api/retirada-weso").status_code == 401
