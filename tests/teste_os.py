"""Testes HTTP da Ordem de Serviço (versão 2). Banco e pastas temporários; nada de produção.
Uso: ./venv/bin/python tests/teste_os.py   (sai com 1 se falhar)
"""
import os, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix="fpsl_interno_os_")
open(os.path.join(tmp, "chave"), "w").write("chave-de-teste")
os.environ["FPSL_INTERNO_DADOS"] = os.path.join(tmp, "dados"); os.environ["FPSL_INTERNO_CHAVE_ARQ"] = os.path.join(tmp, "chave")
sys.path.insert(0, os.path.dirname(AQUI))
from fastapi.testclient import TestClient
import app as servico
from fpsl_interno import nucleo, ordem
cli = TestClient(servico.app)
H = {"X-Interno-Key": "chave-de-teste", "X-Ponte-Usuario": "Teste%20da%20Silva"}
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)[:400]) if not cond else ""))
    if not cond: falhas.append(nome)
post = lambda u, j=None: cli.post("/api/" + u, headers=H, json=j or {})
get = lambda u: cli.get("/api/" + u, headers=H)

# ids reais dos cadastros (semente do Harmonit)
TIPO_OS, TIPO_INATIVO, PRIO_NORMAL, PRIO_URGENTE = 1784, 1, 382, 384
PROB = [p for p in get("dominio/problema?ativos=1").json()["itens"]][0]["id"]
SIT = get("dominio/situacao").json()["itens"]
BASE = {"tipo_id": TIPO_OS, "problema_id": PROB, "prioridade_id": PRIO_NORMAL, "produto_codigo": "S-001", "produto_descricao": "INSTALAÇÃO",
        "cliente_nome": "Pastelaria Velasco", "cliente_codigo": "30652", "cliente_chave": "00000000000191", "placa": "abc1d23", "veiculo": "FIAT/STRADA",
        "contato_nome": "Iago", "contato_celular": "+5518999990000", "contato_email": "teste@exemplo.test", "cidade": "Campinas", "uf": "sp",
        "descricao": "Instalação: ABC1D23 | TERMO 8990"}

# ---- criar ----
r = post("os", BASE)
checar("criar devolve o número, e a numeração segue a do Harmonit (17237)", r.status_code == 200 and r.json()["numero"] == ordem.NUMERO_BASE_PADRAO + 1, r.text)
n = r.json()["numero"]
f = get(f"os/{n}").json()
o = f["os"]
checar("nasce Nova, com tipo/problema/prioridade pelo nome do cadastro", o["status"] == "Nova" and o["status_codigo"] == 2 and o["tipo"] == "Ordem de Serviço" and o["prioridade"] == "Normal", o)
checar("placa e UF em maiúsculas; contato gravado na OS", o["placa"] == "ABC1D23" and o["uf"] == "SP" and o["contato_celular"] == "+5518999990000")
prio = {p["id"]: p for p in get("dominio/prioridade").json()["itens"]}
from datetime import datetime, timedelta
esperada = datetime.fromisoformat(o["solicitado_em"]) + timedelta(minutes=prio[PRIO_NORMAL]["sla_min"])
checar("previsão de entrega = abertura + SLA da prioridade", datetime.fromisoformat(o["previsao_entrega"]) == esperada, (o["previsao_entrega"], esperada))
checar("autor é quem veio pela ponte e o histórico registra a criação", o["solicitado_por"] == "movizap:Teste da Silva" and f["historico"][-1]["evento"] == "OS criada")
for falta in ("tipo_id", "problema_id", "prioridade_id", "produto_codigo", "cliente_nome"):
    r = post("os", {k: v for k, v in BASE.items() if k != falta})
    checar(f"criar sem {falta} é recusado (422)", r.status_code == 422 and "Falta preencher" in r.text, r.text)
checar("tipo inativo é recusado ao criar", post("os", {**BASE, "tipo_id": TIPO_INATIVO}).status_code == 422)
checar("tipo que não existe é recusado", post("os", {**BASE, "tipo_id": 999999}).status_code == 422)
checar("OS que não existe é 404", get("os/1").status_code == 404)

