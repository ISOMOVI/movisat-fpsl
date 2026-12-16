"""Testes HTTP do servico do FPSL interno. Banco e pastas temporarios; nada de producao.
Uso: ./venv/bin/python tests/teste_app.py   (sai com 1 se falhar)
"""
import json, os, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix="fpsl_interno_app_")
open(os.path.join(tmp, "chave"), "w").write("chave-de-teste")
os.environ["FPSL_INTERNO_DADOS"] = os.path.join(tmp, "dados"); os.environ["FPSL_INTERNO_CHAVE_ARQ"] = os.path.join(tmp, "chave")
sys.path.insert(0, os.path.dirname(AQUI))
from fastapi.testclient import TestClient
import app as servico
cli = TestClient(servico.app)
H = {"X-Interno-Key": "chave-de-teste", "X-Ponte-Usuario": "Teste%20da%20Silva"}
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)[:300]) if not cond else ""))
    if not cond: falhas.append(nome)

checar("saude responde sem chave", cli.get("/api/saude").status_code == 200)
sem = []
for r in servico.app.routes:
    caminho = getattr(r, "path", "")
    if not caminho.startswith("/api/") or caminho == "/api/saude": continue
    for m in r.methods - {"HEAD", "OPTIONS"}:
        u = caminho.replace("{vid}", "1").replace("{numero}", "1").replace("{pid}", "1").replace("{rid}", "1").replace("{aid}", "1").replace("{slug}", "x").replace("{item_id}", "1").replace("{tid}", "1").replace("{eid}", "1").replace("{gesto}", "mover").replace("{doc}", "1").replace("{qual}", "tipo").replace("{id_}", "1")
        if cli.request(m, u).status_code != 401: sem.append((m, caminho))
checar("toda rota exige a chave (401 sem ela)", not sem, sem)
checar("chave errada e recusada", cli.get("/api/resumo", headers={"X-Interno-Key": "errada"}).status_code == 401)

# ---- termo: ler -> amarrar -> aplicar ----
pdf = open(os.path.join(AQUI, "fixtures", "pdf", "Contrato_8966.pdf"), "rb").read()
r = cli.post("/api/termo/ler", headers=H, files={"arquivo": ("t.pdf", pdf, "application/pdf")})
checar("ler termo devolve a previa", r.status_code == 200 and r.json().get("termo") == 8966, r.text)
p = r.json()
esc = [i for i in p["itens"] if i["precisa_escolher"]]
checar("8966: ha item que pede a escolha do veiculo", len(esc) >= 1, [i["item"] for i in p["itens"]])
checar("8966: item com quantidade = veiculos ja vem amarrado a todos", any(i["destino"] == "inventario" and len(i["veiculos"]) == 2 for i in p["itens"]))
checar("ler nao aplica nada", cli.get("/api/termos", headers=H).json()["itens"] == [])
r = cli.post("/api/termo/aplicar", headers=H, json={"token": p["token"], "amarracao": {}})
checar("aplicar sem amarrar o item pendente e recusado (422)", r.status_code == 422, r.text)
alvo = [v["seq"] for v in p["veiculos"] if v["recebe_item"]][0]
am = {str(i["seq"]): [alvo] for i in esc}
r = cli.post("/api/termo/aplicar", headers=H, json={"token": p["token"], "amarracao": am})
checar("aplicar com a amarracao funciona e nao deixa pendencia", r.status_code == 200 and r.json()["resultado"] == "aplicado" and r.json()["pendencias"] == 0, r.text)
t = cli.get("/api/termo/8966", headers=H).json()
vids = [m["veiculo_id"] for m in t["movimentos"]]
inv = {v: [x["item"] for x in cli.get(f"/api/veiculo/{v}", headers=H).json()["inventario"]] for v in vids}
com = [v for v, itens in inv.items() if any("loqueio" in x for x in itens)]
checar("o item amarrado entrou so no veiculo escolhido", len(com) == 1, inv)
checar("o autor do termo e quem veio pela ponte", cli.get("/api/termos", headers=H).json()["itens"][0]["por"] == "movizap:Teste da Silva")
r = cli.post("/api/termo/aplicar", headers=H, json={"token": p["token"], "amarracao": am})
checar("aplicar de novo nao duplica", r.json()["resultado"] == "ja aplicado" and len(cli.get("/api/termos", headers=H).json()["itens"]) == 1, r.text)
checar("arquivo que nao e PDF e recusado", cli.post("/api/termo/ler", headers=H, files={"arquivo": ("x.pdf", b"nao sou pdf", "application/pdf")}).status_code == 422)
checar("token inventado nao acha leitura", cli.post("/api/termo/aplicar", headers=H, json={"token": "abc123", "amarracao": {}}).status_code == 404)
checar("lista de veiculos acha pela placa", cli.get("/api/veiculos?q=" + t["movimentos"][0]["ident"], headers=H).json()["total"] >= 1)
checar("definir placa em veiculo que ja tem placa e recusado", cli.post(f"/api/veiculo/{vids[0]}/placa", headers=H, json={"placa": "AAA1A11"}).status_code == 422)
checar("reajuste sem motivo e recusado", cli.post(f"/api/veiculo/{vids[0]}/reajuste", headers=H, json={"item": "x", "valor_cent": 1, "motivo": ""}).status_code == 422)

