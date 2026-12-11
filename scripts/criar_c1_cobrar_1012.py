"""C1 (10/12/2026): cria a tabela `car_cobrar_flag` da marcação "cobrar" por
linha no cliente do Financeiro. IDEMPOTENTE (CREATE ... IF NOT EXISTS).

Roda na VPS, uma vez:  ./venv/bin/python scripts/criar_c1_cobrar_1012.py
Sem a tabela, a tela mostra o "cobrar" padrão (o da planilha) e recusa gravar.
"""
import pathlib
import sqlite3
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso import storage  # noqa: E402
from fpsl_weso.painel import c1_cliente_1012 as c1  # noqa: E402

with sqlite3.connect(storage.DB_PATH, timeout=30) as conn:
    antes = c1.tem_tabela(conn)
    c1.criar(conn)
    conn.commit()
    print(f"{c1.TABELA}: {'já existia' if antes else 'criada'} em {storage.DB_PATH}")