# ---- salvar ----
r = post(f"os/{n}/salvar", {"situacao_id": SIT[0]["id"], "prioridade_id": PRIO_URGENTE, "observacao_interna": "só interno", "bairro": "Centro"})
checar("salvar devolve os campos alterados", r.status_code == 200 and set(r.json()["alterados"]) == {"Situação", "Prioridade", "Observação interna", "Bairro"}, r.text)
f = get(f"os/{n}").json()
checar("situação muda sem mexer no status", f["os"]["situacao"] == SIT[0]["descricao"] and f["os"]["status"] == "Nova")
checar("trocar a prioridade recalcula a previsão", datetime.fromisoformat(f["os"]["previsao_entrega"]) == datetime.fromisoformat(o["solicitado_em"]) + timedelta(minutes=prio[PRIO_URGENTE]["sla_min"]))
checar("o histórico guarda de → para pelo nome", any(h["evento"] == "Prioridade" and h["de"] == "Normal" and h["para"] == "Urgente" for h in f["historico"]), f["historico"][:4])
checar("salvar sem mudança não registra nada", post(f"os/{n}/salvar", {"bairro": "Centro"}).json()["alterados"] == [])
checar("salvar apagando o cliente é recusado", post(f"os/{n}/salvar", {"cliente_nome": " "}).status_code == 422)
checar("descrição acima de 3000 é recusada", post(f"os/{n}/salvar", {"descricao": "x" * 3001}).status_code == 422)

# ---- itens: Comodato e Cobrar são flags ----
i1 = post(f"os/{n}/item", {"codigo": "P-010", "descricao": "XT40 - RASTREADOR", "valor_cent": 110000, "comodato": True}).json()["id"]
i2 = post(f"os/{n}/item", {"codigo": "S-001", "descricao": "INSTALAÇÃO", "tipo": "servico", "valor_cent": 20000, "quantidade": 2, "cobrar": True}).json()["id"]
f = get(f"os/{n}").json()
checar("totais: tudo e só o que tem a flag Cobrar", f["total_cent"] == 150000 and f["total_cobrar_cent"] == 40000, (f["total_cent"], f["total_cobrar_cent"]))
checar("as duas flags podem estar marcadas juntas (como no Harmonit)", post(f"os/{n}/item/{i1}", {"cobrar": True}).status_code == 200 and get(f"os/{n}").json()["total_cobrar_cent"] == 150000)
post(f"os/{n}/item/{i1}", {"cobrar": False})
checar("mudar flag registra no histórico", any(h["evento"] == "Item alterado" and "Cobrar" in (h["detalhe"] or "") for h in get(f"os/{n}").json()["historico"]))
checar("item sem código é recusado", post(f"os/{n}/item", {"descricao": "x"}).status_code == 422)
checar("quantidade zero é recusada", post(f"os/{n}/item/{i2}", {"quantidade": 0}).status_code == 422)
checar("tirar item não apaga: some da ficha e fica no histórico", post(f"os/{n}/item/{i2}/tirar").status_code == 200 and len(get(f"os/{n}").json()["itens"]) == 1 and any(h["evento"] == "Item tirado" for h in get(f"os/{n}").json()["historico"]))
checar("tirar item de outra OS é recusado", post(f"os/{n}/item/999/tirar").status_code == 422)

# ---- técnicos ----
t1 = post(f"os/{n}/tecnico", {"nome": "Franck", "tecnico_id": 12, "data_inicial": "2026-12-15T09:00"}).json()["id"]
f = get(f"os/{n}").json()
checar("agendar técnico: OS vira Agendado e o primeiro é o responsável", f["os"]["status"] == "Agendado" and f["tecnicos"][0]["responsavel"] == 1 and f["tecnicos"][0]["status"] == "Agendado", f["tecnicos"])
checar("agendar sem técnico é recusado", post(f"os/{n}/tecnico", {"nome": ""}).status_code == 422)
checar("data inválida é recusada", post(f"os/{n}/tecnico", {"nome": "X", "data_inicial": "amanhã"}).status_code == 422)
checar("reagendar muda a data e o status para Reagendado", post(f"os/{n}/tecnico/{t1}/reagendar", {"data_inicial": "2026-12-16T10:00"}).status_code == 200 and get(f"os/{n}").json()["os"]["status"] == "Reagendado")
checar("status de técnico: só os que a lista marca como de técnico", post(f"os/{n}/tecnico/{t1}/status", {"status_codigo": 5}).status_code == 200 and post(f"os/{n}/tecnico/{t1}/status", {"status_codigo": 4}).status_code == 422)
checar("finalizar o técnico não finaliza a OS", post(f"os/{n}/tecnico/{t1}/finalizar").status_code == 200 and (lambda x: x["os"]["status"] == "Finalização do Técnico" and x["tecnicos"][0]["finalizado"] == 1 and x["os"]["fechado_em"] is None)(get(f"os/{n}").json()))
checar("gesto de técnico desconhecido é 404", post(f"os/{n}/tecnico/{t1}/voar").status_code == 404)