# ---- checklist ----
m = cli.get("/api/checklist/modelo/checklist-servico", headers=H).json()
fotos = [c["nome"] for c in m["campos"] if c["tipo"] in ("foto", "assinatura") and c["obrigatorio"]]
checar("modelo tem as 8 fotos obrigatorias e as 2 assinaturas (quem acompanhou e o tecnico)", len(fotos) == 10 and "assinatura" in fotos and "assinatura_tecnico" in fotos, fotos)
checar("tipo de servico e tecnico NAO sao campos: vem da OS", not any(c["nome"] in ("tipo_servico", "tecnico") for c in m["campos"]))
vals = {"tipo_servico": "Instalação", "visita": "Produtiva (Serviço realizado)", "atraso": "Não", "km": "12345", "tensao_desligada": "12,4", "tensao_ligada": "14,1",
        "lataria": "Ok", "farol_lanterna": "Ok", "setas": "Ok", "vidro": "Ok", "alarme": "Ok", "buzina": "Ok", "local_ocultacao": "painel", "acessorios": ["Bloqueio"],
        "acompanhante_nome": "Fulano de Tal", "acompanhante_doc": "123", "campo_que_nao_existe": "x"}
corpo = {"valores": json.dumps(vals), "veiculo_id": str(vids[0]), "numero_os": "900001", "tecnico": "Técnico de Teste"}
r = cli.post("/api/checklist/resposta", headers=H, data=corpo)
checar("checklist sem as fotos e recusado, dizendo o que falta", r.status_code == 422 and "falta" in r.text, r.text)
arqs = [("arquivos", (f"{n}__{n}.jpg", b"\xff\xd8\xff" + n.encode(), "image/jpeg")) for n in fotos]
ruim = dict(vals, lataria="Outro")
r = cli.post("/api/checklist/resposta", headers=H, data=dict(corpo, valores=json.dumps(ruim)), files=arqs)
checar("marcar 'Outro' sem descrever e recusado", r.status_code == 422, r.text)
r = cli.post("/api/checklist/resposta", headers=H, data=corpo, files=arqs)
checar("checklist completo e gravado", r.status_code == 200 and r.json().get("id"), r.text)
rid = r.json()["id"]
d = cli.get(f"/api/checklist/resposta/{rid}", headers=H).json()
checar("a resposta fica ligada ao veiculo e a OS", d["resposta"]["veiculo_id"] == vids[0] and d["resposta"]["numero_os"] == "900001")
checar("chave que nao e do modelo nao entra", "campo_que_nao_existe" not in d["resposta"]["valores"])
checar("os 10 arquivos ficaram guardados (8 fotos e 2 assinaturas)", len(d["arquivos"]) == 10, len(d["arquivos"]))
ruim = [("arquivos", (f"{n}__x.j/../../p", b"\xff\xd8\xff", "image/jpeg")) for n in fotos]
r2 = cli.post("/api/checklist/resposta", headers=H, data=corpo, files=ruim)
import glob
fora = [f for f in glob.glob(os.path.join(tmp, "dados", "checklist", "**", "*"), recursive=True) if os.path.isfile(f) and not os.path.realpath(f).startswith(os.path.realpath(os.path.join(tmp, "dados", "checklist")))]
checar("nome de arquivo malicioso nao escreve fora da pasta do checklist", r2.status_code == 200 and not fora and not os.path.exists(os.path.join(tmp, "dados", "p")), r2.text)
a = cli.get(f"/api/checklist/arquivo/{d['arquivos'][0]['id']}", headers=H)
checar("o arquivo volta inteiro", a.status_code == 200 and a.content.startswith(b"\xff\xd8\xff"))
checar("devolver sem motivo e recusado", cli.post(f"/api/checklist/resposta/{rid}/estado", headers=H, json={"estado": "devolvido"}).status_code == 422)
checar("aprovar funciona", cli.post(f"/api/checklist/resposta/{rid}/estado", headers=H, json={"estado": "aprovado"}).status_code == 200 and cli.get(f"/api/checklist/resposta/{rid}", headers=H).json()["resposta"]["estado"] == "aprovado")
checar("os checklists aparecem na ficha do veiculo", len(cli.get(f"/api/veiculo/{vids[0]}", headers=H).json()["checklists"]) == 2)
checar("resumo conta termo e checklist", (lambda x: x["termos"] == 1 and x["checklists"] == 2)(cli.get("/api/resumo", headers=H).json()))

