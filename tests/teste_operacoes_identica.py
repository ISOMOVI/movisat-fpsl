"""A Operações copiada para o FPSL interno é IDÊNTICA à do FPSL atual? Roda as duas lado a lado.

Usa o venv do FPSL atual (é ele que tem a original): 
    cd ~/fpsl_weso && ./venv/bin/python ~/fpsl_interno/tests/teste_operacoes_identica.py
Só LÊ: nenhum dos dois lados grava nada. Sai com 1 se houver diferença.
"""
import glob, io, json, os, sys
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI)); sys.path.insert(0, os.path.expanduser("~/fpsl_weso"))
from fpsl_weso.painel import pdf_extractor as o_pdf, operacoes_extracao as o_ext, operacoes_conferencia as o_conf, operacoes_config as o_cfg
from fpsl_weso import placas as o_placas
from fpsl_interno.operacoes import pdf_extractor as n_pdf, operacoes_extracao as n_ext, operacoes_conferencia as n_conf, operacoes_config as n_cfg, placas as n_placas

falhas = []; feitos = 0
def igual(nome, a, b):
    global feitos
    feitos += 1
    ja, jb = json.dumps(a, ensure_ascii=False, sort_keys=True, default=str), json.dumps(b, ensure_ascii=False, sort_keys=True, default=str)
    if ja != jb: falhas.append(nome); print("DIFERENTE", nome, "\n   atual:", ja[:200], "\n   novo :", jb[:200])

def rodar(f, *a):
    try: return ("ok", f(*a))
    except Exception as e: return ("erro", type(e).__name__, str(e)[:120])

igual("PERFIS", o_cfg.PERFIS, n_cfg.PERFIS)
igual("constantes da config", {k: v for k, v in vars(o_cfg).items() if k.isupper() and k != "PERFIS"}, {k: v for k, v in vars(n_cfg).items() if k.isupper() and k != "PERFIS"})
for p in ("ABC1D23", "ABC 1234", "abc-1234", "9BD281AJPTYBM3741", "TERMO 8396", "", "A DEFINIR"):
    igual(f"placas.formatar({p!r})", rodar(o_placas.formatar, p), rodar(n_placas.formatar, p))
    igual(f"placas.eh_convencional({p!r})", rodar(o_placas.eh_convencional, p), rodar(n_placas.eh_convencional, p))
pdfs = sorted(glob.glob(os.path.join(AQUI, "fixtures", "pdf", "*.pdf")))
com_termo = [k for k, v in o_cfg.PERFIS.items() if not v.get("sem_termo")]
for caminho in pdfs:
    dados = open(caminho, "rb").read(); nome = os.path.basename(caminho)
    for perfil in com_termo:
        p = o_cfg.PERFIS[perfil]
        if p.get("venda"): a, b = rodar(o_ext.ler_termo_venda, io.BytesIO(dados)), rodar(n_ext.ler_termo_venda, io.BytesIO(dados))
        elif p.get("leitor_proprio"): a, b = rodar(o_ext.ler_termo_transf_novo, io.BytesIO(dados)), rodar(n_ext.ler_termo_transf_novo, io.BytesIO(dados))
        else: a, b = rodar(o_pdf.extrair_campos, io.BytesIO(dados), perfil), rodar(n_pdf.extrair_campos, io.BytesIO(dados), perfil)
        igual(f"{nome} · {perfil} · leitura", a, b)
        igual(f"{nome} · {perfil} · itens extras", rodar(o_ext.itens_extras, io.BytesIO(dados), perfil), rodar(n_ext.itens_extras, io.BytesIO(dados), perfil))
        if a[0] == "ok" and isinstance(a[1], dict):
            igual(f"{nome} · {perfil} · conferência", rodar(o_conf.conferir, io.BytesIO(dados), a[1]), rodar(n_conf.conferir, io.BytesIO(dados), b[1]))
print(f"\n{feitos} comparações em {len(pdfs)} termos × {len(com_termo)} perfis · {len(falhas)} diferença(s)")
sys.exit(1 if falhas else 0)
