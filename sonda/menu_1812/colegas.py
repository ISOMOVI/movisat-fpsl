"""SO LEITURA: id, nome e se tem foto de cada atendente ativo -> /dev/shm/sonda_menu_1812/colegas.json (600)."""
import json, os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import banco
banco.abrir()
lin = [{"id": r["id"], "nome": r["nome"], "tem_foto": r["foto"] is not None}
       for r in banco.varios("SELECT id, nome, foto FROM atendente WHERE ativo AND login NOT LIKE 'zz_sonda%%' ORDER BY id")]
fd = os.open("/dev/shm/sonda_menu_1812/colegas.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f: json.dump(lin, f)
print("colegas:", len(lin))
