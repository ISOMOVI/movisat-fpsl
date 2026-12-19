"""SO LEITURA: cada tela do registro e o icone dela; confere se a classe existe no CSS do bootstrap-icons publicado."""
import glob, re, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import telas
css = open(sorted(glob.glob("/home/claude/movizap_painel/frontend/dist/assets/index-*.css"))[-1]).read()
css_vivo = open("/home/claude/movizap_painel/frontend/dist/" + re.search(r'href="/(assets/index-[^"]+\.css)"', open("/home/claude/movizap_painel/frontend/dist/index.html").read()).group(1)).read()
existe = set(re.findall(r"\.(bi-[a-z0-9-]+)::?before", css_vivo))
print("classes bi no css publicado:", len(existe))
reg = getattr(telas, "TELAS", None) or getattr(telas, "REGISTRO", None)
if reg is None:
    print("atributos:", [a for a in dir(telas) if a.isupper()])
    sys.exit()
itens = reg.items() if isinstance(reg, dict) else [(t.get("codigo"), t) for t in reg]
for cod, t in itens:
    ic = (t or {}).get("icone")
    if not ic or ic.replace("bi ", "").strip() not in existe:
        print("SEM FORMA:", cod, repr(ic), t.get("titulo") or t.get("nome"), "| menu:", t.get("menu", t.get("grupo")), "| aba_de:", t.get("aba_de"))
