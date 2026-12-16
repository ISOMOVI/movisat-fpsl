"""As perguntas do checklist do técnico, por TIPO de OS (aba "Perguntas" do Checklist interno). Banco temporário.
Uso: ./venv/bin/python tests/teste_checklist_modelos.py   (sai com 1 se falhar)
"""
import json, os, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix="fpsl_interno_ckm_")
open(os.path.join(tmp, "chave"), "w").write("chave-de-teste")
os.environ["FPSL_INTERNO_DADOS"] = os.path.join(tmp, "dados"); os.environ["FPSL_INTERNO_CHAVE_ARQ"] = os.path.join(tmp, "chave")
sys.path.insert(0, os.path.dirname(AQUI))
from fastapi.testclient import TestClient
import app as servico
from fpsl_interno import nucleo, checklist
cli = TestClient(servico.app)
H = {"X-Interno-Key": "chave-de-teste", "X-Ponte-Usuario": "Erika"}
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)[:500]) if not cond else ""))
    if not cond: falhas.append(nome)
post = lambda u, j=None: cli.post("/api/" + u, headers=H, json=j or {})
get = lambda u: cli.get("/api/" + u, headers=H)

M = get("checklist/modelos").json()
checar("nascem o padrão e os 5 tipos dele: Instalação, Retirada, Entrega de item, Substituição, Manutenção", [m["titulo"] for m in M["itens"]] == ["Padrão", "Entrega de item", "Instalação", "Manutenção", "Retirada", "Substituição"]
       and M["itens"][0]["padrao"] and all(m["ativo"] for m in M["itens"]), [m["titulo"] for m in M["itens"]])
checar("a lista diz quantas perguntas e quantas fotos cada tipo pede", M["itens"][1]["perguntas"] == 29 and M["itens"][1]["fotos"] == 10, M["itens"][1])
checar("a tela recebe as etapas e os tipos de resposta", M["etapas"][0] == "O serviço" and M["tipos_de_resposta"]["foto"] == "Foto" and M["tipos_de_resposta"]["lista"] == "Escolha única")

inst = get("checklist/modelo/instalacao?todos=1").json()
checar("as 4 perguntas do sistema vêm marcadas como fixas", sorted(c["nome"] for c in inst["campos"] if c["fixo"]) == ["acompanhante_doc", "acompanhante_nome", "assinatura", "assinatura_tecnico"])
campos = [c for c in inst["campos"]]
salvar = lambda slug, cs, **mais: post("checklist/modelo/" + slug, {"titulo": mais.get("titulo", "Instalação"), "ativo": mais.get("ativo", True), "campos": cs})

