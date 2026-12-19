"""Confere a parte de backend do pacote SEM subir o app: o main.py corrigido compila, a rota nova fica
antes de qualquer curinga e nao colide com /api/atendentes/{id}; e o CORPO da funcao nova, executado com o
banco real (so SELECT), devolve as versoes. Uso: python conferir_backend.py <main.py corrigido>"""
import ast, pathlib, sys, types
sys.path.insert(0, "/home/claude/movizap_painel")
fonte = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
arv = ast.parse(fonte)
rotas = []
for no in arv.body:
    if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for d in no.decorator_list:
            if isinstance(d, ast.Call) and getattr(d.func, "attr", "") in ("get", "api_route", "put", "post", "delete"):
                if d.args and isinstance(d.args[0], ast.Constant):
                    rotas.append((no.lineno, d.func.attr, d.args[0].value, no.name))
nova = [r for r in rotas if r[2] == "/api/fotos/atendentes"]
print("rota nova:", nova)
assert len(nova) == 1, "rota nova ausente ou duplicada"
curingas = [r for r in rotas if "{" in r[2] and r[2].startswith("/api/fotos")]
print("curingas em /api/fotos:", curingas)
assert not curingas
foto = [r for r in rotas if r[2] == "/api/atendentes/{atendente_id}/foto"]
print("rota da foto:", foto)
# o corpo da funcao nova, com o banco real
fn = next(n for n in arv.body if isinstance(n, ast.FunctionDef) and n.name == "versoes_das_fotos")
fn.decorator_list = []
fn.args.defaults = []
mod = ast.Module(body=[fn], type_ignores=[])
from movizap import banco
banco.abrir()
ns = {"banco": banco, "pathlib": pathlib, "dict": dict}
exec(compile(mod, "versoes_das_fotos", "exec"), ns)
r = ns["versoes_das_fotos"](None)
print("versoes (id -> ms):", r)
assert isinstance(r, dict) and isinstance(r["versoes"], dict) and r["versoes"]
cab = [n for n in ast.walk(arv) if isinstance(n, ast.FunctionDef) and n.name == "foto_do_atendente"][0]
print("no-cache na rota da foto:", "no-cache" in ast.get_source_segment(fonte, cab))
