"""O "Recebido" dentro do fechamento gerado (08/12/2026).

🔵 Dele: *"depois dos fechamentos gerados, os nao pagos que abrirão cobrança
então no fechamento deve permitir marcar como 'Recebido' dentro do fechamento
gerado"*.

O que este teste prende:
1. O fechamento grava UMA linha por cliente, com as linhas dele.
2. O total do cliente soma DINHEIRO EM TEXTO sem perder centavos ("77,22" +
   "100,00" = "177,22") -- `SUM` do SQLite leria "77,22" como 77.
3. Marcar e desmarcar "Recebido" só mexe naquele cliente daquele fechamento.
4. Cliente que não está no fechamento não é marcado (0 linhas -> a rota dá 404).
5. O que fica sem "Recebido" é contado como EM ABERTO (é o que abre cobrança).

🚨 Banco TEMPORÁRIO: nada aqui toca `data/fpsl.db`.

Roda na VPS:  venv/bin/python tests/teste_car_recebido_0812.py
"""
import pathlib
import sqlite3
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

DB = str(pathlib.Path(tempfile.mkdtemp(prefix="car_recebido_")) / "teste.db")

from fpsl_weso.painel import car_tabelas                               # noqa: E402
from fpsl_weso.painel.routers import car_router as cr                  # noqa: E402

ok, falhas = 0, []


def checar(nome, esperado, obtido):
    global ok
    if esperado == obtido:
        ok += 1
        print(f"  OK   {nome}")
    else:
        falhas.append(nome)
        print(f"  FALHA {nome}: esperado {esperado!r}, obtido {obtido!r}")


assert "fpsl.db" not in DB
conn = sqlite3.connect(DB)
car_tabelas.criar(conn)
car_tabelas.migrar(conn)
lid = conn.execute(
    """INSERT INTO car_leitura (competencia, cnpj, gerada_em, por, total, assinatura,
                                escopo, vencimento, lancamentos)
       VALUES ('2026-12', NULL, '2026-12-08T20:00:00', 'zz', '277,22', 'x', 'lote', '10/01/2027', 3)""").lastrowid
lanc = [
    {"cnpj": "11", "cliente": "ZZ UM", "valor": "77,22", "tipo": "mensalidade"},
    {"cnpj": "11", "cliente": "ZZ UM", "valor": "100,00", "tipo": "mensalidade"},
    {"cnpj": "22", "cliente": "ZZ DOIS", "valor": "100,00", "tipo": "servico"},
]

print("\n[1] o fechamento grava uma linha por cliente")
checar("dois clientes gravados", 2, cr._gravar_clientes_do_fechamento(conn, lid, lanc))
d = cr._clientes_do_fechamento(conn, lid)
um = next(c for c in d["clientes"] if c["cnpj"] == "11")
checar("o cliente 11 tem 2 lançamentos", 2, um["lancamentos"])

print("\n[2] o total soma dinheiro em texto sem perder centavos")
checar("77,22 + 100,00 = 177,22", "177,22", um["total"].replace(".", "") if um["total"] else um["total"])

print("\n[3] marcar e desmarcar Recebido")
checar("nasce tudo em aberto", (0, 2), (d["recebidos"], d["em_aberto"]))
checar("marcar o 11 mexe em 1 linha", 1, cr._marcar_recebido(conn, lid, "11", True, "zz_teste"))
d = cr._clientes_do_fechamento(conn, lid)
um = next(c for c in d["clientes"] if c["cnpj"] == "11")
checar("o 11 fica recebido, com autor", (True, "zz_teste"), (bool(um["recebido_em"]), um["recebido_por"]))
checar("e o 22 segue em aberto (é o que abre cobrança)", (1, 1), (d["recebidos"], d["em_aberto"]))
cr._marcar_recebido(conn, lid, "11", False, "zz_teste")
d = cr._clientes_do_fechamento(conn, lid)
checar("desmarcar volta para em aberto", (0, 2), (d["recebidos"], d["em_aberto"]))

print("\n[3b] o em aberto é o que abre cobrança")
cr._marcar_recebido(conn, lid, "11", True, "zz_teste")
ab = cr._em_aberto(conn, "2026-12")
checar("só o 22 está em aberto", ["22"], [x["cnpj"] for x in ab["itens"]])
checar("outra competência não traz nada", [], cr._em_aberto(conn, "2026-11")["itens"])
cr._marcar_recebido(conn, lid, "11", False, "zz_teste")
checar("desmarcado, o 11 volta ao em aberto", ["11", "22"], sorted(x["cnpj"] for x in cr._em_aberto(conn)["itens"]))

print("\n[4] cliente fora do fechamento não é marcado")
checar("cnpj 99 mexe em 0 linhas", 0, cr._marcar_recebido(conn, lid, "99", True, "zz_teste"))

print("\n[5] fechamento que não existe")
try:
    cr._clientes_do_fechamento(conn, 9999)
    checar("fechamento inexistente dá 404", True, False)
except cr.HTTPException as e:
    checar("fechamento inexistente dá 404", 404, e.status_code)

print("\n" + "=" * 52)
print(f"{ok} verificações OK, {len(falhas)} falha(s)")
for f in falhas:
    print("  -", f)
sys.exit(1 if falhas else 0)