# editar o texto, tornar opcional, trocar foto por texto
cs = json.loads(json.dumps(campos))
km = next(c for c in cs if c["nome"] == "km"); km["rotulo"] = "KM do painel"; km["obrigatorio"] = False
fp = next(c for c in cs if c["nome"] == "foto_tras_lateral"); fp["obrigatorio"] = False
checar("editar pergunta: texto novo e deixar de ser obrigatória", salvar("instalacao", cs).status_code == 200 and (lambda m: next(c for c in m if c["nome"] == "km") == {"etapa": "O veículo antes", "nome": "km", "rotulo": "KM do painel", "tipo": "numero", "obrigatorio": False, "fixo": False})(get("checklist/modelo/instalacao").json()["campos"]))
# adicionar: pergunta com foto e pergunta de escolha
cs.append({"etapa": "O serviço feito", "rotulo": "Foto do lacre", "tipo": "foto", "obrigatorio": True})
cs.append({"etapa": "O serviço", "rotulo": "Chave do veículo entregue?", "tipo": "lista", "opcoes": ["Sim", "Não"], "obrigatorio": True})
r = salvar("instalacao", cs); depois = get("checklist/modelo/instalacao").json()["campos"]
nova = next(c for c in depois if c["rotulo"] == "Foto do lacre"); escolha = next(c for c in depois if c["rotulo"] == "Chave do veículo entregue?")
checar("adicionar pergunta com foto e pergunta de escolha: ganham nome próprio e ficam na etapa", r.status_code == 200 and nova["nome"].startswith("p_") and nova["tipo"] == "foto" and escolha["opcoes"] == ["Sim", "Não"], (nova, escolha))
checar("a ordem é a das etapas; dentro da etapa, a que veio da tela", [c["etapa"] for c in depois] == sorted([c["etapa"] for c in depois], key=checklist.ETAPAS.index) and depois[[c["etapa"] for c in depois].index("O serviço feito") - 1]["etapa"] in ("O veículo antes", "O serviço"))
# remover
cs2 = [c for c in depois if c["nome"] not in ("buzina", "foto_ciencia_cliente")]
checar("remover pergunta", salvar("instalacao", cs2).status_code == 200 and not any(c["nome"] == "buzina" for c in get("checklist/modelo/instalacao").json()["campos"]))
checar("os outros tipos não mudaram (cada tipo tem as suas perguntas)", any(c["nome"] == "buzina" for c in get("checklist/modelo/retirada").json()["campos"]) and not any(c["rotulo"] == "Foto do lacre" for c in get("checklist/modelo/retirada").json()["campos"]))
# recusas
base = get("checklist/modelo/instalacao").json()["campos"]
for nome, mexe, frase in (
    ("tirar a assinatura do técnico", lambda c: [x for x in c if x["nome"] != "assinatura_tecnico"], "Não dá para tirar"),
    ("tirar o documento de quem acompanhou", lambda c: [x for x in c if x["nome"] != "acompanhante_doc"], "Não dá para tirar"),
    ("pergunta sem texto", lambda c: c + [{"etapa": "O serviço", "rotulo": " ", "tipo": "texto"}], "falta o texto"),
    ("escolha com uma opção só", lambda c: c + [{"etapa": "O serviço", "rotulo": "X", "tipo": "lista", "opcoes": ["Sim"]}], "ao menos duas opções"),
    ("etapa que não existe", lambda c: c + [{"etapa": "Outra", "rotulo": "X", "tipo": "texto"}], "etapa desconhecida"),
    ("tipo de resposta que não existe", lambda c: c + [{"etapa": "O serviço", "rotulo": "X", "tipo": "video"}], "tipo de resposta desconhecido"),
    ("assinatura nova (só as duas do sistema)", lambda c: c + [{"etapa": "Técnico", "rotulo": "Outra assinatura", "tipo": "assinatura"}], "assinatura só existe"),
    ("trocar o tipo de pergunta do sistema", lambda c: [dict(x, tipo="texto") if x["nome"] == "assinatura" else x for x in c], "não muda de tipo"),
    ("checklist vazio", lambda c: [], "ao menos uma pergunta")):
    r = salvar("instalacao", mexe(json.loads(json.dumps(base))))
    checar(f"recusa: {nome}", r.status_code == 422 and frase in r.text, r.text[:200])
checar("recusa não gravou nada", get("checklist/modelo/instalacao").json()["campos"] == base)
checar("pergunta do sistema continua obrigatória mesmo se a tela mandar opcional", salvar("instalacao", [dict(x, obrigatorio=False) if x["nome"] == "assinatura" else x for x in json.loads(json.dumps(base))]).status_code == 200
       and next(c for c in get("checklist/modelo/instalacao").json()["campos"] if c["nome"] == "assinatura")["obrigatorio"] is True)

# tipo novo, renomear, desativar
r = post("checklist/modelo", {"titulo": "Vistoria"})
checar("tipo novo nasce com as perguntas do padrão", r.status_code == 200 and r.json()["slug"] == "vistoria" and len(get("checklist/modelo/vistoria").json()["campos"]) == 29, r.text)
checar("nome repetido é recusado (ao criar e ao renomear)", post("checklist/modelo", {"titulo": "vistoria"}).status_code == 422 and post("checklist/modelo/vistoria", {"titulo": "Retirada"}).status_code == 422)
checar("renomear mantém o tipo e as perguntas", post("checklist/modelo/vistoria", {"titulo": "Vistoria prévia"}).status_code == 200 and get("checklist/modelo/vistoria").json()["titulo"] == "Vistoria prévia")
checar("desativar: sai das listas de escolha, continua editável", post("checklist/modelo/vistoria", {"titulo": "Vistoria prévia", "ativo": False}).status_code == 200 and get("checklist/modelo/vistoria").status_code == 404
       and get("checklist/modelo/vistoria?todos=1").json()["ativo"] == 0)
