"""O contrato que o "Gerar OS" do chamado (MoviZap, F14, 10/12) usa do FPSL.

🔵 Dele: *"ao gerar a OS, as regras são as mesmas e validações também"*. Por
isso o MoviZap NÃO clona a geração: o modal dele chama as MESMAS rotas da tela
Operações (`/painel/api/operacoes/...`) pela ponte das telas, com a lista
fechada em `movizap/chamado_gera_os.py`. Este teste trava, do lado do FPSL, o
que aquela lista supõe -- se alguém renomear um perfil ou uma rota daqui, o
modal quebraria calado do outro lado.

Escrito ANTES de `c7_os_do_chamado_1012_router.ROTAS_USADAS` existir.
"""
import asyncio
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.painel import auth, operacoes_config as cfg          # noqa: E402
from fpsl_weso.painel.routers import c7_os_do_chamado_1012_router as c7  # noqa: E402
from fpsl_weso.painel.routers import operacoes_router                 # noqa: E402

PERFIS = {"manutencao_upgrade": "Manutenção com Upgrade de tecnologia",
          "manutencao_troca": "Manutenção com troca",
          "manutencao_local": "Manutenção no local"}


def test_os_tres_perfis_existem_estao_ativos_e_sao_manutencao():
    ativos = cfg.ativos()
    for pid, rotulo in PERFIS.items():
        p = cfg.PERFIS[pid]
        assert p["label"] == rotulo
        assert pid in ativos
        # manutenção: sem termo, sem financeira, problema MANUTENÇÃO
        assert p.get("sem_termo") and p.get("sem_financeira")
        assert p["problema_nome"] == "MANUTENÇÃO"
    assert c7.PERFIS == tuple(PERFIS)


def test_as_rotas_que_o_modal_usa_existem_com_o_metodo_certo():
    tem = {(m, r.path) for r in operacoes_router.router.routes for m in r.methods}
    assert c7.ROTAS_USADAS, "a lista do contrato está vazia"
    for metodo, sub in c7.ROTAS_USADAS:
        assert (metodo, "/painel/api/operacoes/" + sub) in tem, (metodo, sub)


def test_o_lote_guarda_o_perfil():
    """O MoviZap confere que a rodada é de manutenção lendo `lote.perfil`."""
    from fpsl_weso.painel import operacoes_registro
    fonte = pathlib.Path(operacoes_registro.__file__).read_text(encoding="utf-8")
    assert "perfil              TEXT" in fonte


def test_quem_chega_pela_ponte_passa_na_aba_operacoes():
    usuario = {"login": "movizap:Teste", "ponte": True, "abas": [], "owner": False}
    checar = auth.requer_aba("operacoes")
    assert asyncio.run(checar(usuario=usuario)) is usuario


def test_o_roteador_c7_nao_tem_rota_propria():
    """A regra fica num lugar só: nenhuma rota nova de geração aqui."""
    assert c7.router.routes == []
