"""Gera, SEM ENVIAR nada, os dois PDFs que seguem ao cliente (a OS e o checklist) de uma OS, para conferência.
Uso: cd ~/movizap_painel && ./venv/bin/python ~/fpsl_interno/sonda/gerar_pdfs.py <numero_da_os>
"""
import os, sys
sys.path.insert(0, os.getcwd())
from movizap import os_envio
n = int(sys.argv[1]); quem = {"nome": "sonda"}
ficha = os_envio.ler_ficha(quem, n)
os.makedirs("/dev/shm/sonda_ck", exist_ok=True)
a = os_envio.pdf_da_os(ficha); open(f"/dev/shm/sonda_ck/OS_{n}.pdf", "wb").write(a)
b = os_envio.pdf_do_checklist(quem, ficha)
print("PDF da OS:", len(a), "bytes · páginas:", a.count(b"/Type /Page\n") or a.count(b"/Type /Page"))
if b:
    open(f"/dev/shm/sonda_ck/Checklist_OS_{n}.pdf", "wb").write(b)
    print("PDF do checklist:", len(b), "bytes · imagens embutidas:", b.count(b"/Subtype /Image"))
else:
    print("PDF do checklist: a OS não tem checklist")
