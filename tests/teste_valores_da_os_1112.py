# -*- coding: utf-8 -*-
"""O PAGAMENTO DO TÉCNICO E O KM DO ORÇAMENTO, GRAVADOS NA OS — 11/12/2026.

🔵 Dele: *"no ato de salvá-lo já dispara alteração do valor para a OS"*.

📏 O formato das linhas é o que o Harmonit devolve, medido em 11/12 nas OS
17132, 17185 e 17006 (`produtoId`, `quantidade`, `valor`, `valorTotal`,
`cobrar`). O Harmonit é de mentira NA BORDA (`harmonit_get`/`harmonit_post` do
módulo), e ele se comporta como o de verdade foi medido: `id` atualiza, `id: 0`
cria, e a leitura devolve o que foi gravado.

🚨 BANCO TEMPORÁRIO, apontado ANTES de qualquer import do pacote.
🚨 POR HTTP também: a rota `POST /api/os/valores-de-servico` é nova.
"""
import asyncio
import pathlib
import sys
import tempfile

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TMP = tempfile.mkdtemp(prefix="valores_da_os_")
DB = pathlib.Path(TMP) / "fpsl_teste.db"

from fpsl_weso import storage  # noqa: E402

storage.DB_PATH = DB

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from fpsl_weso.config import settings  # noqa: E402
from fpsl_weso.painel import pagamento_tabelas  # noqa: E402
from fpsl_weso.painel.routers import os_scan_router  # noqa: E402
from fpsl_weso.routers import os_ponte  # noqa: E402
from fpsl_weso.services import pagamento_servico, valores_da_os  # noqa: E402

CHAVE = "zz-chave-de-teste"
CAB = {"X-Ponte-Key": CHAVE}
PAG, KM = 653939, 6971
OS_ID = 942020


def linha(i, produto, valor, *, quantidade=1.0, cobrar=False):
    return {"id": i, "produtoId": produto, "descricao": "x", "quantidade": quantidade,
            "valor": valor, "valorTotal": round(valor * quantidade, 2), "cobrar": cobrar,
            "comodato": False, "locacao": False, "locacaoBens": False,
            "quantidade_Fator": 0.0, "pesoBruto": 0.0, "pesoLiquido": 0.0,
            "produtoConversaoUnidadeId": 0, "zonasParticoesId": 0}


class Harmonit:
    """O Harmonit de mentira: guarda as linhas e responde como o de verdade."""

    def __init__(self, materiais, *, existe=True):
        self.materiais = [dict(m) for m in materiais]
        self.posts, self.existe, self.recusa, self.ignora = [], existe, None, False
        self.proximo = 9000

    async def get(self, caminho, params=None):
        if caminho.endswith("ObterOrdemServicoPorNumero"):
            if not self.existe:
                return []
            return {"id": OS_ID, "empresaId": 98, "numeroOrdem": params["numeroOs"],
                    "dataPrevisao": "17/11/2026 16:09:00", "materiais": self.materiais}
        if caminho.endswith("ObterMateriaisOrdemServico"):
            assert params == {"ordemServicoId": OS_ID}, params
            return [dict(m) for m in self.materiais]
        raise AssertionError(caminho)

    async def post(self, caminho, corpo):
        assert caminho == "/OrdemServico/SalvarMaterialOrdemServico"
        self.posts.append(dict(corpo))
        if self.recusa:
            raise HTTPException(status_code=502, detail=self.recusa)
        if self.ignora:
            return {}
        # 🚨 como o de verdade: `null` nestes dois não grava
        assert corpo["produtoConversaoUnidadeId"] is not None
        assert corpo["zonasParticoesId"] is not None
        if corpo["id"] == 0:
            self.proximo += 1
            self.materiais.append(linha(self.proximo, corpo["produtoId"], corpo["valor"],
                                        quantidade=corpo["quantidade"], cobrar=corpo["cobrar"]))
        else:
            alvo = next(m for m in self.materiais if m["id"] == corpo["id"])
            alvo.update(valor=corpo["valor"], quantidade=corpo["quantidade"],
                        valorTotal=round(corpo["valor"] * corpo["quantidade"], 2))
        return {}


