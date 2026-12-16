"""A guia "Gerar do termo" (a Operações por dentro do FPSL interno), de ponta a ponta, com termo real de fixture.
Banco temporário. As bases de apoio são clonadas do FPSL atual SÓ PARA LEITURA (precisa rodar na VPS).
Uso: ./venv/bin/python tests/teste_gerar_do_termo.py   (sai com 1 se falhar)
"""
import json, os, runpy, shutil, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI)
tmp = tempfile.mkdtemp(prefix="fpsl_interno_termo_")
open(os.path.join(tmp, "chave"), "w").write("chave-de-teste")
os.environ["FPSL_INTERNO_DADOS"] = os.path.join(tmp, "dados"); os.environ["FPSL_INTERNO_CHAVE_ARQ"] = os.path.join(tmp, "chave")
sys.path.insert(0, RAIZ)
from fastapi.testclient import TestClient
import app as servico
from fpsl_interno import nucleo
runpy.run_path(os.path.join(RAIZ, "deploy", "clonar_bases.py"), run_name="__main__")
cli = TestClient(servico.app)
H = {"X-Interno-Key": "chave-de-teste", "X-Ponte-Usuario": "Teste%20da%20Silva"}
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)[:600]) if not cond else ""))
    if not cond: falhas.append(nome)
post = lambda u, j=None: cli.post("/api/operacoes/" + u, headers=H, json=j or {})
get = lambda u: cli.get("/api/operacoes/" + u, headers=H)

perfis = get("perfis").json()
checar("perfis: os mesmos do FPSL atual, com o interruptor da WESO desligado", len(perfis["perfis"]) >= 12 and perfis["escrita_weso"] is False and perfis["perfis"][0]["id"] == "contrato_novo", [p["id"] for p in perfis["perfis"]])

pdf = open(os.path.join(AQUI, "fixtures", "pdf", "Contrato_8966.pdf"), "rb").read()
r = cli.post("/api/operacoes/extrair?perfil=contrato_novo", headers=H, files={"arquivo": ("Contrato_8966.pdf", pdf, "application/pdf")})
checar("etapa 1: lê o termo 8966", r.status_code == 200 and str(r.json().get("termo")) == "8966", r.text[:400])
L = r.json(); lote = L["lote"]
checar("etapa 1: veículos, itens do contrato e documento", L["resumo"]["veiculos"] == 2 and len(L["itens_contrato"]) >= 3 and L["documento_no_termo"], (L["resumo"], len(L["itens_contrato"])))
checar("etapa 1: perfil errado para o documento é recusado", cli.post("/api/operacoes/extrair?perfil=venda", headers=H, files={"arquivo": ("t.pdf", pdf, "application/pdf")}).status_code == 400)

c = get("cliente?documento=" + L["documento"]).json()
checar("etapa 2: cliente achado na base interna pelo documento", c["situacao"] == "ok" and c["interno"]["id"], c)
checar("etapa 2: documento desconhecido não inventa cliente", get("cliente?documento=00000000000191").json()["situacao"] == "sem_cadastro")
checar("etapa 2: busca por nome", len(get("clientes/buscar?q=" + c["interno"]["nome"][:6]).json()["clientes"]) >= 1)
cid = c["interno"]["id"]

sit = []
for it in L["itens"]:
    r = post("placas/uma", {"perfil": "contrato_novo", "documento": L["documento"], "termo": L["termo"], "lote": lote, "placa": it["placa"], "veiculo": it["veiculo"]})
    sit.append((r.status_code, r.json().get("situacao"), r.json().get("weso")))
checar("etapa 3: as placas nascem na base interna, WESO desligada", all(s == (200, "criado", "desligada") for s in sit), sit)
r = post("placas/uma", {"perfil": "contrato_novo", "documento": L["documento"], "termo": L["termo"], "lote": lote, "placa": L["itens"][0]["placa"]})
checar("etapa 3: repetir não duplica (já existia)", r.json()["situacao"] == "ja_existia")
checar("etapa 3: perfil que só confere não cria placa", post("placas/uma", {"perfil": "rescisao", "documento": L["documento"], "placa": "ZZZ9Z99"}).json()["situacao"] == "nao_encontrada")

