"""Rotas das duas abas novas: Financeiro (`REC_1.1`) e Cobrança (`COB_1.1`).
2026-12-02.

🚨 DOIS ROUTERS NO MESMO ARQUIVO, E DESDE 03/12 A MESMA PERMISSÃO. Eles
continuam dois porque são dois prefixos e duas telas; o que mudou é a tranca.
Em 02/12 `receita` e `cobranca` eram permissões distintas, porque ver a receita
e mexer na inadimplência são poderes diferentes. 🔵 Em 03/12 ele decidiu a E3 --
*"por módulo, sem exceção -- quem recebe, recebe todas"* --, as duas viraram
`financeiro`, e as permissões próprias deixaram de existir.

⚠️ A TRANCA CRUZADA DE 02/12 MORREU COM ELAS. `teste_receita_router` tinha um
caso provando que quem tinha `receita` levava **403** na Cobrança; hoje ele
prova o contrário -- quem tem `financeiro` abre as duas, e quem não tem leva
403 nas duas. O caso não foi apagado: foi invertido, senão a suíte ficaria
verde guardando uma regra que não existe mais.

🚨 SÓ LEITURA, as duas. A rotina de inadimplência é a única escrita desta
frente, ela está desligada, e **ligá-la não passa por aqui**: o interruptor dela
mora na tela de Cobrança e a rota que o move é decisão dele, ainda não escrita.
É o oposto do que eu faria por hábito -- desenhar o PUT "porque a tela tem o
seletor" seria entregar o gatilho antes da decisão.
"""
import logging

from fastapi import APIRouter, Depends, Query

from ..auth import requer_aba
from .. import receita_leitura as leitura

log = logging.getLogger("fpsl.receita_router")

router = APIRouter(
    prefix="/painel/api/receita",
    tags=["receita"],
    dependencies=[Depends(requer_aba("financeiro"))],
)

router_cobranca = APIRouter(
    prefix="/painel/api/cobranca",
    tags=["cobranca"],
    dependencies=[Depends(requer_aba("financeiro"))],
)


@router.get("/topo")
async def topo():
    """Os cartões do Financeiro, com o estado do espelho do ERP.

    ⚠️ `espelho.lido = False` e `espelho.rotina_ativa = False` são campos, não
    texto: a tela desenha "não sabemos" a partir deles. Em 02/12 o espelho tem
    3.070 linhas de 30/10 e a rotina está desligada -- qualquer número de
    recebido aqui seria de outubro com cara de hoje.
    """
    return await leitura.ler_topo()


@router.get("/cartoes")
async def cartoes():
    """🆕 10/12: os cartões do Resumo do Financeiro (faturado do mês anterior,
    entradas e saídas por OS de termo, expectativa). A fonte de cada número está
    no `receita_leitura.cartoes`; o que não tem fonte vem `None` (a tela: "—")."""
    return await leitura.ler_cartoes()


@router.get("/serie")
async def serie():
    """Uma linha por competência, com `agendado` marcando a cauda do carnê.

    🚨 `agendado` É PROCEDÊNCIA, NÃO PREVISÃO. A planilha é carnê de 12
    parcelas: a competência futura só traz quem ainda está dentro do carnê, e
    por isso ela é rala por construção -- 📏 12/2026 traz R$ 123.976 onde
    10/2026 executou R$ 160.357.
    """
    return await leitura.ler_serie()


@router_cobranca.get("/macros")
async def macros(competencia: str = Query(..., min_length=7, max_length=7)):
    """As quatro macros da D20 para a competência pedida.

    Três delas devolvem `None` enquanto o espelho do ERP não voltar, e o campo
    `espelho` diz por quê. A quarta -- a contraprova -- funciona hoje: ela
    compara o que a planilha cobra com o que o termo assinado sustenta.
    """
    return await leitura.ler_cobranca(competencia)
