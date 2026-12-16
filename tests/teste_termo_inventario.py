"""O termo que passa pelo "Gerar do termo" chega ao INVENTÁRIO do cliente? Banco temporário; bases clonadas só por leitura (rodar na VPS).

A prova é a IGUALDADE com o caminho já provado: para cada termo de fixture, o inventário que a guia deixa (veículos, itens por
placa, cobrança do mês, pendências) tem de ser o mesmo que o leitor de contrato + `nucleo.aplicar_termo` deixam num banco à parte.
E, no 8966, a marcação da etapa "Itens por placa" tem de valer para o inventário (o bloqueio e o adicional mensal dele na placa escolhida).
Uso: ./venv/bin/python tests/teste_termo_inventario.py   (sai com 1 se falhar)
"""
import io, json, os, runpy, sys, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI)
tmp = tempfile.mkdtemp(prefix="fpsl_interno_inv_")
open(os.path.join(tmp, "chave"), "w").write("chave-de-teste")
os.environ["FPSL_INTERNO_DADOS"] = os.path.join(tmp, "dados"); os.environ["FPSL_INTERNO_CHAVE_ARQ"] = os.path.join(tmp, "chave")
sys.path.insert(0, RAIZ)
from fastapi.testclient import TestClient
import app as servico
from fpsl_interno import nucleo, leitor
from fpsl_interno.operacoes import operacoes_config as cfg, operacoes_extracao as ext
runpy.run_path(os.path.join(RAIZ, "deploy", "clonar_bases.py"), run_name="__main__")
cli = TestClient(servico.app)
H = {"X-Interno-Key": "chave-de-teste", "X-Ponte-Usuario": "Teste"}
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)[:700]) if not cond else ""))
    if not cond: falhas.append(nome)
post = lambda u, j=None: cli.post("/api/operacoes/" + u, headers=H, json=j or {})
get = lambda u: cli.get("/api/operacoes/" + u, headers=H)
PERFIS = {p["id"]: p for p in get("perfis").json()["perfis"]}
DA_CLASSE = {"CONTRATO": "contrato_novo", "ADITIVO": "aditivo", "RESCISAO": "rescisao", "SUBSTITUICAO": "substituicao", "UPGRADE": "upgrade", "RESSARCIMENTO": "ressarcimento_com_termo"}


def retrato(con, n) -> dict:
    """O que o termo deixou no banco, em forma comparável (sem ids)."""
    q = lambda s: sorted(tuple(r) for r in con.execute(s, (n,)))
    return {"termo": q("SELECT tipo, cliente_chave FROM termo WHERE numero=?"),
            "movimentos": q("SELECT m.acao, v.ident, v.situacao, v.cliente_chave FROM movimento m JOIN cliente_veiculo v ON v.id=m.veiculo_id WHERE m.termo=?"),
            "inventario": q("SELECT v.ident, i.item, i.natureza, i.valor_mensal_cent, i.situacao FROM inventario i JOIN cliente_veiculo v ON v.id=i.veiculo_id WHERE i.termo_entrada=?"),
            "encerrados": q("SELECT ident FROM cliente_veiculo WHERE fechado_por=?"),
            "variavel": q("SELECT v.item, v.quantidade, v.valor_total_cent, v.isento, (SELECT ident FROM cliente_veiculo c WHERE c.id=v.veiculo_id) FROM variavel v WHERE v.termo=?"),
            "destinos": q("SELECT seq, destino FROM termo_linha WHERE termo=?"),
            "pendencias": q("SELECT seq, motivo FROM pendencia WHERE termo=?")}