checar("o padrão não pode ser desativado", post("checklist/modelo/checklist-servico", {"titulo": "Padrão", "ativo": False}).status_code == 422)
checar("tipo que não existe: 422 ao salvar, 404 ao ler", post("checklist/modelo/naoexiste", {"titulo": "X"}).status_code == 422 and get("checklist/modelo/naoexiste").status_code == 404)

# o tipo certo vai para a OS certa
PROB = {p["descricao"]: p["id"] for p in get("dominio/problema?ativos=1").json()["itens"]}
def nova_os(servico_desc, descricao=""):
    n = post("os", {"tipo_id": 1784, "problema_id": list(PROB.values())[0], "prioridade_id": 382, "produto_codigo": "S-1", "produto_descricao": servico_desc, "cliente_nome": "Cliente", "placa": "ABC1D23", "descricao": descricao}).json()["numero"]
    post(f"os/{n}/tecnico", {"nome": "Franck", "data_inicial": "2026-12-15T09:00"}); return n
n1, n2, n3, n4 = nova_os("INSTALAÇÃO"), nova_os("RETIRADA DE EQUIPAMENTO"), nova_os("VISITA TÉCNICA"), nova_os("ENTREGA OS", "Entrega de item: 5 cartões RFID")
checar("a ficha diz o tipo de checklist que vale para a OS, pelo serviço dela", [get(f"os/{n}").json()["checklist_modelo"] for n in (n1, n2, n3, n4)] == ["instalacao", "retirada", "checklist-servico", "entrega-de-item"],
       [get(f"os/{n}").json()["checklist_modelo"] for n in (n1, n2, n3, n4)])
checar("a ficha traz os tipos ATIVOS para o operador escolher (o desativado não)", (lambda ms: "instalacao" in ms and "checklist-servico" in ms and "vistoria" not in ms)([m["slug"] for m in get(f"os/{n1}").json()["checklist_modelos"]]))
L1 = post(f"os/{n1}/checklist/link").json()
checar("gerar link sem escolher usa o tipo da OS", L1["modelo"] == "instalacao" and L1["modelo_titulo"] == "Instalação", L1)
A = get("checklist/link/" + L1["token"]).json()
checar("o técnico recebe as perguntas DAQUELE tipo (com a nova, sem a removida)", A["modelo"]["slug"] == "instalacao" and any(c["rotulo"] == "Foto do lacre" for c in A["modelo"]["campos"]) and not any(c["nome"] == "buzina" for c in A["modelo"]["campos"]))
L2 = cli.post(f"/api/os/{n2}/checklist/link?modelo=manutencao", headers=H).json()
checar("o operador pode escolher outro tipo ao gerar o link", L2["modelo"] == "manutencao")
checar("tipo desativado ou inexistente não gera link", cli.post(f"/api/os/{n3}/checklist/link?modelo=vistoria", headers=H).status_code == 422 and cli.post(f"/api/os/{n3}/checklist/link?modelo=xyz", headers=H).status_code == 422)
checar("o histórico da OS diz o tipo do link", any(h["evento"] == "Link do checklist gerado" and h["para"] == "Instalação" for h in get(f"os/{n1}").json()["historico"]))

# responder: vale a obrigatoriedade DAQUELE tipo; e a resposta guarda o retrato das perguntas
cm = A["modelo"]["campos"]
vals = {}
for c in cm:
    if c["tipo"] == "lista": vals[c["nome"]] = c["opcoes"][0]
    elif c["tipo"] in ("texto", "texto_longo"): vals[c["nome"]] = "ok"
    elif c["tipo"] == "numero": vals[c["nome"]] = "10"
