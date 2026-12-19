"""SO LEITURA: as telas que um OWNER recebe em /api/sessao/eu -> /dev/shm/sonda_menu_1812/telas_owner.json (600)."""
import json, os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import banco, telas
banco.abrir()
lin = telas.do_usuario({"owner": True, "permissoes": [], "telas_concedidas": [], "login": "x"})
fd = os.open("/dev/shm/sonda_menu_1812/telas_owner.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f: json.dump(lin, f)
print("telas do owner:", len(lin))
for t in lin:
    print(t["codigo"], "|", t["titulo"], "|", t["icone"], "| grupo:", t["grupo"], "| sub:", t["subgrupo"], "| aba_de:", t["aba_de"])
