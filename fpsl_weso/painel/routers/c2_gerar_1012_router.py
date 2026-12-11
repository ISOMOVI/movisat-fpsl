"""C2 — o cliente aberto no Gerar (mockup 3), 10/12/2026.

Rotas novas desta frente, e SÓ dela. Prefixo já liberado na ponte do MoviZap
(`ponte_painel_fpsl.CAMINHOS`, chave `car`). Permissão `financeiro`, a mesma do
`car_router`: nenhuma permissão nasce ou morre aqui.

A régua mora em `painel/c2_gerar_1012.py`; aqui só entrada, transação e autor
(`por` sai do TOKEN, nunca do corpo). A leitura reusa a pré-fatura e a fila
variável do `car_router` -- as mesmas que o lote usa.
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import requer_aba
from .. import c2_gerar_1012 as c2
from .. import car_prefatura as prefatura
from . import car_router as car

router = APIRouter(prefix="/painel/api/car/gerar-1012", tags=["c2_gerar_1012_router"],
                   dependencies=[Depends(requer_aba("financeiro"))])


def _cnpj(bruto) -> str:
    c = str(bruto or "").strip()
    if not c:
        raise HTTPException(400, "informe o cnpj")
    return c


def _ler_cliente(conn, comp: str, cnpj: str) -> dict:
    pre = car._montar_com_weso(conn, comp, cnpj=cnpj)
    cli = next((c for c in pre.get("clientes") or [] if c.get("cnpj") == cnpj), None)
    var = car._variavel(conn, comp)
    bloco = (var.get("por_cliente") or {}).get(cnpj)
    nome = (cli or {}).get("nome") or (bloco or {}).get("cliente") \
        or prefatura.nomes_dos_clientes(conn).get(cnpj)
    saida = c2.cliente_aberto(
        cli, bloco, c2.lancamentos_do_mes(conn, comp, cnpj),
        c2.desmarcados(conn, comp, cnpj).get(cnpj, set()),
        c2.modos(conn, comp).get(cnpj), comp, nome=nome, cnpj=cnpj)
    saida["itens_sugeridos"] = c2.itens_ja_lancados(conn)
    saida["gravavel"] = c2.tabelas_existentes(conn) == set(c2.TABELAS)
    return saida


def _recusa(e: Exception):
    if isinstance(e, c2.TabelasAusentes):
        raise HTTPException(503, str(e))
    if isinstance(e, c2.DadoInvalido):
        raise HTTPException(400, str(e))
    if isinstance(e, LookupError):
        raise HTTPException(404, str(e))
    raise e


@router.get("/cliente")
async def cliente(competencia: str | None = Query(None), cnpj: str | None = Query(None)):
    """O cliente aberto: mensalidade por placa, serviços por OS, lançamentos."""
    comp = car._competencia(competencia)
    doc = _cnpj(cnpj)
    return await car._exec(_ler_cliente, comp, doc)


@router.post("/selecao")
async def selecao(corpo: dict, usuario: dict = Depends(requer_aba("financeiro"))):
    """Salva o que NÃO fatura (`desmarcar`) e o modo (junto/separado)."""
    comp = car._competencia((corpo or {}).get("competencia"))
    doc = _cnpj((corpo or {}).get("cnpj"))
    desmarcar = (corpo or {}).get("desmarcar") or []
    if not isinstance(desmarcar, list):
        raise HTTPException(400, "desmarcar deve ser uma lista")
    por = car._autor(usuario)

    def _gravar(conn):
        try:
            c2.salvar_selecao(conn, comp, doc, desmarcar, (corpo or {}).get("modo"), por)
        except Exception as e:  # noqa: BLE001
            _recusa(e)
        return _ler_cliente(conn, comp, doc)
    return await car._exec(_gravar)


@router.post("/lancamento")
async def lancamento(corpo: dict, usuario: dict = Depends(requer_aba("financeiro"))):
    """O lançamento novo, na hora. Devolve o cliente já com ele."""
    corpo = corpo or {}
    comp = car._competencia(corpo.get("competencia"))
    doc = _cnpj(corpo.get("cnpj"))
    por = car._autor(usuario)

    def _gravar(conn):
        try:
            c2.lancar(conn, comp, doc, corpo.get("item"), corpo.get("placa"),
                      corpo.get("quantidade", 1), corpo.get("valor"),
                      corpo.get("recorrencia", "unica"), por)
        except Exception as e:  # noqa: BLE001
            _recusa(e)
        return _ler_cliente(conn, comp, doc)
    return await car._exec(_gravar)


@router.post("/lancamento/{lancamento_id}/anular")
async def anular(lancamento_id: int, corpo: dict | None = None,
                 usuario: dict = Depends(requer_aba("financeiro"))):
    """Tira o lançamento (anula, não apaga)."""
    comp = car._competencia((corpo or {}).get("competencia"))
    por = car._autor(usuario)

    def _gravar(conn):
        try:
            r = c2.anular(conn, lancamento_id, por)
        except Exception as e:  # noqa: BLE001
            _recusa(e)
        return _ler_cliente(conn, comp, r["cnpj"])
    return await car._exec(_gravar)
