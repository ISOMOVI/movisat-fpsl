"""Checklist do técnico por LINK da OS. Banco e pastas temporários; nada de produção.
Uso: ./venv/bin/python tests/teste_checklist_link.py   (sai com 1 se falhar)
"""
import json, os, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix="fpsl_interno_ck_")
open(os.path.join(tmp, "chave"), "w").write("chave-de-teste")
os.environ["FPSL_INTERNO_DADOS"] = os.path.join(tmp, "dados"); os.environ["FPSL_INTERNO_CHAVE_ARQ"] = os.path.join(tmp, "chave")
sys.path.insert(0, os.path.dirname(AQUI))
from fastapi.testclient import TestClient
import app as servico
from fpsl_interno import nucleo
cli = TestClient(servico.app)
H = {"X-Interno-Key": "chave-de-teste", "X-Ponte-Usuario": "Erika"}
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)[:400]) if not cond else ""))
    if not cond: falhas.append(nome)
post = lambda u, j=None: cli.post("/api/" + u, headers=H, json=j or {})
get = lambda u: cli.get("/api/" + u, headers=H)

PROB = get("dominio/problema?ativos=1").json()["itens"][0]["id"]
n = post("os", {"tipo_id": 1784, "problema_id": PROB, "prioridade_id": 382, "produto_codigo": "S-045", "produto_descricao": "INSTALAÇÃO", "cliente_nome": "Pastelaria Velasco",
                "placa": "ABC1D23", "veiculo": "FIAT/STRADA", "cidade": "Campinas", "uf": "SP"}).json()["numero"]

checar("OS sem técnico não gera link (diz o que falta)", (lambda r: r.status_code == 422 and "Agende o técnico" in r.text)(post(f"os/{n}/checklist/link")))
post(f"os/{n}/tecnico", {"nome": "Franck", "tecnico_id": 12, "data_inicial": "2026-12-15T09:00"})
checar("ficha sem link: checklist_link vazio e nenhuma resposta", (lambda f: f["checklist_link"] is None and f["checklists"] == [])(get(f"os/{n}").json()))
r = post(f"os/{n}/checklist/link"); L = r.json()
checar("gerar link devolve token opaco e a validade", r.status_code == 200 and len(L["token"]) >= 30 and L["expira_em"] > nucleo.agora() and L["criado_por"] == "movizap:Erika", L)
checar("o link vale 24 horas (dele, 14/12)", 23.9 * 3600 < (__import__("datetime").datetime.fromisoformat(L["expira_em"]) - __import__("datetime").datetime.fromisoformat(L["criado_em"])).total_seconds() < 24.1 * 3600, (L["criado_em"], L["expira_em"]))
checar("gerar de novo devolve o MESMO link (o operador pega o link)", post(f"os/{n}/checklist/link").json()["token"] == L["token"])
checar("a ficha mostra o link válido", get(f"os/{n}").json()["checklist_link"]["token"] == L["token"])
checar("o histórico da OS registra o link", any(h["evento"] == "Link do checklist gerado" for h in get(f"os/{n}").json()["historico"]))

a = get("checklist/link/" + L["token"])
A = a.json()
checar("abrir o link traz a OS em poucas linhas, o técnico e a validade", a.status_code == 200 and A["os"] == {"numero": n, "servico": "INSTALAÇÃO", "cliente": "Pastelaria Velasco", "cidade": "Campinas/SP", "placa": "ABC1D23", "veiculo": "FIAT/STRADA", "descricao": None}
       and A["tecnico"] == "Franck" and A["agendada_para"] == "2026-12-15T09:00" and A["expira_em"] == L["expira_em"], A)
campos = A["modelo"]["campos"]
checar("o que a OS já sabe NÃO é campo (tipo de serviço, técnico, placa, cliente)", not any(c["nome"] in ("tipo_servico", "tecnico", "placa", "cliente") for c in campos))
checar("etapas: serviço, veículo antes, serviço feito, quem acompanhou e técnico", list(dict.fromkeys(c["etapa"] for c in campos)) == ["O serviço", "O veículo antes", "O serviço feito", "Quem acompanhou", "Técnico"])
checar("quem acompanhou: nome, documento e assinatura; técnico: a assinatura dele", [c["nome"] for c in campos if c["etapa"] in ("Quem acompanhou", "Técnico")] == ["acompanhante_nome", "acompanhante_doc", "assinatura", "assinatura_tecnico"])
checar("abrir marca o link como aberto", get(f"os/{n}").json()["checklist_link"]["aberto_em"])
checar("link que não existe é 404 com a frase única", (lambda r: r.status_code == 404 and r.json()["detail"] == "Este link não vale mais.")(get("checklist/link/naoexiste")))
checar("rota do link exige a chave do serviço", cli.get("/api/checklist/link/" + L["token"]).status_code == 401 and cli.post(f"/api/checklist/link/{L['token']}/resposta", data={"valores": "{}"}).status_code == 401)

