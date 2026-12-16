"""Monta (e, com --executar, grava) a BASE de UM cliente: Termos × WESO × OS × Planilha Lei.

    cd ~/fpsl_interno && ./venv/bin/python deploy/carregar_base_cliente.py <documento>              (só mostra)
    cd ~/fpsl_interno && ./venv/bin/python deploy/carregar_base_cliente.py <documento> --executar   (grava)
    cd ~/fpsl_interno && ./venv/bin/python deploy/carregar_base_cliente.py <documento> --desfazer   (apaga só a base)
🚨 O FPSL atual é aberto SÓ PARA LEITURA (`mode=ro`). Um cliente por vez: validar 1 antes do lote.
"""
import os, sqlite3, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from fpsl_interno import base_cliente as bc, nucleo

chave = "".join(c for c in sys.argv[1] if c.isalnum())
atual = sqlite3.connect("file:" + os.path.expanduser("~/fpsl_weso/data/fpsl.db") + "?mode=ro", uri=True)
con = nucleo.abrir(os.path.join(os.environ.get("FPSL_INTERNO_DADOS", os.path.join(RAIZ, "dados")), "fpsl_interno.db"))
autor = "carga da base (15/12)"
din = lambda c: "—" if c is None else f"R$ {c / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

if "--desfazer" in sys.argv:
    print("desfeito:", bc.desfazer(con, chave, autor)); con.commit(); sys.exit()

p = bc.montar(con, atual, chave)
print("cliente:", chave, "|", (con.execute("SELECT razao FROM cliente WHERE chave=?", (chave,)).fetchone() or ["(não está no cadastro do FPSL novo)"])[0])
print("fontes:", p["contagem"])
print(f"linhas mensais: {len(p['linhas'])} · com valor: {sum(1 for l in p['linhas'] if l['valor_cent'] is not None)} · mensal {din(sum(l['valor_cent'] or 0 for l in p['linhas']))}")
for item in sorted({l["item"] for l in p["linhas"]}):
    ls = [l for l in p["linhas"] if l["item"] == item]
    print(f"   {ls[0]['codigo'] or 'SEM CÓDIGO'} · {item}: {len(ls)} unidade(s) · valores {sorted({din(l['valor_cent']) for l in ls})} · termos {sorted({l['termo'] or 0 for l in ls})}")
print("unidades RD (segundo rastreador):", sum(1 for l in p["linhas"] if l["unidade"][1]))
print(f"pendências: {len(p['pendencias'])}")
for pe in p["pendencias"]:
    print("   ·", pe["motivo"])
if p["planos_sem_codigo"]:
    print("PLANOS SEM CÓDIGO NO CATÁLOGO (criar antes de gravar):", p["planos_sem_codigo"])
if "--executar" in sys.argv:
    try:
        r = bc.carregar(con, atual, chave, autor); con.commit(); print("GRAVADO:", r)
    except ValueError as e:
        con.rollback(); print("NÃO GRAVEI:", e); sys.exit(1)
else:
    print("(ensaio: nada gravado" + (" — a base deste cliente JÁ está carregada" if bc.ja_carregada(con, chave) else "") + ")")