@pytest.fixture(autouse=True)
def base(monkeypatch):
    monkeypatch.setattr(settings, "ponte_fpsl_segredo", CHAVE)
    with storage._connect() as conn:
        pagamento_tabelas.criar(conn)
        for t in ("pagamento_artefato", "pagamento_lote", "pagamento_evento"):
            conn.execute("DELETE FROM %s" % t)
        conn.commit()
    relidas, varridas = [], []

    async def gravar_lida(numero, d):
        relidas.append(numero)

    monkeypatch.setattr(os_scan_router, "_gravar_lida", gravar_lida)
    monkeypatch.setattr(pagamento_servico, "varrer", lambda **k: varridas.append(k) or {})
    yield {"relidas": relidas, "varridas": varridas}


def ligar(monkeypatch, harmonit):
    monkeypatch.setattr(valores_da_os, "harmonit_get", harmonit.get)
    monkeypatch.setattr(valores_da_os, "harmonit_post", harmonit.post)
    return harmonit


def gravar(*a, **k):
    return asyncio.run(valores_da_os.gravar(*a, **k))


def _eventos():
    with storage._connect() as conn:
        return conn.execute("SELECT acao, de, para, detalhe, por FROM pagamento_evento").fetchall()


# ------------------------------------------------------------------ o plano
class TestOPlano:
    def test_valor_igual_nao_gera_acao(self):
        p = valores_da_os.planejar([linha(1, PAG, 130.0), linha(2, KM, 63.8)], 130, 63.8)
        assert p["acoes"] == [] and p["recusas"] == [] and p["iguais"] == ["pagamento", "km"]

    def test_altera_a_linha_que_existe_e_inclui_a_que_falta(self):
        p = valores_da_os.planejar([linha(1, PAG, 130.0)], 230, 63.8)
        assert [(a["o_que"], a["campo"], a["de"], a["para"]) for a in p["acoes"]] == [
            ("alterar", "pagamento", 130.0, 230.0), ("incluir", "km", 0.0, 63.8)]
        assert p["acoes"][0]["id"] == 1

    def test_linha_de_cobrar_do_cliente_nao_conta_nem_e_tocada(self):
        """📏 OS 17185: KM 54,40 (técnico) + KM 54,4 x 1,30 = 70,72 (cliente)."""
        mats = [linha(1, KM, 54.4), linha(2, PAG, 80.0), linha(3, KM, 1.3, quantidade=54.4, cobrar=True)]
        p = valores_da_os.planejar(mats, 80, 54.4)
        assert p["acoes"] == [] and p["recusas"] == []
        p = valores_da_os.planejar(mats, 80, 60.0)
        assert [a["id"] for a in p["acoes"]] == [1]

    def test_duas_linhas_do_mesmo_servico_e_recusa(self):
        """📏 OS 17006 antes do conserto: dois pares de pagamento + km."""
        mats = [linha(1, PAG, 120.0), linha(2, KM, 17.0), linha(3, PAG, 120.0), linha(4, KM, 35.3)]
        p = valores_da_os.planejar(mats, 130, 35.3)
        assert p["acoes"] == [] and len(p["recusas"]) == 2
        assert "2 linhas de pagamento do técnico" in p["recusas"][0]

    def test_nunca_remove_orcamento_sem_km_e_OS_com_km_e_recusa(self):
        p = valores_da_os.planejar([linha(1, PAG, 100.0), linha(2, KM, 17.0)], 100, 0)
        assert p["acoes"] == []
        assert p["recusas"] == ["a OS tem km de deslocamento de R$ 17,00 e o orçamento não "
                                "tem: não removo linha da OS"]

    def test_linha_com_quantidade_diferente_de_1_e_recusa(self):
        p = valores_da_os.planejar([linha(1, KM, 1.0, quantidade=54.4)], 0, 60)
        assert p["acoes"] == [] and "quantidade" in p["recusas"][0]

    def test_orcamento_sem_valor_e_OS_sem_linha_nao_faz_nada(self):
        p = valores_da_os.planejar([], 0, 0)
        assert p["acoes"] == [] and p["recusas"] == []


