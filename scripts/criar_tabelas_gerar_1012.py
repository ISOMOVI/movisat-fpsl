"""Cria as 3 tabelas do Gerar com o cliente aberto (C2, 10/12/2026). Idempotente.

`car_gerar_selecao` (o que não fatura), `car_gerar_modo` (junto/separado) e
`car_lancamento` (o lançamento novo). Só CREATE IF NOT EXISTS: rodar de novo
não muda nada. Não reinicia serviço (as rotas leem a existência a cada chamada).

Roda na VPS:  venv/bin/python scripts/criar_tabelas_gerar_1012.py
"""
import pathlib
import sqlite3
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso import storage                       # noqa: E402
from fpsl_weso.painel import c2_gerar_1012 as c2    # noqa: E402

with sqlite3.connect(storage.DB_PATH, timeout=30) as conn:
    criadas = c2.criar_tabelas(conn)
    conn.commit()
    existem = sorted(c2.tabelas_existentes(conn))
print(f"banco: {storage.DB_PATH}")
print(f"criadas agora: {criadas or 'nenhuma (já existiam)'}")
print(f"existem: {existem}")
sys.exit(0 if len(existem) == 3 else 1)