# ---- equipamentos (oficina) ----
e1 = post(f"os/{n}/equipamento", {"id_aparelho": "356354871998424"}).json()["id"]
f = get(f"os/{n}").json()
checar("equipamento herda placa e veículo da OS e nasce 'a instalar'", f["equipamentos"][0]["placa"] == "ABC1D23" and f["equipamentos"][0]["status"] == "a instalar", f["equipamentos"])
checar("trocar: o antigo fica 'trocado' e entra o novo", post(f"os/{n}/equipamento/{e1}/trocar", {"id_aparelho": "999"}).status_code == 200 and [e["status"] for e in get(f"os/{n}").json()["equipamentos"]] == ["trocado", "a instalar"])
checar("equipamento sem id é recusado", post(f"os/{n}/equipamento", {"id_aparelho": " "}).status_code == 422)

# ---- anexos ----
r = cli.post(f"/api/os/{n}/anexo", headers=H, data={"tipo": "Fotos"}, files={"arquivo": ("../../foto 1.jpg", b"\xff\xd8\xffconteudo", "image/jpeg")})
checar("anexo entra e o nome não carrega caminho", r.status_code == 200 and get(f"os/{n}").json()["anexos"][0]["nome"] == "foto 1.jpg", r.text)
a = cli.get(f"/api/os/{n}/anexo/{r.json()['id']}", headers=H)
checar("anexo volta igual", a.status_code == 200 and a.content == b"\xff\xd8\xffconteudo")
checar("tipo de anexo desconhecido é recusado", cli.post(f"/api/os/{n}/anexo", headers=H, data={"tipo": "Planilha"}, files={"arquivo": ("a.txt", b"x", "text/plain")}).status_code == 422)
import glob
fora = [p for p in glob.glob(os.path.join(tmp, "**", "*"), recursive=True) if os.path.isfile(p) and "anexos_os" not in p and p.endswith(("jpg", "txt"))]
checar("anexo recusado não deixa arquivo; nenhum escreve fora da pasta", not fora and len(glob.glob(os.path.join(tmp, "dados", "anexos_os", str(n), "*"))) == 1, fora)

# ---- finalizar · reabrir · excluir ----
checar("finalizar sem solução técnica é recusado", post(f"os/{n}/finalizar").status_code == 422)
checar("finalizar com a solução", post(f"os/{n}/finalizar", {"solucao": "Instalado e testado."}).status_code == 200)
f = get(f"os/{n}").json()
checar("finalizada: status Finalizado, data e autor do fechamento, prazo 'finalizada'", f["os"]["status"] == "Finalizado" and f["os"]["fechado_em"] and f["os"]["fechado_por"] == "movizap:Teste da Silva" and f["os"]["prazo"] == "finalizada")
for nome, chamada in (("salvar", lambda: post(f"os/{n}/salvar", {"bairro": "Outro"})), ("item", lambda: post(f"os/{n}/item", {"codigo": "X", "descricao": "x"})),
                      ("flag do item", lambda: post(f"os/{n}/item/{i1}", {"cobrar": True})), ("técnico", lambda: post(f"os/{n}/tecnico", {"nome": "Outro"})),
                      ("equipamento", lambda: post(f"os/{n}/equipamento", {"id_aparelho": "1"})), ("finalizar de novo", lambda: post(f"os/{n}/finalizar", {"solucao": "x"}))):
    r = chamada(); checar(f"depois de finalizada não dá para alterar: {nome} (422)", r.status_code == 422, r.text)
