"""Rotas das Regras de Cobrança (E6, `COB_2.1` no MoviZap). 2026-12-09.

🔵 Dele, 09/12: *"Hoje, com padrão meu"*. Canais, prazos e modelos de
mensagem da cobrança, com 5 regras-padrão DESLIGADAS.

🚨 GUARDA, NÃO DISPARA. Nenhuma rota aqui envia mensagem, e nenhum laço lê
esta tabela: ligar uma regra é marcar intenção, não agendar envio. O envio é
outra decisão dele (o canal foi restrito por disparo em 08/12).

⚠️ Prefixo `/painel/api/cobranca/regras`, vizinho do `/painel/api/cobranca`
das macros (`receita_router.router_cobranca`): caminhos diferentes, mesma
tranca (`financeiro`). DELETE não apaga: desativa e marca.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auth import requer_aba
from .. import cobranca_gastos as regra
from .. import cobranca_gastos_tabelas as tabelas

router = APIRouter(
    prefix="/painel/api/cobranca/regras",
    tags=["cobranca-regras"],
    dependencies=[Depends(requer_aba("financeiro"))],
)


class RegraNova(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    dias: int
    canal: str
    acao: str
    modelo: str = Field(min_length=1, max_length=2000)
    ativa: bool = False


class RegraEdicao(BaseModel):
    nome: str | None = Field(default=None, max_length=120)
    dias: int | None = None
    canal: str | None = None
    acao: str | None = None
    modelo: str | None = Field(default=None, max_length=2000)
    ativa: bool | None = None


async def _rodar(fn, *a):
    try:
        return await tabelas.exec_(fn, *a)
    except regra.Recusa as e:
        raise HTTPException(422, str(e))
    except regra.NaoAchado as e:
        raise HTTPException(404, str(e))
    except regra.Conflito as e:
        raise HTTPException(409, str(e))


@router.get("")
async def listar(incluir_removidas: bool = Query(False)):
    return await _rodar(regra.listar_regras, incluir_removidas)


@router.post("")
async def criar(corpo: RegraNova, usuario: dict = Depends(requer_aba("financeiro"))):
    return await _rodar(regra.criar_regra, corpo.model_dump(), usuario.get("login"))


@router.put("/{regra_id}")
async def editar(regra_id: int, corpo: RegraEdicao,
                 usuario: dict = Depends(requer_aba("financeiro"))):
    return await _rodar(regra.editar_regra, regra_id, corpo.model_dump(), usuario.get("login"))


@router.delete("/{regra_id}")
async def remover(regra_id: int, usuario: dict = Depends(requer_aba("financeiro"))):
    """Desativa e marca `removida_em`. 🚨 Nunca apaga a linha."""
    return await _rodar(regra.remover_regra, regra_id, usuario.get("login"))