serv = perfis["perfis"][0]["servicos"]
pedido = {"perfil": "contrato_novo", "cliente_id": cid, "lote": lote, "termo": str(L["termo"]), "produto_servico_id": serv[0]["id"] if serv else 0,
          "placas": [{"placa": i["placa_gravada"], "veiculo": i["veiculo"]} for i in L["itens"]], "itens": L["itens_contrato"]}
a = post("alocacao", pedido)
checar("etapa 4 (nova): devolve as placas e os itens com a marcação pela quantidade", a.status_code == 200 and len(a.json()["placas"]) == 2 and a.json()["itens"], a.text[:600])
A = a.json()
print("   itens por placa:", [(i["descricao"], i["quantidade_do_termo"], i["esperado"], i["marcadas"]) for i in A["itens"]])
print("   fora das placas:", [(f["descricao"], f["destino"]) for f in A["fora"]], "· pendentes:", A["pendentes"])
parcial = [i for i in A["itens"] if not i["todas"] and i["esperado"] < len(A["placas"])]
checar("8966: há item com quantidade menor que as placas, marcado nas primeiras", bool(parcial) and all(i["marcadas"] == i["elegiveis"][:i["esperado"]] for i in parcial), A["itens"])

p0 = post("os/previa", pedido).json()
checar("item do termo sem vínculo trava a geração e aparece como pendente (o 8966 traz 'Insatalação', com erro de grafia)", p0["pode_gerar"] is False and p0["pendentes"] == ["Insatalação Bloqueio Veicular"], p0["pendentes"])
checar("gerar com item pendente é recusado (422)", post("os/gerar", {**pedido, "confirmar": True}).status_code == 422)
_c = nucleo.abrir(servico.BANCO)          # o vínculo que falta, só no banco do teste (em produção nasce na tela de Vínculos)
_v = _c.execute("SELECT harmonit_id, harmonit_tipo, harmonit_descricao FROM vinculo_item WHERE nome_contrato LIKE 'INSTALACAO%BLOQUEIO%' AND harmonit_id IS NOT NULL LIMIT 1").fetchone() or \
     _c.execute("SELECT harmonit_id, harmonit_tipo, harmonit_descricao FROM vinculo_item WHERE harmonit_tipo='servico' AND harmonit_id IS NOT NULL LIMIT 1").fetchone()
_c.execute("INSERT INTO vinculo_item (nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, oculto, nas_duas, clonado_em) VALUES ('INSATALACAO BLOQUEIO VEICULAR',?,?,?,0,0,'teste')", _v); _c.commit(); _c.close()
p = post("os/previa", pedido)
checar("etapa 5: prévia sem escrever", p.status_code == 200 and p.json()["operacoes"], p.text[:600])
P = p.json()
print("   prévia:", [(o.get("rotulo"), o.get("placa"), o.get("tipo"), o.get("problema"), len(o["materiais"])) for o in P["operacoes"]], "· pode gerar:", P["pode_gerar"], "· pendentes:", P["pendentes"])
checar("prévia não criou OS", cli.get("/api/os", headers=H).json()["total"] == 0)
if parcial:
    i0 = parcial[0]
    outra = [x for x in i0["elegiveis"] if x not in i0["marcadas"]][:i0["esperado"]]
    op_de = lambda resp, placa: [o for o in resp["operacoes"] if o.get("placa") == placa and not o.get("eh_financeira")][0]
    tem = lambda o: any(i0["descricao"].upper()[:8] in (m.get("descricao") or "").upper() for m in o["materiais"])
    pl0, pl1 = A["placas"][i0["marcadas"][0]]["placa"], A["placas"][outra[0]]["placa"]
    checar("padrão: o item está na 1ª placa e não na outra", tem(op_de(P, pl0)) and not tem(op_de(P, pl1)), [m.get("descricao") for m in op_de(P, pl0)["materiais"]])
    P2 = post("os/previa", {**pedido, "alocacao": {str(i0["indice"]): outra}}).json()
    checar("ajuste à mão: o item muda de placa na prévia", tem(op_de(P2, pl1)) and not tem(op_de(P2, pl0)))
    r = post("os/previa", {**pedido, "alocacao": {str(i0["indice"]): []}})
    checar("conta que não bate é recusada, dizendo o item", r.status_code == 422 and "conta bater" in r.text, r.text[:300])
    pedido_final = {**pedido, "alocacao": {str(i0["indice"]): outra}}