def pela_guia(nome, perfil, mexer=None):
    """Passa o termo pela guia inteira. Devolve (resposta do gerar, leitura, pedido)."""
    dados = open(os.path.join(AQUI, "fixtures", "pdf", nome), "rb").read()
    r = cli.post(f"/api/operacoes/extrair?perfil={perfil}", headers=H, files={"arquivo": (nome, dados, "application/pdf")})
    if r.status_code != 200: return None, r.text[:200], None
    L = r.json(); doc = L.get("documento") or ""
    if not doc:                                             # termo sem documento: o operador digita (aqui, o do leitor de contrato ou um de teste)
        doc = (leitor.extrair(os.path.join(AQUI, "fixtures", "pdf", nome), int(L["termo"]))[0].get("cliente_doc_digitos") or "").strip() or "00000000000191"
    c = get("cliente?documento=" + doc).json()
    if c["situacao"] != "ok":                               # cliente fora do cadastro clonado: entra só no banco do teste
        con = nucleo.abrir(servico.BANCO); con.execute("INSERT OR IGNORE INTO cliente_cadastro (codigo, harmonit_id, nome, doc, ativo, clonado_em) VALUES (?,?,?,?,1,'teste')", ("T" + doc, int(doc[-7:]), "CLIENTE DE TESTE " + doc, doc)); con.commit(); con.close()
        c = get("cliente?documento=" + doc).json()
    for it in L["itens"]:
        post("placas/uma", {"perfil": perfil, "documento": doc, "termo": L["termo"], "lote": L["lote"], "placa": it["placa"], "veiculo": it["veiculo"]})
        if it.get("placa_entrada"): post("placas/uma", {"perfil": perfil, "documento": doc, "termo": L["termo"], "lote": L["lote"], "placa": it["placa_entrada"], "veiculo": it.get("veiculo_entrada"), "entrada": True})
    serv = PERFIS[perfil]["servicos"]
    pedido = {"perfil": perfil, "cliente_id": c["interno"]["id"], "lote": L["lote"], "termo": str(L["termo"]), "produto_servico_id": serv[0]["id"] if serv else 141363,
              "placas": [{"placa": i["placa_gravada"], "veiculo": i["veiculo"], "placa_entrada": i.get("placa_entrada_gravada"), "veiculo_entrada": i.get("veiculo_entrada") or "", "novo_contrato": i.get("novo_contrato")} for i in L["itens"]],
              "itens": L["itens_contrato"]}
    if mexer: mexer(pedido)
    p = post("os/previa", pedido)
    if p.status_code != 200: return None, "prévia: " + p.text[:200], pedido
    if p.json()["pendentes"]:                               # item sem vínculo: o vínculo entra só no banco do teste (em produção nasce na tela de Vínculos)
        con = nucleo.abrir(servico.BANCO)
        v = con.execute("SELECT harmonit_id, harmonit_tipo, harmonit_descricao FROM vinculo_item WHERE harmonit_tipo='servico' AND harmonit_id IS NOT NULL LIMIT 1").fetchone()
        from fpsl_interno.operacoes import storage_interno, operacoes_os
        for x in p.json()["pendentes"]:
            con.execute("INSERT INTO vinculo_item (nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, oculto, nas_duas, clonado_em) VALUES (?,?,?,?,0,0,'teste')", (storage_interno._normalizar_nome_item(operacoes_os.nome_para_vinculo(x)),) + tuple(v))
        con.commit(); con.close()
    g = post("os/gerar", {**pedido, "confirmar": True})
    return (g.json() if g.status_code == 200 else None), (g.text[:300] if g.status_code != 200 else L), pedido


# ---- 1. cada termo de fixture: a guia deixa no inventário o MESMO que o caminho provado ----
ref = nucleo.abrir(os.path.join(tmp, "referencia.db"))
for nome in sorted(os.listdir(os.path.join(AQUI, "fixtures", "pdf"))):
    caminho = os.path.join(AQUI, "fixtures", "pdf", nome); n = leitor.numero_no_pdf(caminho); T, Ls = leitor.extrair(caminho, n)
    classe = T.get("classe"); papeis = {l.get("papel") for l in Ls if l["tipo_linha"] == "VEICULO"}
    if classe == "TRANSFERENCIA": perfil = "transferencia_termo_novo" if ext.eh_termo_transf_novo(io.BytesIO(open(caminho, "rb").read())) else ("transferencia_novo_titular" if "entra" in papeis else "transferencia_antigo_titular")
    else: perfil = DA_CLASSE.get(classe)
    if any(str(p).startswith("troca") for p in papeis): perfil = "substituicao"
    if n == 8966: continue                                  # o 8966 tem prova própria, abaixo (com ajuste à mão)
    G, L, pedido = pela_guia(nome, perfil)
    if G is None: checar(f"{n} ({classe} → {perfil}): a guia gera as OS", False, L); continue
    inv = G["inventario"]
    if not inv["aplicado"]:
        print(f"   {n} ({classe} → {perfil}): OS geradas ({G['total']}), inventário NÃO alterado · {inv['motivo']}"); continue
    # o caminho provado, com o mesmo cliente conferido na etapa 2
    con = nucleo.abrir(servico.BANCO); chave = con.execute("SELECT cliente_chave FROM termo WHERE numero=?", (n,)).fetchone()[0]
    T2 = dict(T); T2["cliente_doc_digitos"] = chave if not chave.startswith("NOME:") else T.get("cliente_doc_digitos")
    nucleo.aplicar_termo(ref, T2, Ls, "referencia"); ref.commit()
    a, b = retrato(con, n), retrato(ref, n); con.close()
    dif = [k for k in a if a[k] != b[k]]
    checar(f"{n} ({classe} → {perfil}): inventário pela guia = caminho provado ({inv['veiculos']} veíc., {inv['itens']} itens, {inv['cobrancas_do_mes']} do mês, {len(inv['pendencias'])} pend.)", not dif,
           {k: {"guia": a[k][:4], "provado": b[k][:4]} for k in dif})