# ---- inventario do cliente (Contratual) ----
r8966 = cli.get("/api/termo/8966", headers=H).json()
doc = r8966["termo"]["cliente_chave"]
inv = cli.get(f"/api/cliente/{doc}/inventario", headers=H).json()
checar("inventario do cliente: os veiculos dele com os itens e o total mensal", inv["ativos"] == 2 and all(v["itens"] for v in inv["veiculos"]) and inv["mensal_cent"] > 0, (inv["ativos"], inv["mensal_cent"]))
checar("inventario de cliente que nao existe vem vazio, nao erro", cli.get("/api/cliente/00000000000191/inventario", headers=H).json()["veiculos"] == [])
# ---- 15/12 (noite): a pendencia tem TIPO (divergencia x limite do cruzamento) ----
pe = cli.get("/api/pendencias", headers=H).json()
checar("pendencias: a rota conta as duas pelo tipo e cada item diz o seu", set(pe["por_tipo"]) == {"divergencia", "limite_do_cruzamento"} and all(i["tipo"] in pe["por_tipo"] for i in pe["itens"]), pe.get("por_tipo"))
so_limite = cli.get("/api/pendencias?tipo=limite_do_cruzamento", headers=H).json()
checar("pendencias: o filtro por tipo so traz aquele tipo e a contagem continua inteira", all(i["tipo"] == "limite_do_cruzamento" for i in so_limite["itens"]) and so_limite["por_tipo"] == pe["por_tipo"])
checar("pendencias: tipo desconhecido e recusado", cli.get("/api/pendencias?tipo=qualquer", headers=H).status_code == 422)
checar("inventario do cliente: cada pendencia vem com o tipo", all("tipo" in x for x in inv["pendencias"]))

