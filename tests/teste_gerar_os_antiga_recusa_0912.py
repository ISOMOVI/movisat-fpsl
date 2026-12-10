"""X2 (09/12): a rota ANTIGA `/painel/api/gerar-os` recusa serviço 0 antes de
qualquer escrita -- a mesma regra da Operações (decisão dele: o servidor recusa
antes de criar qualquer OS; foi serviço 0 que deixou o termo 8973 só com a FIN).
Escrito ANTES do código (M17.1)."""
import pathlib
import sys
from urllib.parse import quote

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel.routers import os_router  # noqa: E402

CHAVE = "zz-chave-gerar-os-antiga"


def test_servico_zero_e_422_antes_de_tudo(monkeypatch):
    settings.ponte_fpsl_segredo = CHAVE
    chamado = []

    async def nao_pode(*a, **k):
        chamado.append(1)
        raise AssertionError("resolveu vínculos antes de recusar")

    monkeypatch.setattr(os_router, "_resolver_vinculos", nao_pode)
    app = FastAPI()
    app.include_router(os_router.router)
    perfil = next(iter(os_router.PERFIS))
    corpo = {"perfil": perfil, "cliente_id": 998063, "termo": "123", "produto_servico_id": 0,
             "placas": [{"placa": "ABC1D23", "veiculo": "x"}], "confirmar": False}
    with TestClient(app) as c:
        r = c.post("/painel/api/gerar-os", json=corpo,
                   headers={"X-Ponte-Key": CHAVE, "X-Ponte-Usuario": quote("teste")})
    assert r.status_code == 422, r.text
    assert "serviço" in r.json()["detail"].lower()
    assert chamado == []
