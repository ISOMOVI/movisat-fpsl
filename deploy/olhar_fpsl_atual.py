"""SÓ LEITURA do banco do FPSL atual: nomes de tabela, colunas e contagem. Não lê `config` nem segredo."""
import sqlite3, os, sys
c = sqlite3.connect("file:" + os.path.expanduser("~/fpsl_weso/data/fpsl.db") + "?mode=ro", uri=True)
quer = sys.argv[1:] or None
for (t,) in c.execute("select name from sqlite_master where type='table' order by name"):
    if t == "config" or "segredo" in t or "token" in t or "sess" in t: continue
    if quer and not any(q in t for q in quer): continue
    cols = [r[1] for r in c.execute(f"pragma table_info({t})")]
    n = c.execute(f"select count(*) from {t}").fetchone()[0]
    print(f"{t} [{n}]: {', '.join(cols)}" if quer else f"{t} [{n}]")