vals = {"visita": "Produtiva (Serviço realizado)", "atraso": "Não", "km": "48210", "tensao_desligada": "12,4", "tensao_ligada": "14,1", "lataria": "Ok", "farol_lanterna": "Ok", "setas": "Ok",
        "vidro": "Ok", "alarme": "Ok", "buzina": "Ok", "local_ocultacao": "atrás do painel", "acessorios": ["Bloqueio"], "acompanhante_nome": "Iago Velasco", "acompanhante_doc": "000.000.000-00",
        "tecnico": "Outro Nome", "numero_os": "999"}
obrig = [c["nome"] for c in campos if c["tipo"] in ("foto", "assinatura") and c["obrigatorio"]]
arqs = lambda nomes: [("arquivos", (f"{x}__{x}.jpg", b"\xff\xd8\xff" + x.encode(), "image/jpeg")) for x in nomes]
enviar = lambda token, v, nomes: cli.post(f"/api/checklist/link/{token}/resposta", headers=H, data={"valores": json.dumps(v), "iniciado_em": "2026-12-15T12:05:00+00:00", "latitude": "-22.9", "longitude": "-47.06"}, files=arqs(nomes) or None)
r = enviar(L["token"], vals, [x for x in obrig if x != "assinatura_tecnico"])
checar("pelo link, sem a assinatura do técnico é recusado, dizendo o que falta", r.status_code == 422 and "Assinatura do técnico: falta." in r.text, r.text)
r = enviar(L["token"], vals, [x for x in obrig if x != "assinatura"])
checar("pelo link, sem a assinatura de quem acompanhou é recusado", r.status_code == 422 and "Assinatura de quem acompanhou: falta." in r.text, r.text)
checar("recusa não gasta o link", get("checklist/link/" + L["token"]).status_code == 200)
r = enviar(L["token"], vals, obrig)
checar("enviar pelo link grava a resposta", r.status_code == 200 and r.json()["id"] >= 1, r.text)
rid = r.json()["id"]
checar("depois de enviado o link não vale mais (abrir e enviar: 404)", get("checklist/link/" + L["token"]).status_code == 404 and enviar(L["token"], vals, obrig).status_code == 404)
f = get(f"os/{n}").json()
ck = f["checklists"][0]
checar("a resposta fica ligada à OS e ao técnico DA OS (o que veio no corpo não vale)", ck["id"] == rid and ck["tecnico"] == "Franck" and ck["origem"] == "link" and ck["por"] == "link:Franck" and ck["estado"] == "recebido", ck)
checar("a OS mostra os DADOS do checklist por etapa", [e["titulo"] for e in ck["etapas"]] == ["O serviço", "O veículo antes", "O serviço feito", "Quem acompanhou", "Técnico"]
       and {"rotulo": "Odômetro / KM do veículo", "valor": "48210"} in ck["etapas"][1]["valores"] and {"rotulo": "Acessórios", "valor": "Bloqueio"} in ck["etapas"][2]["valores"], ck["etapas"])
checar("fotos e assinaturas ficam na etapa certa", len(ck["etapas"][1]["fotos"]) == 3 and len(ck["etapas"][2]["fotos"]) == 5 and len(ck["etapas"][3]["assinaturas"]) == 1 and len(ck["etapas"][4]["assinaturas"]) == 1,
       [(len(e["fotos"]), len(e["assinaturas"])) for e in ck["etapas"]])
checar("a foto volta igual pela rota de arquivo", cli.get(f"/api/checklist/arquivo/{ck['etapas'][1]['fotos'][0]['id']}", headers=H).content.startswith(b"\xff\xd8\xff"))
checar("a ficha deixa de mostrar link (já foi usado) e o histórico registra o recebimento", f["checklist_link"] is None and any(h["evento"] == "Checklist recebido" and h["detalhe"] == "pelo link" for h in f["historico"]))
checar("início, envio e localização ficam guardados", ck["iniciado_em"] == "2026-12-15T12:05:00+00:00" and ck["enviado_em"] and ck["latitude"] == -22.9)

checar("devolver pede motivo; devolvido, gera-se OUTRO link", post(f"checklist/resposta/{rid}/estado", {"estado": "devolvido"}).status_code == 422
       and post(f"checklist/resposta/{rid}/estado", {"estado": "devolvido", "motivo": "foto do painel escura"}).status_code == 200 and post(f"os/{n}/checklist/link").json()["token"] != L["token"])
L2 = get(f"os/{n}").json()["checklist_link"]
checar("cancelar o link: deixa de valer e some da ficha", post(f"os/{n}/checklist/link/cancelar").status_code == 200 and get("checklist/link/" + L2["token"]).status_code == 404 and get(f"os/{n}").json()["checklist_link"] is None)
checar("cancelar sem link válido é recusado", post(f"os/{n}/checklist/link/cancelar").status_code == 422)

L3 = post(f"os/{n}/checklist/link").json()
con = nucleo.abrir(servico.BANCO); con.execute("UPDATE checklist_link SET expira_em='2020-01-01T00:00:00+00:00' WHERE token=?", (L3["token"],)); con.commit(); con.close()
checar("link vencido: 404 com a mesma frase, e a ficha não o mostra", get("checklist/link/" + L3["token"]).json()["detail"] == "Este link não vale mais." and get(f"os/{n}").json()["checklist_link"] is None)