obrig = [c["nome"] for c in cm if c["tipo"] in ("foto", "assinatura") and c["obrigatorio"]]
enviar = lambda tk, nomes: cli.post(f"/api/checklist/link/{tk}/resposta", headers=H, data={"valores": json.dumps(vals)}, files=[("arquivos", (f"{x}__{x}.jpg", b"\xff\xd8\xff" + x.encode(), "image/jpeg")) for x in nomes])
checar("a foto nova é obrigatória; a que virou opcional não é", "foto_tras_lateral" not in obrig and nova["nome"] in obrig)
r = enviar(L1["token"], [x for x in obrig if x != nova["nome"]])
checar("sem a foto nova obrigatória, é recusado dizendo qual", r.status_code == 422 and "Foto do lacre: falta." in r.text, r.text[:200])
r = enviar(L1["token"], obrig)
checar("com tudo, grava", r.status_code == 200, r.text[:300])
ck = get(f"os/{n1}").json()["checklists"][0]
checar("a resposta guarda o tipo usado", ck["modelo"] == "instalacao" and ck["modelo_titulo"] == "Instalação")
# o tipo é editado DEPOIS: a resposta antiga continua lida com as perguntas do dia
agora = get("checklist/modelo/instalacao").json()["campos"]
salvar("instalacao", [dict(c, rotulo="KM (texto novo)") if c["nome"] == "km" else c for c in agora if c["rotulo"] != "Chave do veículo entregue?"])
ck2 = get(f"os/{n1}").json()["checklists"][0]
rotulos = [v["rotulo"] for e in ck2["etapas"] for v in e["valores"]]
checar("editar o tipo depois não muda a leitura da resposta já recebida", "KM do painel" in rotulos and "KM (texto novo)" not in rotulos and "Chave do veículo entregue?" in rotulos, rotulos)
checar("link de tipo desativado depois de gerado continua valendo", salvar("manutencao", get("checklist/modelo/manutencao").json()["campos"], titulo="Manutenção", ativo=False).status_code == 200 and get("checklist/link/" + L2["token"]).json()["modelo"]["slug"] == "manutencao")

# o operador preenche: o tipo vem escolhido ou é o da OS
arqs = [("arquivos", (f"{x}__{x}.jpg", b"\xff\xd8\xff", "image/jpeg")) for x in [c["nome"] for c in get("checklist/modelo/checklist-servico").json()["campos"] if c["tipo"] == "foto" and c["obrigatorio"]]]
vp = {c["nome"]: (c["opcoes"][0] if c["tipo"] == "lista" else "10" if c["tipo"] == "numero" else "ok") for c in get("checklist/modelo/checklist-servico").json()["campos"] if c["tipo"] in ("lista", "numero", "texto")}
r = cli.post("/api/checklist/resposta", headers=H, data={"valores": json.dumps(vp), "numero_os": str(n3), "tecnico": "Franck"}, files=arqs)
checar("operador preenchendo sem escolher: vale o tipo da OS (aqui, o padrão)", r.status_code == 200 and get(f"os/{n3}").json()["checklists"][0]["modelo"] == "checklist-servico", r.text[:200])
r = cli.post("/api/checklist/resposta", headers=H, data={"valores": json.dumps(vp), "numero_os": str(n3), "tecnico": "Franck", "modelo": "retirada"}, files=arqs)
checar("operador escolhendo o tipo: vale o escolhido", r.status_code == 200 and get(f"os/{n3}").json()["checklists"][0]["modelo"] == "retirada", r.text[:200])