checar("anexo entra mesmo com a OS finalizada (a OS assinada)", cli.post(f"/api/os/{n}/anexo", headers=H, data={"tipo": "Ordem de Serviço finalizada"}, files={"arquivo": ("os.pdf", b"%PDF-1", "application/pdf")}).status_code == 200)
checar("registrar o envio ao cliente vale na finalizada", post(f"os/{n}/enviada", {"por_onde": "WhatsApp", "destino": "+5518999990000"}).status_code == 200 and get(f"os/{n}").json()["os"]["enviada_em"])
checar("reabrir sem motivo é recusado", post(f"os/{n}/reabrir").status_code == 422)
checar("reabrir: status Cancelamento da Conclusão, sem data de fechamento, e volta a aceitar alteração",
       post(f"os/{n}/reabrir", {"motivo": "faltou o chip"}).status_code == 200 and (lambda x: x["status"] == "Cancelamento da Conclusão" and x["fechado_em"] is None)(get(f"os/{n}").json()["os"]) and post(f"os/{n}/salvar", {"bairro": "Outro"}).status_code == 200)
checar("reabrir OS que não está finalizada é recusado", post(f"os/{n}/reabrir", {"motivo": "x"}).status_code == 422)
n2 = post("os", {**BASE, "cliente_nome": "Outro Cliente SA", "cliente_codigo": "777", "placa": "DEF4G56", "produto_codigo": "S-002", "produto_descricao": "MANUTENÇÃO", "cidade": "Bauru"}).json()["numero"]
checar("segunda OS recebe o número seguinte", n2 == n + 1)
checar("excluir sem motivo é recusado", post(f"os/{n2}/excluir").status_code == 422)

# ---- lista, filtros, prazo, visões ----
L = lambda q="": get("os?" + q).json()
hoje = datetime.now(ordem.FUSO).date().isoformat(); ontem = (datetime.now(ordem.FUSO).date() - timedelta(days=1)).isoformat()
checar("lista traz as duas, a mais nova primeiro, com as colunas da grade", [x["numero"] for x in L()["itens"]] == [n2, n] and {"cliente_codigo", "cliente_nome", "descricao", "responsavel", "tipo", "situacao", "status", "prazo", "origem"} <= set(L()["itens"][0]))
checar("responsável é o técnico responsável da OS", [x for x in L()["itens"] if x["numero"] == n][0]["responsavel"] == "Franck")
checar("filtro DATA de abertura: hoje acha, ontem não", L(f"abertura_de={hoje}&abertura_ate={hoje}")["total"] == 2 and L(f"abertura_de={ontem}&abertura_ate={ontem}")["total"] == 0)
checar("filtro DATA de fechamento: nenhuma fechada agora (a 1ª foi reaberta)", L(f"fechamento_de={hoje}")["total"] == 0)
post(f"os/{n}/finalizar", {"solucao": "ok"})
checar("fechamento de hoje acha a finalizada", [x["numero"] for x in L(f"fechamento_de={hoje}&fechamento_ate={hoje}")["itens"]] == [n])
casos = {"cliente=velasco": [n], "cliente_codigo=777": [n2], "contato=iag": [n2, n], f"numero={n2}": [n2], "placa=def-4g56": [n2], "cidade=bauru": [n2], "uf=sp": [n2, n],
         "produto=manuten": [n2], "material=xt40": [n], "tecnico=franck": [n], "status_tecnico=10": [n], "agendamento_de=2026-12-16&agendamento_ate=2026-12-16": [n],
         "agendamento_de=2026-12-17": [], "placa_oficina=abc1d23": [n], f"tipo_id={TIPO_OS}": [n2, n], "status_codigo=4": [n], f"prioridade_id={PRIO_URGENTE}": [n], f"situacao_id={SIT[0]['id']}": [n]}
for q, esperado in casos.items():
    checar(f"filtro {q}", [x["numero"] for x in L(q)["itens"]] == esperado, [x["numero"] for x in L(q)["itens"]])