# o operador preenche (com as fotos que recebeu): as assinaturas deixam de ser obrigatórias
sem_ass = [x for x in obrig if not x.startswith("assinatura")]
r = cli.post("/api/checklist/resposta", headers=H, data={"valores": json.dumps(vals), "numero_os": str(n), "tecnico": "Franck"}, files=arqs(sem_ass))
checar("preenchido pelo operador: entra sem as assinaturas e guarda quem preencheu", r.status_code == 200 and (lambda c: c["origem"] == "operador" and c["por"] == "movizap:Erika")(get(f"os/{n}").json()["checklists"][0]), r.text)
r = cli.post("/api/checklist/resposta", headers=H, data={"valores": json.dumps(vals), "numero_os": str(n), "tecnico": "Franck"}, files=arqs(sem_ass[:-1]))
checar("preenchido pelo operador: foto obrigatória continua obrigatória", r.status_code == 422, r.text)

# ── 16/12: link novo sobre o mesmo atendimento REABRE a resposta já enviada ──
# 🔵 Dele: "o operador pode clicar em gerar link sobre o mesmo atendimento e daí pode (então ela fica aberta, só o link que expira mesmo)".
n2 = post("os", {"tipo_id": 1784, "problema_id": PROB, "prioridade_id": 382, "produto_codigo": "S-045", "produto_descricao": "INSTALAÇÃO", "cliente_nome": "Pastelaria Velasco",
                 "placa": "ABC1D23", "veiculo": "FIAT/STRADA", "cidade": "Campinas", "uf": "SP"}).json()["numero"]
post(f"os/{n2}/tecnico", {"nome": "Franck", "tecnico_id": 12, "data_inicial": "2026-12-15T09:00"})
L2 = post(f"os/{n2}/checklist/link").json()
checar("link de OS sem resposta abre em branco (sem anterior)", get("checklist/link/" + L2["token"]).json().get("anterior") is None)
rid2 = enviar(L2["token"], vals, obrig).json()["id"]
L3 = post(f"os/{n2}/checklist/link").json()
checar("depois de enviado, o operador gera link novo sobre o mesmo atendimento", L3["token"] != L2["token"])
A3 = get("checklist/link/" + L3["token"]).json()
checar("o link novo traz a resposta já enviada: valores e quantos arquivos há em cada campo",
       (A3.get("anterior") or {}).get("id") == rid2 and A3["anterior"]["valores"]["km"] == "48210" and all(A3["anterior"]["arquivos"].get(x) == 1 for x in obrig), A3.get("anterior"))
v2 = dict(vals, km="50000")
r = enviar(L3["token"], v2, [])
checar("corrigir sem reenviar foto nem assinatura vale: o que não foi mexido continua", r.status_code == 200 and r.json()["id"] == rid2, r.text)
D = get(f"os/{n2}").json()["checklists"]
checar("a OS continua com UMA resposta, a mesma, com o valor corrigido", len(D) == 1 and D[0]["id"] == rid2 and "50000" in json.dumps(D[0]) and "48210" not in json.dumps(D[0]), [x["id"] for x in D])
R2 = get(f"checklist/resposta/{rid2}").json()
checar("os arquivos de antes continuam na resposta", len(R2["arquivos"]) == len(obrig), R2["arquivos"])
checar("a versão anterior fica guardada (nada se perde)", R2.get("versoes") == 1 and R2["resposta"]["edicoes"] == 1 and R2["resposta"]["editado_em"], R2.get("versoes"))
checar("o histórico da OS registra a correção", any(h["evento"] == "Checklist corrigido" for h in get(f"os/{n2}").json()["historico"]))
checar("o link da correção morre ao enviar, como o primeiro", get("checklist/link/" + L3["token"]).status_code == 404)
L4 = post(f"os/{n2}/checklist/link").json()
foto = [x for x in obrig if x not in ("assinatura", "assinatura_tecnico")][0]
r = enviar(L4["token"], dict(v2, km="50001"), [foto])
arq = get(f"checklist/resposta/{rid2}").json()["arquivos"]
checar("foto reenviada SUBSTITUI a daquele campo; as dos outros campos ficam", r.status_code == 200 and len(arq) == len(obrig) and sum(1 for a in arq if a["campo"] == foto) == 1, arq)
L5 = post(f"os/{n2}/checklist/link").json()
r = enviar(L5["token"], dict(v2, visita="opção que não existe"), [])
checar("correção inválida é recusada, não muda a resposta e não gasta o link", r.status_code == 422 and "50001" in json.dumps(get(f"os/{n2}").json()["checklists"][0])
       and get("checklist/link/" + L5["token"]).status_code == 200 and get(f"checklist/resposta/{rid2}").json()["versoes"] == 2, r.text)
post(f"os/{n}/excluir", {"motivo": "teste"})
checar("OS excluída não gera link", post(f"os/{n}/checklist/link").status_code == 422)
print("\n%d falha(s)" % len(falhas)); sys.exit(1 if falhas else 0)
