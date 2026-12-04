"""Primeira semeadura das fichas de `cadastro_empresa`. 03/12/2026.

🚨 CHAMA A ROTA, NAO UMA COPIA DELA. A regra de quem vence (espelho x contrato)
e de o que se preserva (ficha editada a mao) mora no router, e e a mesma que a
tela usa todo dia. Reescrever a regra aqui criaria uma segunda verdade, e a
divergencia so apareceria quando alguem comparasse os dois numeros.

Seco por padrao: so conta. Para gravar, `--aplicar`.

Roda na VPS, de /home/claude/fpsl_weso:
  venv/bin/python semear_cadastros.py
  venv/bin/python semear_cadastros.py --aplicar
"""
import asyncio
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fpsl_weso import storage
from fpsl_weso.painel import cadastro_leitura as leitura
from fpsl_weso.painel import cadastro_tabelas as tabelas
from fpsl_weso.painel.routers import cadastros_router as rota


def antes():
    with sqlite3.connect(storage.DB_PATH) as conn:
        tabelas.criar(conn)
        return leitura.resumo(conn)


async def main():
    aplicar = "--aplicar" in sys.argv
    a = antes()
    print(f"ANTES : {a['empresas']['total']} fichas · "
          f"{a['espelho']['linhas']} no espelho · "
          f"{a['empresas']['sem_ficha']} clientes do contrato sem ficha")
    if not aplicar:
        print("\nSECO. Para gravar: --aplicar")
        return 0

    # 🚨 O MESMO CAMINHO DA TELA. `semear_empresas` e a funcao da rota; o
    # `Depends` nao roda fora do FastAPI, entao o usuario vai a mao -- e ele
    # e o AUTOR gravado em `atualizado_por`, como a tela faria.
    r = await rota.semear_empresas(usuario={"login": "semeadura_0312"})
    print(f"\ncriadas do espelho : {r['criadas']['harmonit']}")
    print(f"criadas do contrato: {r['criadas']['contrato']}")
    print(f"atualizadas        : {r['atualizadas']}")
    print(f"preservadas manuais: {r['preservadas_manuais']}")
    d = r["resumo"]["empresas"]
    print(f"\nDEPOIS: {d['total']} fichas · por fonte {d['por_fonte']} · "
          f"{d['sem_ficha']} do contrato ainda sem ficha")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