# reiniciar o serviço não desfaz a edição
con = nucleo.abrir(servico.BANCO); checklist.preparar(con); con.close()
checar("reiniciar não regrava as perguntas editadas", any(c["rotulo"] == "KM (texto novo)" for c in get("checklist/modelo/instalacao").json()["campos"]) and get("checklist/modelo/vistoria?todos=1").json()["titulo"] == "Vistoria prévia")
con = nucleo.abrir(servico.BANCO)
checar("cada alteração de perguntas fica registrada com autor", con.execute("SELECT count(*) FROM evento WHERE tipo LIKE 'CHECKLIST_MODELO_%' AND autor='movizap:Erika'").fetchone()[0] >= 5); con.close()
sem = [(m, p) for m, p in (("GET", "/api/checklist/modelos"), ("POST", "/api/checklist/modelo"), ("POST", "/api/checklist/modelo/instalacao"), ("GET", "/api/checklist/modelo/instalacao")) if cli.request(m, p).status_code != 401]
checar("as rotas das perguntas exigem a chave", not sem, sem)
# ---- tipo novo: em branco ou duplicado de outro; excluir (grade da aba Perguntas, 14/12) ----
r = post("checklist/modelo", {"titulo": "Teste em branco", "em_branco": True})
checar("tipo em branco nasce só com as 4 perguntas do sistema", r.status_code == 200 and sorted(c["nome"] for c in get("checklist/modelo/teste-em-branco").json()["campos"]) == sorted(checklist.FIXOS), r.text[:200])
r = post("checklist/modelo", {"titulo": "Cópia da instalação", "de": "instalacao"})
checar("tipo duplicado nasce com as perguntas do tipo de origem (não as do padrão)", r.status_code == 200 and [c["rotulo"] for c in get("checklist/modelo/copia-da-instalacao").json()["campos"]] == [c["rotulo"] for c in get("checklist/modelo/instalacao").json()["campos"]] and any(c["rotulo"] == "KM (texto novo)" for c in get("checklist/modelo/copia-da-instalacao").json()["campos"]), r.text[:200])
checar("duplicar de um tipo que não existe é recusado", post("checklist/modelo", {"titulo": "Outro", "de": "nao-existe"}).status_code == 422)
it = {m["slug"]: m for m in get("checklist/modelos").json()["itens"]}
checar("a grade traz quando o tipo foi alterado", bool(it["copia-da-instalacao"]["alterado_em"]) and "alterado_em" in it["checklist-servico"])
checar("o padrão não se exclui", post("checklist/modelo/checklist-servico/excluir").status_code == 422)
checar("excluir tira o tipo da grade e das escolhas", post("checklist/modelo/teste-em-branco/excluir").status_code == 200 and "teste-em-branco" not in [m["slug"] for m in get("checklist/modelos").json()["itens"]]
       and get("checklist/modelo/teste-em-branco").status_code == 404 and post("checklist/modelo/teste-em-branco/excluir").status_code == 422 and post("checklist/modelo/teste-em-branco", {"titulo": "X"}).status_code == 422)
nx = nova_os("INSTALAÇÃO DE RASTREADOR")
antes_x = get(f"os/{nx}").json()["checklist_modelo"]
post("checklist/modelo/" + antes_x + "/excluir")
checar("OS de um tipo excluído passa a usar o padrão", antes_x != "checklist-servico" and get(f"os/{nx}").json()["checklist_modelo"] == "checklist-servico", antes_x)
r = post("checklist/modelo", {"titulo": "Teste em branco", "de": "retirada"})
checar("o nome de um tipo excluído pode ser criado de novo", r.status_code == 200 and "teste-em-branco" in [m["slug"] for m in get("checklist/modelos").json()["itens"]] and len(get("checklist/modelo/teste-em-branco").json()["campos"]) > 4, r.text[:200])
con = nucleo.abrir(servico.BANCO); checklist.preparar(con); con.close()
checar("reiniciar não ressuscita tipo excluído", antes_x not in [m["slug"] for m in get("checklist/modelos").json()["itens"]])
checar("a rota de excluir exige a chave", cli.post("/api/checklist/modelo/retirada/excluir").status_code == 401)
post("checklist/modelo/retirada/excluir")
k3 = get(f"os/{n3}").json()["checklists"][0]
checar("checklist já recebido de um tipo excluído continua legível, com o nome do tipo", k3["modelo"] == "retirada" and k3["modelo_titulo"] == "Retirada" and len(json.dumps(k3)) > 400, json.dumps(k3)[:200])
print("\n%d falha(s)" % len(falhas)); sys.exit(1 if falhas else 0)