# ---------------------------------------------------------------- a escrita
class TestAEscrita:
    def test_altera_pelo_id_inclui_o_que_falta_e_prova_relendo(self, monkeypatch, base):
        h = ligar(monkeypatch, Harmonit([linha(1678756, PAG, 130.0), linha(77, 6966, 0.0)]))
        r = gravar(17132, 230.0, 63.8, por="Erika", detalhe="orçamento nº 48 v2")
        assert r["ok"] is True and r["gravou"] is True
        assert r["na_os"] == {"pagamento": 230.0, "km": 63.8}
        assert [(c["id"], c["produtoId"], c["valor"], c["cobrar"], c["osId"]) for c in h.posts] == [
            (1678756, PAG, 230.0, False, OS_ID), (0, KM, 63.8, False, OS_ID)]
        # a linha que não é de serviço de técnico não foi tocada
        assert next(m for m in h.materiais if m["id"] == 77)["valor"] == 0.0
        # o cache foi relido e o quadro acompanhou
        assert base["relidas"] == [17132] and base["varridas"] == [{"horas": 1}]
        assert _eventos() == [("gravar_valor_na_os", "130.00 + 0.00", "230.00 + 63.80",
                               "OS 17132 · orçamento nº 48 v2", "Erika")]

    def test_valor_ja_igual_nao_escreve_nada(self, monkeypatch, base):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 230.0), linha(2, KM, 63.8)]))
        r = gravar(17132, 230.0, 63.8)
        assert r == {"ok": True, "gravou": False, "mudou": False, "numero_os": 17132,
                     "na_os": {"pagamento": 230.0, "km": 63.8},
                     "alvo": {"pagamento": 230.0, "km": 63.8}}
        assert h.posts == [] and base["relidas"] == [] and _eventos() == []

    def test_conferir_diz_o_que_faria_e_nao_escreve(self, monkeypatch):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0)]))
        r = gravar(17132, 230.0, 0, conferir=True)
        assert r["conferido_sem_gravar"] is True
        assert r["acoes"] == [{"o_que": "alterar", "campo": "pagamento", "de": 130.0, "para": 230.0}]
        assert h.posts == []

    def test_recusa_do_plano_nao_escreve_NADA_nem_o_que_poderia(self, monkeypatch):
        """🚨 Tudo ou nada: o pagamento poderia mudar, mas o km é recusa."""
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0), linha(2, KM, 17.0), linha(3, KM, 35.3)]))
        r = gravar(17006, 230.0, 35.3)
        assert r["ok"] is False and r["causa"] == "recusado" and r["gravou"] is False
        assert "2 linhas de km de deslocamento" in r["motivo"]
        assert h.posts == []

    def test_OS_em_lote_nao_e_alterada(self, monkeypatch):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0)]))
        with storage._connect() as conn:
            conn.execute("INSERT INTO pagamento_lote (id, tecnico_id, coluna, criado_em, atualizado_em) "
                         "VALUES (8, 14316, 'validacao', 'x', 'x')")
            conn.execute("INSERT INTO pagamento_artefato (tecnico_id, numero_os, valor_pagamento, "
                         " valor_km, coluna, lote_id, criado_em, atualizado_em) "
                         "VALUES (14316, 17132, 130, 63.8, 'validacao', 8, 'x', 'x')")
            conn.commit()
        r = gravar(17132, 230.0, 63.8)
        assert r["ok"] is False and r["causa"] == "em_lote"
        assert "validacao" in r["motivo"] and h.posts == []

    def test_OS_na_movimentacao_e_fora_de_lote_pode(self, monkeypatch):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 80.0)]))
        with storage._connect() as conn:
            conn.execute("INSERT INTO pagamento_artefato (tecnico_id, numero_os, valor_pagamento, "
                         " valor_km, coluna, criado_em, atualizado_em) "
                         "VALUES (14262, 17220, 80, 0, 'movimentacao', 'x', 'x')")
            conn.commit()
        assert gravar(17220, 100.0, 0)["ok"] is True
        assert h.posts[0]["valor"] == 100.0

    def test_harmonit_recusa_ja_entregue_vira_motivo_e_nao_estoura(self, monkeypatch, base):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 120.0)]))
        h.recusa = "Harmonit: Material/Serviço já entregue"
        r = gravar(16991, 121.0, 0)
        assert r["ok"] is False and r["causa"] == "harmonit" and r["gravou"] is False
        assert "já entregue" in r["motivo"]
        assert base["relidas"] == [] and _eventos() == []

    def test_escrita_aceita_que_nao_aparece_na_releitura_NAO_e_sucesso(self, monkeypatch):
        """🚨 A prova é reler: 200 do Harmonit não é valor gravado."""
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0)]))
        h.ignora = True
        r = gravar(17132, 230.0, 0)
        assert r["ok"] is False and r["causa"] == "nao_conferiu"
        assert r["na_os"] == {"pagamento": 130.0, "km": 0.0}

    def test_OS_que_nao_existe(self, monkeypatch):
        ligar(monkeypatch, Harmonit([], existe=False))
        r = gravar(99999, 5.0, 0)
        assert r["ok"] is False and r["causa"] == "os_nao_encontrada"

    def test_harmonit_fora_do_ar_na_leitura(self, monkeypatch):
        async def cai(*a, **k):
            raise HTTPException(status_code=503, detail="pool esgotado")

        monkeypatch.setattr(valores_da_os, "harmonit_get", cai)
        r = gravar(17132, 230.0, 0)
        assert r["ok"] is False and r["causa"] == "leitura"


