"""C4 — os dados do termo na linha do histórico de operação (mockup 5).

Rotas novas desta frente, e SÓ dela (10/12). Prefixo já liberado na
ponte do MoviZap (`ponte_painel_fpsl.CAMINHOS`, chave `contratos`).

A tela que usa é a `operacoes_historico.html` (aba Operações) -- por isso a
permissão é `operacoes`, a mesma do `GET /painel/api/operacoes/historico`.
Só leitura de tabela local; a regra está em `painel/c4_operacoes_termo_1012.py`.
"""
import asyncio

from fastapi import APIRouter, Depends, Query

from ..auth import requer_aba
from .. import c4_operacoes_termo_1012 as c4
from ... import storage

router = APIRouter(prefix="/painel/api/contratos/operacoes-termo-1012", tags=["c4_operacoes_termo_1012_router"])


@router.get("")
async def linhas_do_historico(limite: int = Query(100, ge=1, le=500),
                              _=Depends(requer_aba("operacoes"))):
    """As rodadas mais recentes com placas que entram/saem, valor e adicionais."""
    def _run():
        with storage._connect() as conn:
            return c4.linhas(conn, limite)
    return {"linhas": await asyncio.get_running_loop().run_in_executor(None, _run)}
