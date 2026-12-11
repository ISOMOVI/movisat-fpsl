"""C1 — o cliente do Financeiro (mockups 1 e 2: competência, placas, saldo líquido, flag cobrar, termos).

Rotas novas desta frente, e SÓ dela (10/12). Prefixo já liberado na
ponte do MoviZap (`ponte_painel_fpsl.CAMINHOS`, prefixo `car`).

  GET  /{cnpj}?competencia=AAAA-MM                 a aba Competência
  POST /{cnpj}/cobrar                              liga/desliga "cobrar" numa linha
  GET  /{cnpj}/cobrar/historico?numero&placa&item  quem mudou e quando
  GET  /{cnpj}/termos                              a aba Termos
  GET  /{cnpj}/termos/{termo_id}?competencia=      o termo aberto na própria aba

Mesma tranca do `car_router` (aba `financeiro`). A regra mora em
`painel/c1_cliente_1012.py`.
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import requer_aba
from .. import c1_cliente_1012 as c1
from . import car_router as car

router = APIRouter(prefix="/painel/api/car/cliente-1012", tags=["c1_cliente_1012_router"],
                   dependencies=[Depends(requer_aba("financeiro"))])


def _recusa(e):
    return HTTPException(400, str(e))


@router.get("/{cnpj}")
async def competencia(cnpj: str, competencia: str | None = Query(None)):
    comp = car._competencia(competencia)

    def _ler(conn):
        return c1.competencia(conn, car._resolver_cnpj(conn, cnpj.strip()), comp)
    return await car._exec(_ler)


@router.post("/{cnpj}/cobrar")
async def cobrar(cnpj: str, corpo: dict, usuario: dict = Depends(requer_aba("financeiro"))):
    corpo = corpo or {}
    if not isinstance(corpo.get("cobrar"), bool):
        raise HTTPException(400, "cobrar é obrigatório (verdadeiro ou falso)")
    comp = car._competencia(corpo.get("competencia"))

    def _grava(conn):
        try:
            return c1.gravar_marcacao(
                conn, car._resolver_cnpj(conn, cnpj.strip()), comp,
                numero=corpo.get("numero"), placa_chave=corpo.get("placa_chave"),
                item=corpo.get("item"), cobrar=corpo["cobrar"],
                por=car._autor(usuario), motivo=corpo.get("motivo"))
        except c1.Recusa as e:
            raise _recusa(e)
    return await car._exec(_grava)


@router.get("/{cnpj}/cobrar/historico")
async def historico(cnpj: str, numero: str = Query(""), placa_chave: str = Query(""),
                    item: str = Query("")):
    def _ler(conn):
        return {"historico": c1.historico_marcacao(
            conn, car._resolver_cnpj(conn, cnpj.strip()), numero, placa_chave, item)}
    return await car._exec(_ler)


@router.get("/{cnpj}/termos")
async def termos(cnpj: str):
    def _ler(conn):
        return c1.termos(conn, car._resolver_cnpj(conn, cnpj.strip()))
    return await car._exec(_ler)


@router.get("/{cnpj}/termos/{termo_id}")
async def termo(cnpj: str, termo_id: int, competencia: str | None = Query(None)):
    comp = car._competencia(competencia)

    def _ler(conn):
        try:
            return c1.termo(conn, car._resolver_cnpj(conn, cnpj.strip()), termo_id, comp)
        except c1.Recusa as e:
            raise HTTPException(404, str(e))
    return await car._exec(_ler)
