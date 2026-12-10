"""Rotas dos Gastos (E7, `FIN_3.1` no MoviZap). 2026-12-09.

🔵 Dele, 09/12: *"Hoje, com padrão meu"* -- lançamento livre de gasto, com
categoria e centro de custo.

🚨 O VALOR CHEGA EM REAIS ("1.234,56") E É CONVERTIDO AQUI, no servidor, para
centavos inteiros (`cobranca_gastos.centavos_de`). A tela não converte
dinheiro: conversão em dois lugares já fez R$ 200,53 virar R$ 20.053,00.

⚠️ Gasto errado não se apaga: `POST /{id}/anular` com motivo. Anulado sai
do total e da lista (volta com `incluir_anulados=1`) e não se edita.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..auth import requer_aba
from .. import cobranca_gastos as regra
from .. import cobranca_gastos_tabelas as tabelas

router = APIRouter(
    prefix="/painel/api/gastos",
    tags=["gastos"],
    dependencies=[Depends(requer_aba("financeiro"))],
)


class GastoNovo(BaseModel):
    data: str
    competencia: str | None = None
    descricao: str = Field(min_length=1, max_length=300)
    valor: str | float
    categoria: str
    centro_custo: str
    fornecedor: str | None = Field(default=None, max_length=200)
    forma_pagamento: str | None = None
    observacao: str | None = Field(default=None, max_length=1000)


class GastoEdicao(BaseModel):
    data: str | None = None
    competencia: str | None = None
    descricao: str | None = Field(default=None, max_length=300)
    valor: str | float | None = None
    categoria: str | None = None
    centro_custo: str | None = None
    fornecedor: str | None = Field(default=None, max_length=200)
    forma_pagamento: str | None = None
    observacao: str | None = Field(default=None, max_length=1000)


class Anulacao(BaseModel):
    motivo: str = Field(default="", max_length=300)


async def _rodar(fn, *a, **kw):
    try:
        return await tabelas.exec_(fn, *a, **kw)
    except regra.Recusa as e:
        raise HTTPException(422, str(e))
    except regra.NaoAchado as e:
        raise HTTPException(404, str(e))
    except regra.Conflito as e:
        raise HTTPException(409, str(e))


@router.get("")
async def listar(competencia: str | None = Query(None), categoria: str | None = Query(None),
                 centro_custo: str | None = Query(None), incluir_anulados: bool = Query(False)):
    return await _rodar(regra.listar_gastos, competencia=competencia, categoria=categoria,
                        centro_custo=centro_custo, incluir_anulados=incluir_anulados)


@router.get("/categorias")
async def categorias():
    return await _rodar(regra.opcoes)


@router.get("/csv")
async def exportar(competencia: str | None = Query(None)):
    corpo = await _rodar(regra.csv_gastos, competencia)
    nome = f"gastos_{competencia or 'todos'}.csv"
    return Response(content=corpo, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@router.post("")
async def criar(corpo: GastoNovo, usuario: dict = Depends(requer_aba("financeiro"))):
    return await _rodar(regra.criar_gasto, corpo.model_dump(), usuario.get("login"))


@router.put("/{gasto_id}")
async def editar(gasto_id: int, corpo: GastoEdicao,
                 usuario: dict = Depends(requer_aba("financeiro"))):
    return await _rodar(regra.editar_gasto, gasto_id, corpo.model_dump(), usuario.get("login"))


@router.post("/{gasto_id}/anular")
async def anular(gasto_id: int, corpo: Anulacao,
                 usuario: dict = Depends(requer_aba("financeiro"))):
    return await _rodar(regra.anular_gasto, gasto_id, corpo.motivo, usuario.get("login"))