# ---- os cadastros que regulam a OS (raspagem do hControl, 2.1 a 2.6) ----
dom = lambda q, extra="": cli.get(f"/api/dominio/{q}{extra}", headers=H).json()
checar("prioridade: as 4 do Harmonit, com os mesmos ids e o SLA em minutos", {p["id"]: (p["descricao"], p["sla_min"], p["limite_min"]) for p in dom("prioridade")["itens"]} == {381: ("Baixa", 2880, 1440), 382: ("Normal", 720, 2880), 383: ("Alta", 180, 180), 384: ("Urgente", 60, 60)}, dom("prioridade")["itens"])
checar("problema: 25, com id e codigo de la", len(dom("problema")["itens"]) == 25 and any(p["id"] == 7502 and "RESCIS" in p["descricao"] for p in dom("problema")["itens"]))
checar("tipo: os 28, 5 ativos, e os de sistema marcados", (lambda t: len(t) == 28 and sum(x["ativo"] for x in t) == 5 and any(x["id"] == 1 and x["sistema"] and not x["ativo"] for x in t) and any(x["id"] == 1784 and not x["sistema"] and x["ativo"] for x in t) and sum(x["sistema"] for x in t) == 5)(dom("tipo")["itens"]))
checar("tipo so ativos devolve os 5", len(dom("tipo", "?ativos=1")["itens"]) == 5)
checar("situacao: as 17, com os ids de la", (lambda s: len(s) == 17 and {38, 251, 890, 1316, 15694, 15746, 16487} <= {x["id"] for x in s})(dom("situacao")["itens"]))
checar("status: lista fixa de 18, com Nova=2 e Finalizado=4", (lambda s: len(s) == 18 and {x["codigo"]: x["descricao"] for x in s}[2] == "Nova" and {x["codigo"]: x["descricao"] for x in s}[4] == "Finalizado")(dom("status")["itens"]))
checar("status nao tem cadastro (422)", cli.post("/api/dominio/status", headers=H, json={"descricao": "x"}).status_code == 422)
checar("cadastro desconhecido e 404", cli.get("/api/dominio/qualquer", headers=H).status_code == 404)
r = cli.post("/api/dominio/problema", headers=H, json={"codigo": 2, "descricao": "REPETIDO"})
checar("problema: codigo repetido e recusado", r.status_code == 422 and "código 2" in r.text, r.text)
r = cli.post("/api/dominio/problema", headers=H, json={"codigo": 99, "descricao": "PROBLEMA NOVO"})
checar("problema novo nasce com id nosso (1.000.000+)", r.status_code == 200 and r.json()["id"] >= 1000000, r.text)
checar("problema sem descricao e recusado", cli.post("/api/dominio/problema", headers=H, json={"codigo": 100, "descricao": " "}).status_code == 422)
checar("ultimo codigo de problema acompanha", dom("problema")["ultimo_codigo"] == 99)
checar("tipo de sistema: so o Ativo muda", cli.post("/api/dominio/tipo/1", headers=H, json={"descricao": "Outro nome", "ativo": True}).status_code == 422 and cli.post("/api/dominio/tipo/1", headers=H, json={"ativo": True}).status_code == 200 and [x for x in dom("tipo")["itens"] if x["id"] == 1][0]["ativo"] == 1)
r = cli.post("/api/dominio/tipo", headers=H, json={"descricao": "Tipo Novo", "gera_financeiro": True})
checar("tipo novo: codigo sequencial (32), nao informado", r.status_code == 200 and [x for x in dom("tipo")["itens"] if x["id"] == r.json()["id"]][0]["codigo"] == 32, r.text)
checar("prioridade: editar o SLA e inativar, sem apagar", cli.post("/api/dominio/prioridade/381", headers=H, json={"descricao": "Baixa", "sla_min": 3000, "limite_min": 1440, "sla_os_min": 0, "ativo": False}).status_code == 200 and (lambda p: p["sla_min"] == 3000 and p["ativo"] == 0)([x for x in dom("prioridade")["itens"] if x["id"] == 381][0]) and len(dom("prioridade", "?ativos=1")["itens"]) == 3)
r = cli.post("/api/dominio/situacao", headers=H, json={"descricao": "Etapa nova"})
checar("situacao nova entra no fim da ordem", r.status_code == 200 and dom("situacao")["itens"][-1]["id"] == r.json()["id"], r.text)
r = cli.get("/api/base/equipamentos", headers=H)
checar("base/equipamentos: lista do que esta nos veiculos ativos (16/12)", r.status_code == 200 and isinstance(r.json().get("itens"), list), r.text)
checar("base/equipamentos sem chave: 401", cli.get("/api/base/equipamentos").status_code == 401)
print("\n%d falha(s)" % len(falhas)); sys.exit(1 if falhas else 0)