# ---- 2. o 8966: a marcação "Itens por placa" vale para a OS e para o inventário ----
aloc = {}
def mexer(pedido):
    A = post("alocacao", pedido).json()
    i0 = [i for i in A["itens"] if not i["todas"] and i["esperado"] < len(A["placas"])][0]
    aloc.update(item=i0["descricao"], placa=A["placas"][1]["placa"], outra=A["placas"][0]["placa"])
    pedido["alocacao"] = {str(i0["indice"]): [1]}           # o bloqueio vai para a SEGUNDA placa, à mão
G, L, pedido = pela_guia("Contrato_8966.pdf", "contrato_novo", mexer)
checar("8966: OS geradas e inventário aplicado", bool(G) and G["inventario"]["aplicado"], G and G["inventario"])
con = nucleo.abrir(servico.BANCO); R = retrato(con, 8966)
k = nucleo.chave_placa
bloq = [x for x in R["inventario"] if "BLOQUEIO" in x[1].upper()]
checar("8966: o bloqueio (comodato) e o ADICIONAL MENSAL do bloqueio ficaram na placa marcada à mão, e só nela",
       {x[0] for x in bloq} == {k(aloc["placa"])} and {x[2] for x in bloq} == {"COMODATO", "MENSAL"}, bloq)
checar("8966: rastreador, chip e plano nas DUAS placas", all(len({x[0] for x in R["inventario"] if p in x[1].upper()}) == 2 for p in ("RASTREADOR", "CHIP", "PLANO")), [x[:3] for x in R["inventario"]])
checar("8966: a OS da placa marcada tem o bloqueio, a outra não", (lambda por: any("BLOQUEIO" in d.upper() for d in por[k(aloc["placa"])]) and not any("BLOQUEIO" in d.upper() for d in por[k(aloc["outra"])]))(
       {k(o["os"]["placa"]): [i["descricao"] for i in o["itens"]] for o in (cli.get(f"/api/os/{x['numero_ordem']}", headers=H).json() for x in G["criadas"] if x.get("placa") and x["placa"] != "(financeira)")}))
checar("8966: cobrança única (adesão, instalação) na variável do mês; nada sem destino", len(R["variavel"]) >= 2 and not any(d[1] == "SEM_DESTINO" for d in R["destinos"]), (R["variavel"], R["destinos"]))
checar("8966: sem pendência (o veículo criado na etapa Placas não é acusado de 'já ativo')", R["pendencias"] == [], R["pendencias"])
doc = con.execute("SELECT cliente_chave FROM termo WHERE numero=8966").fetchone()[0]; con.close()
inv = cli.get(f"/api/cliente/{doc}/inventario", headers=H).json()
checar("8966: a aba Inventário do Contratual mostra os 2 veículos, com itens, OS e o total mensal", inv["ativos"] == 2 and all(v["itens"] and v["os"] for v in inv["veiculos"]) and inv["mensal_cent"] > 0, (inv["ativos"], inv["mensal_cent"]))
print("   8966 · mensal do cliente: R$ %.2f · itens: %s" % (inv["mensal_cent"] / 100, sorted({(i["item"], i["natureza"]) for v in inv["veiculos"] for i in v["itens"]})))

# ---- 3. travas ----
G2, _, p2 = pela_guia("Contrato_8966.pdf", "contrato_novo")
checar("gerar o mesmo termo de novo trava nas OS (409) e o inventário não duplica", G2 is None and nucleo.abrir(servico.BANCO).execute("SELECT count(*) FROM termo WHERE numero=8966").fetchone()[0] == 1)
r = post("os/gerar", {**p2, "confirmar": True, "confirmar_duplicado": True, "so_operacionais": True})
checar("confirmado o duplicado, as OS saem e o inventário diz que o termo já estava aplicado (não aplica duas vezes)", r.status_code == 200 and r.json()["inventario"]["aplicado"] is False and "já estava aplicado" in r.json()["inventario"]["motivo"]
       and nucleo.abrir(servico.BANCO).execute("SELECT count(*) FROM inventario WHERE termo_entrada=8966").fetchone()[0] == len(R["inventario"]), r.text[:300])
print("\n%d falha(s)" % len(falhas)); sys.exit(1 if falhas else 0)
