"""Rotas do Estoque (09/12/2026). Regras em `painel/estoque.py`; doc dono
`docs/fpsl/36_Estoque.md`.

🚨 `requer_aba("estoque")`: a permissão NÃO está no registro de telas do FPSL
(as telas moram só no MoviZap) e por isso não é concedível aqui -- passam o
owner do FPSL e a ponte do MoviZap, que confere a tela `EST_1.x` de lá.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auth import requer_aba
from .. import estoque as regra
from ..cobranca_gastos import Conflito, NaoAchado, Recusa

router = APIRouter(
    prefix="/painel/api/estoque",
    tags=["estoque"],
    dependencies=[Depends(requer_aba("estoque"))],
)


async def _rodar(fn, *a, **kw):
    try:
        return await regra.exec_(fn, *a, **kw)
    except Recusa as e:
        raise HTTPException(422, str(e))
    except NaoAchado as e:
        raise HTTPException(404, str(e))
    except Conflito as e:
        raise HTTPException(409, str(e))


class Interruptores(BaseModel):
    espelho_ativo: bool | None = None
    harmonit_compras_ativo: bool | None = None


class CompraNova(BaseModel):
    data: str
    fornecedor: str = Field(min_length=0, max_length=200)
    item_tipo: str
    item_ref: str
    descricao: str = Field(max_length=300)
    quantidade: int
    valor_unitario: str | float
    estado: str
    local_id: int | None = None
    nota: str | None = Field(default=None, max_length=100)
    observacao: str | None = Field(default=None, max_length=1000)


class Serie(BaseModel):
    equipamento: str | None = None
    modelo_id: int | None = None
    sim_card_id: int | None = None
    numero_chip: str | None = None
    numero_linha: str | None = None
    operadora_id: int | None = None


class Recebimento(BaseModel):
    series: list[Serie] = Field(default_factory=list, max_length=2000)


class Anulacao(BaseModel):
    motivo: str = Field(default="", max_length=300)


class ItemContado(BaseModel):
    item_tipo: str
    item_ref: str
    descricao: str | None = None
    contado: int


class Contagem(BaseModel):
    estado: str
    local_id: int | None = None
    motivo: str = Field(default="", max_length=300)
    itens: list[ItemContado] = Field(default_factory=list, max_length=5000)


@router.get("/resumo")
async def resumo():
    return await _rodar(regra.resumo)


@router.get("/arvore")
async def arvore():
    return await _rodar(regra.arvore)


@router.get("/base")
async def base(tipo: str = Query("rastreador"), busca: str = Query(""), situacao: str = Query("")):
    return await _rodar(regra.base, tipo, busca, situacao)


@router.get("/opcoes")
async def opcoes():
    return await _rodar(regra.opcoes)


@router.get("/saldos")
async def saldos(estado: str | None = Query(None), local_id: int | None = Query(None)):
    return await _rodar(regra.saldos, estado, local_id)


@router.get("/movimentos")
async def movimentos(item_ref: str | None = Query(None)):
    return await _rodar(regra.movimentos, item_ref)


@router.get("/relatorios")
async def relatorios():
    return await _rodar(regra.relatorios)


@router.get("/interruptores")
async def ler_interruptores():
    return await _rodar(regra.interruptores)


@router.put("/interruptores")
async def gravar_interruptores(corpo: Interruptores, usuario: dict = Depends(requer_aba("estoque"))):
    return await _rodar(regra.definir_interruptores, corpo.model_dump(), usuario.get("login"))


@router.post("/espelho/rodar")
async def espelho_agora():
    """"Atualizar agora": SÓ LEITURA no Harmonit, vale com o laço desligado."""
    try:
        return await regra.rodar_espelho()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"não deu para ler o Harmonit: {exc}")


@router.get("/compras")
async def compras(incluir_anulados: bool = Query(False)):
    return await _rodar(regra.listar_compras, incluir_anulados)


@router.post("/compras")
async def criar_compra(corpo: CompraNova, usuario: dict = Depends(requer_aba("estoque"))):
    return await _rodar(regra.criar_compra, corpo.model_dump(), usuario.get("login"))


@router.post("/compras/{compra_id}/receber")
async def receber(compra_id: int, corpo: Recebimento | None = None,
                  usuario: dict = Depends(requer_aba("estoque"))):
    series = [s.model_dump() for s in (corpo.series if corpo else [])]
    try:
        return await regra.receber_compra(compra_id, series, usuario.get("login"))
    except NaoAchado as e:
        raise HTTPException(404, str(e))
    except Conflito as e:
        raise HTTPException(409, str(e))


@router.post("/compras/{compra_id}/anular")
async def anular(compra_id: int, corpo: Anulacao, usuario: dict = Depends(requer_aba("estoque"))):
    return await _rodar(regra.anular_compra, compra_id, corpo.motivo, usuario.get("login"))


@router.get("/inventarios")
async def inventarios():
    return await _rodar(regra.listar_inventarios)


@router.post("/inventarios")
async def lancar_inventario(corpo: Contagem, usuario: dict = Depends(requer_aba("estoque"))):
    return await _rodar(regra.lancar_inventario, corpo.model_dump(), usuario.get("login"))
