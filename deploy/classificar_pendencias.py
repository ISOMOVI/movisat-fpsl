"""Dá o TIPO às pendências que a base dos clientes já gravou: `divergencia` × `limite_do_cruzamento`. 15/12/2026.

    cd ~/fpsl_interno && ./venv/bin/python deploy/classificar_pendencias.py              (só conta)
    cd ~/fpsl_interno && ./venv/bin/python deploy/classificar_pendencias.py --executar   (grava)
Nada some e nada é resolvido: só muda a coluna `tipo`. Idempotente. O FPSL atual é aberto SÓ PARA LEITURA.
Limite do cruzamento = "está na WESO e não aparece nos termos" quando o identificador não é placa ou o cliente não tem
placa nenhuma nos termos (regra única em `base_cliente.tipo_da_pendencia`). Medido em 15/12: 186 de 1.732.
"""
import os, sqlite3, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from fpsl_interno import base_cliente as bc, nucleo

atual = sqlite3.connect("file:" + os.path.expanduser("~/fpsl_weso/data/fpsl.db") + "?mode=ro", uri=True)
con = nucleo.abrir(os.path.join(os.environ.get("FPSL_INTERNO_DADOS", os.path.join(RAIZ, "dados")), "fpsl_interno.db"))
gravar = "--executar" in sys.argv
r = bc.reclassificar(con, atual, gravar=gravar)
if gravar:
    nucleo.registrar(con, "classificação das pendências (15/12)", "PENDENCIAS_CLASSIFICADAS", texto=str(r)); con.commit()
print(("GRAVADO: " if gravar else "(ensaio, nada gravado) ") + str(r))
print("no banco agora:", dict(con.execute("SELECT tipo, count(*) FROM pendencia WHERE resolvida_em IS NULL GROUP BY tipo").fetchall()))
