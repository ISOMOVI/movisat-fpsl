"""F14 (10/12) — o chamado da Operação do MoviZap gera OS de MANUTENÇÃO.

🔵 Dele: *"... permite gerar as funções de 'Manutenção com troca de tecnologia',
'Manutenção com troca' e 'Manutenção no local' do FPSL [...] se quiser, pode
aproveitar a função do FPSL [...] ao gerar a OS, as regras são as mesmas e
validações também"*.

🚨 ESTE ROTEADOR NÃO TEM ROTA, DE PROPÓSITO. Aproveitar a função quer dizer que
o modal do MoviZap chama as MESMAS rotas da tela Operações
(`/painel/api/operacoes/...`, em `operacoes_router.py`), pela ponte das telas
(`X-Ponte-Key` + `X-Ponte-Usuario`: o autor fica `movizap:<nome>`, e a ponte
passa no `requer_aba` -- a permissão do CARD é conferida no MoviZap). Uma rota
de geração aqui seria a segunda regra que diverge da primeira.

O recorte (só estas rotas e só estes perfis) mora em `movizap/chamado_gera_os.py`.
Abaixo, o CONTRATO que aquele recorte supõe; `tests/teste_c7_os_do_chamado_1012.py`
trava que ele continua verdadeiro aqui.
"""
from fastapi import APIRouter

router = APIRouter()

# os três perfis de manutenção (cfg.PERFIS), na ordem do pedido dele
PERFIS = ("manutencao_upgrade", "manutencao_troca", "manutencao_local")

# (método, rota relativa a /painel/api/operacoes/) -- as 4 etapas da tela
ROTAS_USADAS = (
    ("GET", "perfis"), ("GET", "cliente"), ("GET", "placas/do-cliente"),
    ("GET", "modelos"), ("GET", "prioridades"), ("GET", "servicos/buscar"),
    ("GET", "lote/{lote}"), ("POST", "lote"), ("POST", "placas/uma"),
    ("POST", "os/previa"), ("POST", "os/gerar"),
)