else:
    pedido_final = pedido

checar("gerar sem confirmar é recusado", post("os/gerar", pedido_final).status_code == 400)
if P["pode_gerar"]:
    g = post("os/gerar", {**pedido_final, "confirmar": True})
    checar("gerar grava as OS", g.status_code == 200 and g.json()["com_erro"] == 0 and g.json()["total"] == len(P["operacoes"]), g.text[:800])
    G = g.json()
    nums = [x["numero_ordem"] for x in G["criadas"] if x.get("ok")]
    checar("numeração segue a do Harmonit (17237 em diante)", nums and min(nums) == 17237, nums)
    f = cli.get(f"/api/os/{nums[0]}", headers=H).json()
    checar("a OS nasce com cliente, placa, itens com código, termo e solução técnica", f["os"]["cliente_codigo"] and f["os"]["placa"] and f["itens"] and f["os"]["termo"] == 8966 and all(i["codigo"] for i in f["itens"]), f["os"])
    print("   OS", nums[0], "·", f["os"]["tipo"], "·", f["os"]["problema"], "·", f["os"]["situacao"], "·", [(i["codigo"], i["descricao"], i["comodato"], i["cobrar"]) for i in f["itens"]])
    sem_par = [i["codigo"] for n in nums for i in cli.get(f"/api/os/{n}", headers=H).json()["itens"] if i["codigo"].startswith("H")]
    print("   itens sem par no catálogo (código H<id>):", sorted(set(sem_par)))
    if parcial:
        por_placa = {cli.get(f"/api/os/{n}", headers=H).json()["os"]["placa"]: [i["descricao"] for i in cli.get(f"/api/os/{n}", headers=H).json()["itens"]] for n in nums}
        checar("o ajuste à mão valeu na OS gravada", any(i0["descricao"].upper()[:8] in d.upper() for d in por_placa.get(pl1, [])) and not any(i0["descricao"].upper()[:8] in d.upper() for d in por_placa.get(pl0, [])), por_placa)
    checar("gerar de novo a mesma rodada é recusado (409)", post("os/gerar", {**pedido_final, "confirmar": True}).status_code == 409)
    r = post("os/gerar", {**pedido_final, "confirmar": True, "lote": "outra-rodada"})
    checar("o mesmo termo noutra rodada trava (409) até confirmar o duplicado", r.status_code == 409 and "já gerou" in r.text, r.text[:300])
    checar("a prévia avisa do termo já gerado", post("os/previa", {**pedido_final, "lote": "outra-rodada"}).json()["ja_gerado"]["trava"] is True)
else:
    checar("termo 8966 pode gerar (sem item pendente de vínculo)", False, P["pendentes"])

# os outros termos de fixture: a leitura e a prévia não quebram
for nome in sorted(os.listdir(os.path.join(AQUI, "fixtures", "pdf"))):
    dados = open(os.path.join(AQUI, "fixtures", "pdf", nome), "rb").read(); lido = None
    for perfil in ("contrato_novo", "aditivo", "rescisao", "substituicao", "upgrade", "transf_novo"):
        if perfil not in [p["id"] for p in perfis["perfis"]]: continue
        r = cli.post(f"/api/operacoes/extrair?perfil={perfil}", headers=H, files={"arquivo": (nome, dados, "application/pdf")})
        if r.status_code == 200 and r.json().get("itens"): lido = (perfil, r.json()); break
    if not lido: print("   ", nome, "· não lido por nenhum dos perfis testados"); continue
    perfil, j = lido
    cl = get("cliente?documento=" + j["documento"]).json() if j.get("documento") else {"situacao": "sem documento"}
    print("   ", nome, "·", perfil, "· veículos", j["resumo"]["veiculos"], "· itens", len(j["itens_contrato"]), "· cliente:", cl["situacao"])
print("\n%d falha(s)" % len(falhas)); sys.exit(1 if falhas else 0)
