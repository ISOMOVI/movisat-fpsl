"""Backup diario do FPSL interno: copia consistente do banco (API de backup do SQLite) + as pastas de termos e checklist.
Guarda 14 dias em ~/backups/fpsl_interno/. Uso: python3 backup.py
"""
import os, sqlite3, tarfile, time
RAIZ = os.path.expanduser("~/fpsl_interno"); DEST = os.path.expanduser("~/backups/fpsl_interno")
os.makedirs(DEST, mode=0o700, exist_ok=True)
dia = time.strftime("%Y%m%d_%H%M")
alvo = os.path.join(DEST, f"fpsl_interno_{dia}.db")
o = sqlite3.connect(f"file:{RAIZ}/dados/fpsl_interno.db?mode=ro", uri=True); d = sqlite3.connect(alvo)
with d: o.backup(d)
d.close(); o.close(); os.chmod(alvo, 0o600)
tar = os.path.join(DEST, f"fpsl_interno_arquivos_{dia}.tar.gz")
with tarfile.open(tar, "w:gz") as t:
    for p in ("dados/termos", "dados/checklist"):
        if os.path.isdir(os.path.join(RAIZ, p)): t.add(os.path.join(RAIZ, p), arcname=p)
os.chmod(tar, 0o600)
velhos = sorted(f for f in os.listdir(DEST) if f.startswith("fpsl_interno_"))
limite = time.time() - 14 * 86400
for f in velhos:
    c = os.path.join(DEST, f)
    if os.path.getmtime(c) < limite: os.remove(c)
n = sqlite3.connect(alvo).execute("select count(*) from cliente_veiculo").fetchone()[0]
print(f"backup ok: {alvo} ({os.path.getsize(alvo)} bytes, {n} veiculos) + {os.path.basename(tar)}")
