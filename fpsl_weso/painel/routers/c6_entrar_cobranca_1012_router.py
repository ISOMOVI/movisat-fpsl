"""C6 — 'Entrar na cobrança' das placas ativas sem cobrança (10/12, F12).

Rotas desta frente, e SÓ dela. Prefixo liberado na ponte do MoviZap pelo `car`
(`ponte_painel_fpsl.CAMINHOS`). Regra inteira em `painel/c6_entrar_cobranca_1012.py`.

  GET  /lista      as placas que podem entrar, as à parte e as que entraram
  POST /conferir   o resumo do lote (N placas · R$ soma/mês) — NÃO grava
  POST /entrar     grava o lote inteiro; exige o resumo que a tela confirmou
  POST /desfazer   desfaz uma entrada

🚨 A rota NUNCA cria tabela: quem cria é `scripts/c6_entrar_cobranca_1012_tabelas.py`.
Sem as tabelas, 503 com a frase.
"""
import asyncio
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ... import storage
from ..auth import requer_aba
from .. import c6_entrar_cobranca_1012 as c6

router = APIRouter(prefix="/painel/api/car/entrar-cobranca-1012",
                   tags=["c6_entrar_cobranca_1012_router"],
                   dependencies=[Depends(requer_aba("financeiro"))])


async def _exec(fn, *a, **kw):
    """`fn(conn, ...)` fora do laço; commit no fim. Exceção = nada gravado."""
    def _run():
        with sqlite3.connect(storage.DB_PATH, timeout=30) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                r = fn(conn, *a, **kw)
            except c6.Recusa as e:
                raise HTTPException(400, str(e))
            except c6.SemTabela as e:
                raise HTTPException(503, str(e))
            conn.commit()
            return r
    return await asyncio.get_running_loop().run_in_executor(None, _run)


def _autor(usuario: dict) -> str:
    return (usuario or {}).get("login") or "?"


@router.get("/lista")
async def lista():
    return await _exec(c6.lista)


@router.post("/conferir")
async def conferir(corpo: dict):
    return await _exec(c6.conferir, (corpo or {}).get("itens"))


@router.post("/entrar")
async def entrar(corpo: dict, usuario: dict = Depends(requer_aba("financeiro"))):
    corpo = corpo or {}
    if corpo.get("confirmado") is not True:
        raise HTTPException(400, "confirme o resumo antes de incluir")
    return await _exec(c6.entrar, corpo.get("itens"), corpo.get("resumo"), _autor(usuario))


@router.post("/desfazer")
async def desfazer(corpo: dict, usuario: dict = Depends(requer_aba("financeiro"))):
    return await _exec(c6.desfazer, (corpo or {}).get("id"), _autor(usuario))
