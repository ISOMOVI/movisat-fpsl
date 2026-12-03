"""Carga inicial da carteira, na VPS. 02/12/2026.

Sem `--aplicar` NÃO GRAVA NADA: lê o dump, cruza com a CTR e imprime quantas
linhas entrariam e quantas são recusadas, com o motivo de cada recusa (§6.1 do
`Fin+Cont -Definitivo.md`).

🔵 D26, dele: *"não haverá outro upload em larga escala de dados - os demais
serão por codigoAPI ou Manual pelas telas mesmo"*. Logo esta carga é de **uma
passada**, e a idempotência está no índice: a segunda passada é recusada pelo
`UNIQUE` de `carteira_executado`.

Fonte: `/home/claude/carteira_base_inicial/planilhas_normalizadas.jsonl`
(24.933 linhas, geradas das 286 planilhas, que também subiram, em
`.../planilhas/`). O `.xlsx` é lido onde o `openpyxl` existe: o venv da
produção não o tem, e instalar pacote em produção é decisão dele.

Desfazer, se preciso:  DELETE FROM carteira_executado; carteira_placa;
carteira_ficha; carteira_contrato;  -- as 4 são novas, nada mais depende delas.

  venv/bin/python importar_carteira_vps.py [--aplicar]
"""
import collections
import pathlib
import sqlite3
import sys
from decimal import Decimal, InvalidOperation

RAIZ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from fpsl_weso.painel import carteira_tabelas as ct       # noqa: E402
from fpsl_weso.painel import carteira_importar as ci      # noqa: E402

BANCO = "/home/claude/fpsl_weso/data/fpsl.db"
DUMP = "/home/claude/carteira_base_inicial/planilhas_normalizadas.jsonl"
ATE = "2026-11"
APLICAR = "--aplicar" in sys.argv


def dec(v):
    if v in (None, ""):
        return Decimal(0)
    s = str(v).strip().replace(" ", "")
    s = (s.replace(".", "").replace(",", ".")
         if (s.count(",") and s.count(".")) else s.replace(",", "."))
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal(0)


conn = sqlite3.connect(BANCO)
ct.criar(conn)
conn.commit()

linhas = list(ci.ler_dump(DUMP))
print("dump: %d linhas" % len(linhas))
m = ci.montar(linhas, ATE, ci.situacao_na_ctr(conn), ci.termos_da_base(conn))

sit_p = collections.Counter(p["situacao"] for p in m["placas"])
res_p = collections.Counter(p["reservado_motivo"] for p in m["placas"] if p["reservado"])
acoes = collections.Counter(f["acao"] for f in m["ficha"])
sit_c = collections.Counter(c["situacao"] for c in m["contratos"])
fut = collections.Counter(x["futura"] for x in m["executado"])
cobravel = sum(dec(p["valor_vigente"]) for p in m["placas"]
               if p["situacao"] == "COBRAVEL")

print("""
ENTRARIAM
  executado ... %d  (%d executadas + %d agendadas)
  contratos ... %d  (%s)   sem termo na CTR: %d
  placas ...... %d  (%s)
     reservadas: %d  (%s)
  ficha ....... %d  (%s)
RECUSADAS
%s
  valor vigente das cobraveis: R$ %s""" % (
    len(m["executado"]), fut.get(0, 0), fut.get(1, 0),
    len(m["contratos"]), ", ".join("%s=%d" % kv for kv in sorted(sit_c.items())),
    sum(1 for c in m["contratos"] if c["termo_id"] is None),
    len(m["placas"]), ", ".join("%s=%d" % kv for kv in sorted(sit_p.items())),
    sum(res_p.values()), ", ".join("%s=%d" % kv for kv in sorted(res_p.items())),
    len(m["ficha"]), ", ".join("%s=%d" % kv for kv in sorted(acoes.items())),
    "\n".join("  %-40s %5d" % kv for kv in sorted(m["recusas"].items())) or "  nenhuma",
    cobravel.quantize(Decimal("0.01"))))

if not APLICAR:
    print("\nNADA GRAVADO. Para gravar: --aplicar")
    conn.close()
    raise SystemExit(0)

n = ci.gravar(conn, m, "carga-inicial-0212")
conn.commit()
print("\nGRAVADO: %r" % n)
# 🚨 ESTADO, NÃO RETORNO: relido do banco depois do commit.
for t in ("carteira_executado", "carteira_contrato", "carteira_placa",
          "carteira_ficha"):
    print("  %-22s %6d linhas" % (
        t, conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]))
conn.close()