checar("filtro com data inválida é recusado (422)", get("os?abertura_de=ontem").status_code == 422)
c = L()["contagem"]
checar("contagem: todas, no prazo, em atraso, finalizadas", (c["todas"], c["no_prazo"], c["em_atraso"], c["finalizadas"]) == (2, 1, 0, 1), c)
con = nucleo.abrir(servico.BANCO); con.execute("UPDATE os SET previsao_entrega='2020-01-01T00:00:00+00:00' WHERE numero=?", (n2,)); con.commit(); con.close()
checar("previsão vencida vira 'em atraso' no seletor e na linha", L("prazo=em_atraso")["itens"][0]["numero"] == n2 and L("prazo=em_atraso")["itens"][0]["prazo"] == "em_atraso" and L("prazo=no_prazo")["total"] == 0)
checar("seletor Finalizadas", [x["numero"] for x in L("prazo=finalizadas")["itens"]] == [n])
checar("relatório: a lista com os itens de cada OS, separando Serviços e Produtos", [x for x in L("com_itens=1")["itens"] if x["numero"] == n][0]["itens"][0]["tipo"] == "Produtos")
V = lambda q: get("os/visao/" + q).json()["itens"]
checar("visão por produto/serviço", {(x["codigo"], x["quantidade"]) for x in V("produto")} == {("S-001", 1), ("S-002", 1)}, V("produto"))
checar("visão por material/serviço soma quantidade e valor", V("material")[0]["codigo"] == "P-010" and V("material")[0]["valor_total_cent"] == 110000, V("material"))
checar("visão por técnico", V("tecnico")[0]["descricao"] == "Franck" and V("tecnico")[0]["quantidade"] == 1)
checar("visão por hora traz o técnico e o total de minutos", V("hora")[0]["tecnico"] == "Franck" and V("hora")[0]["total_min"] is not None, V("hora"))
checar("visão respeita o filtro", V("produto?cliente_codigo=777") == [{"codigo": "S-002", "descricao": "MANUTENÇÃO", "quantidade": 1}])
checar("visão desconhecida é 422", get("os/visao/qualquer").status_code == 422)
checar("excluir: a OS fica, com status Excluído, e some da lista padrão", post(f"os/{n2}/excluir", {"motivo": "aberta por engano"}).status_code == 200 and get(f"os/{n2}").json()["os"]["status"] == "Excluído" and [x["numero"] for x in L()["itens"]] == [n] and [x["numero"] for x in L("status_codigo=18")["itens"]] == [n2])
checar("OS excluída não se altera", post(f"os/{n2}/salvar", {"bairro": "x"}).status_code == 422)
checar("hub: OS por técnico", get("os/por-tecnico").json()["itens"][0]["tecnico"] == "Franck")

# ---- bases de apoio ----
con = nucleo.abrir(servico.BANCO)
con.execute("INSERT INTO cliente_cadastro (codigo, harmonit_id, nome, doc, ativo, cidade, uf, telefone, clonado_em) VALUES ('30652', 1, 'PASTELARIA VELASCO LTDA', '00000000000191', 1, 'Campinas', 'SP', '+5518999990000', 'x')")
con.execute("INSERT INTO produto (codigo, nome, tipo, unidade, preco_cent, harmonit_id, harmonit_tipo, ativo, clonado_em) VALUES ('S-001', 'INSTALAÇÃO', 'servico', 'un', 20000, 100003, 'servico', 1, 'x')")
con.execute("INSERT INTO tecnico VALUES (12, 'Franck', NULL, 1, 'x')"); con.execute("INSERT INTO tecnico VALUES (13, 'Saiu', NULL, 0, 'x')"); con.commit(); con.close()
checar("busca de cliente por nome, código e documento", all(get("base/clientes?q=" + q).json()["itens"][0]["codigo"] == "30652" for q in ("velasco", "30652", "00.000.000/0001-91")))
checar("cliente pelo documento do termo", get("base/cliente?doc=00.000.000/0001-91").json()["cliente"]["nome"].startswith("PASTELARIA") and get("base/cliente?doc=123").json()["cliente"] is None)
checar("produtos por nome, com código e preço", get("base/produtos?q=instala").json()["itens"][0]["codigo"] == "S-001")
checar("técnicos: só os ativos", [t["nome"] for t in get("base/tecnicos").json()["itens"]] == ["Franck"])

sem = []
for r in servico.app.routes:
    caminho = getattr(r, "path", "")
    if not caminho.startswith("/api/os") and not caminho.startswith("/api/base"): continue
    for m in r.methods - {"HEAD", "OPTIONS"}:
        u = caminho.replace("{numero}", "1").replace("{aid}", "1").replace("{item_id}", "1").replace("{tid}", "1").replace("{eid}", "1").replace("{gesto}", "finalizar").replace("{qual}", "produto")
        if cli.request(m, u).status_code != 401: sem.append((m, caminho))
checar("toda rota de OS e de base exige a chave", not sem, sem)
print("\n%d falha(s)" % len(falhas)); sys.exit(1 if falhas else 0)
