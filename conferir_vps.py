"""Confere o ESTADO depois da carga: a prefatura de 12/2026 na producao.
Chaves lidas do codigo (car_prefatura:536-566 e :440-459), nao adivinhadas."""
import collections, pathlib, sqlite3, sys
RAIZ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from fpsl_weso.painel import car_prefatura as pf
conn = sqlite3.connect("file:/home/claude/fpsl_weso/data/fpsl.db?mode=ro", uri=True)
print("carteira carregada:", len(pf.valores_da_carteira(conn)), "placas com valor vigente")
p = pf.montar(conn, "2026-12")
t = p["totais"]
print("\n=== prefatura 12/2026 ===")
for k in ("clientes","contratos","placas","com_valor","sem_valor","total","cobertura",
          "entraram_no_mes","sairam_no_mes"):
    print("  %-18s %s" % (k, t.get(k)))
fontes = collections.Counter()
for c in p["clientes"]:
    for ctr in c["contratos"]:
        for l in ctr["linhas"]:
            fontes[l["fonte_do_valor"]] += 1
print("  fonte_do_valor     ", dict(fontes))
conn.close()