# ------------------------------------------------------------------ a rota
@pytest.fixture
def cliente():
    app = FastAPI()
    app.include_router(os_ponte.router)
    return TestClient(app)


class TestARota:
    CORPO = {"numero_os": 17132, "pagamento": 230.0, "km": 63.8, "por": "Erika",
             "detalhe": "orçamento nº 48"}

    def test_sem_a_chave_e_com_a_chave_errada(self, cliente, monkeypatch):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0)]))
        assert cliente.post("/api/os/valores-de-servico", json=self.CORPO).status_code == 422
        r = cliente.post("/api/os/valores-de-servico", json=self.CORPO,
                         headers={"X-Ponte-Key": "errada"})
        assert r.status_code == 401 and h.posts == []

    def test_grava_por_http(self, cliente, monkeypatch):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0)]))
        r = cliente.post("/api/os/valores-de-servico", json=self.CORPO, headers=CAB)
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True and r.json()["na_os"] == {"pagamento": 230.0, "km": 63.8}
        assert len(h.posts) == 2

    @pytest.mark.parametrize("torto", [{"numero_os": 0}, {"pagamento": -1}, {"km": "muito"},
                                       {"pagamento": None}])
    def test_parametro_torto_da_422_e_nao_escreve(self, cliente, monkeypatch, torto):
        h = ligar(monkeypatch, Harmonit([linha(1, PAG, 130.0)]))
        r = cliente.post("/api/os/valores-de-servico", json={**self.CORPO, **torto}, headers=CAB)
        assert r.status_code == 422 and h.posts == []

    def test_a_rota_nao_e_engolida_por_curinga_do_router(self):
        """Rota literal nova: nenhuma rota anterior do mesmo router a casa."""
        rotas = os_ponte.router.routes
        indice = next(i for i, r in enumerate(rotas) if r.path == "/api/os/valores-de-servico")
        for r in rotas[:indice]:
            if "POST" in (r.methods or set()):
                assert not r.path_regex.match("/api/os/valores-de-servico"), r.path
