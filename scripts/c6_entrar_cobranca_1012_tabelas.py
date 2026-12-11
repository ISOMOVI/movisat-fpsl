"""Cria as 2 tabelas do 'Entrar na cobrança' e carrega a lista da F6 (10/12/2026).

Sem `--aplicar` NÃO GRAVA NADA: diz quantas linhas a lista tem, quantas já
estão no banco e se as tabelas existem. Idempotente: rodar duas vezes não
duplica (UNIQUE cnpj+placa na `car_entrada_candidata`).

Tabelas (regra em `fpsl_weso/painel/c6_entrar_cobranca_1012.py`):
  car_entrada_candidata  -- a lista que ele recebeu (329 placas, 92 clientes)
  car_entrada_cobranca   -- o registro de cada entrada (quem, quando, valor,
                            competência de início) e o que o Desfazer precisa

Nada mais muda: `carteira_placa` só recebe linha quando alguém confirma na tela.

Desfazer este script, se preciso (antes de qualquer entrada):
  DROP TABLE car_entrada_cobranca; DROP TABLE car_entrada_candidata;

  venv/bin/python scripts/c6_entrar_cobranca_1012_tabelas.py [--aplicar] [arquivo.csv]
"""
import csv
import pathlib
import sqlite3
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from fpsl_weso.painel import c6_entrar_cobranca_1012 as c6  # noqa: E402

BANCO = RAIZ / "data" / "fpsl.db"
APLICAR = "--aplicar" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
CSV = pathlib.Path(args[0]) if args else RAIZ / "data" / "placas_sem_cobranca_101226.csv"

with open(CSV, encoding="utf-8-sig", newline="") as f:
    linhas = list(csv.DictReader(f, delimiter=";"))
clientes = {r["cnpj"] for r in linhas}
print(f"lista: {len(linhas)} placas de {len(clientes)} clientes ({CSV.name})")

conn = sqlite3.connect(BANCO, timeout=30)
existe = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                      "AND name='car_entrada_candidata'").fetchone()
if existe:
    ja = conn.execute("SELECT COUNT(*) FROM car_entrada_candidata").fetchone()[0]
    print(f"tabelas já existem; candidatas no banco: {ja}")
else:
    print("tabelas ainda não existem")

if not APLICAR:
    print("NADA GRAVADO. Para gravar: --aplicar")
    conn.close()
    raise SystemExit(0)

n = c6.carregar_lista(conn, linhas)
conn.commit()
# 🚨 ESTADO, NÃO RETORNO: relido do banco depois do commit.
total = conn.execute("SELECT COUNT(*), COUNT(DISTINCT cnpj) FROM car_entrada_candidata").fetchone()
print(f"GRAVADO: {n}; no banco agora: {total[0]} placas, {total[1]} clientes")
conn.close()
