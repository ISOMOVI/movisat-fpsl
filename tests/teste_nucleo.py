"""Testes do nucleo do FPSL interno. Banco temporario; nao toca em producao.
Uso: python -I tests/teste_nucleo.py   (sai com codigo 1 se algo falhar)
"""
import csv, collections, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fpsl_interno import nucleo, carga_base
try: sys.stdout.reconfigure(encoding="utf-8")
except Exception: pass
AQUI = os.path.dirname(os.path.abspath(__file__))
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)) if (detalhe != "" and not cond) else ""))
    if not cond: falhas.append(nome)

def fixtures():
    d = json.load(open(os.path.join(AQUI, "fixtures", "termos.json"), encoding="utf-8"))
    linhas = collections.defaultdict(list)
    for l in csv.DictReader(open(os.path.join(AQUI, "fixtures", "termos_linhas.csv"), encoding="utf-8-sig"), delimiter=";"):
        linhas[int(l["termo"])].append(l)
    return [t for t in d["termos"] if t.get("classe")], linhas

def banco():
    return nucleo.abrir(os.path.join(tempfile.mkdtemp(prefix="fpsl_interno_"), "teste.db"))

def provas(con, total_linhas, rotulo):
    um = lambda s, a=(): con.execute(s, a).fetchone()[0]
    checar(f"[{rotulo}] nenhuma linha do termo se perde", um("select count(*) from termo_linha") == total_linhas, um("select count(*) from termo_linha"))
    checar(f"[{rotulo}] toda linha tem destino", um("select count(*) from termo_linha where destino='SEM_DESTINO'") == 0)
    checar(f"[{rotulo}] inventario aponta para veiculo e termo+linha", um("select count(*) from inventario i where not exists (select 1 from cliente_veiculo v where v.id=i.veiculo_id) or not exists (select 1 from termo_linha l where l.termo=i.termo_entrada and l.seq=i.seq_entrada)") == 0)
    checar(f"[{rotulo}] variavel aponta para termo+linha", um("select count(*) from variavel x where not exists (select 1 from termo_linha l where l.termo=x.termo and l.seq=x.seq)") == 0)
    ruins = []
    for (n,) in con.execute("select numero from termo where tipo='SUBSTITUICAO'").fetchall():
        s = um("select count(*) from movimento where termo=? and acao='TROCA_SAI'", (n,)); e = um("select count(*) from movimento where termo=? and acao='TROCA_ENTRA'", (n,))
        if s != e: ruins.append(n)
    checar(f"[{rotulo}] substituicao nao muda a quantidade", not ruins, ruins)
    checar(f"[{rotulo}] quem entra na troca aponta para quem saiu", um("select count(*) from movimento m join cliente_veiculo v on v.id=m.veiculo_id where m.acao='TROCA_ENTRA' and v.veio_de is null") == 0)
    checar(f"[{rotulo}] quem sai fica encerrado e sem inventario vigente", um("select count(*) from movimento m join cliente_veiculo v on v.id=m.veiculo_id where m.acao in ('SAI','RESSARCE','TRANSFERE_SAI') and (v.situacao='ATIVO' or exists (select 1 from inventario i where i.veiculo_id=v.id and i.situacao='VIGENTE'))") == 0)
    checar(f"[{rotulo}] transferencia liga o veiculo do novo titular ao do antigo", um("select count(*) from movimento m join cliente_veiculo v on v.id=m.veiculo_id where m.acao='TRANSFERE_ENTRA' and v.veio_de is null") == 0)
    checar(f"[{rotulo}] comodato e teste nunca cobram", um("select count(*) from inventario where natureza in ('COMODATO','TESTE') and coalesce(valor_mensal_cent,0)>0") == 0)
    checar(f"[{rotulo}] um so veiculo ativo por cliente e identificador", um("select count(*) from (select 1 from cliente_veiculo where situacao='ATIVO' group by cliente_chave, ident having count(*)>1)") == 0)
    checar(f"[{rotulo}] todo termo aplicado deixou evento com autor", um("select count(*) from termo t where not exists (select 1 from evento e where e.termo=t.numero and e.tipo='TERMO_APLICADO' and e.autor<>'')") == 0)

termos, linhas = fixtures()
total = sum(len(linhas[int(t["termo"])]) for t in termos)

# 1. os 69 termos, na ordem e na ordem inversa
for rotulo, ordem in (("ordem", False), ("inverso", True)):
    con = banco()
    for t in sorted(termos, key=lambda t: int(t["termo"]), reverse=ordem):
        nucleo.aplicar_termo(con, t, linhas[int(t["termo"])], "teste")
    con.commit(); provas(con, total, rotulo)
    antes = [con.execute(f"select count(*) from {x}").fetchone()[0] for x in ("termo", "termo_linha", "cliente_veiculo", "inventario", "variavel", "movimento", "os_pedido", "pendencia", "evento")]
    for t in termos: nucleo.aplicar_termo(con, t, linhas[int(t["termo"])], "teste")
    con.commit()
    depois = [con.execute(f"select count(*) from {x}").fetchone()[0] for x in ("termo", "termo_linha", "cliente_veiculo", "inventario", "variavel", "movimento", "os_pedido", "pendencia", "evento")]
    checar(f"[{rotulo}] aplicar duas vezes nao muda nada", antes == depois, (antes, depois))

# 2. o 8918 soma o total mensal por veiculo que o termo declara, sem usar o total
t8918 = next(t for t in termos if int(t["termo"]) == 8918)
vid = con.execute("select veiculo_id from movimento where termo=8918 limit 1").fetchone()[0]
soma = con.execute("select sum(valor_mensal_cent) from inventario where veiculo_id=? and natureza='MENSAL' and situacao='VIGENTE'", (vid,)).fetchone()[0]
checar("8918: itens mensais do veiculo somam o total declarado no termo", soma == int(t8918["mensal_por_veiculo_cent"]), (soma, t8918["mensal_por_veiculo_cent"]))

# 3. vaga que ganha placa: o mesmo veiculo troca o identificador
con = banco()
t8943 = next(t for t in termos if int(t["termo"]) == 8943)
nucleo.aplicar_termo(con, t8943, linhas[8943], "teste")
vaga = con.execute("select id, ident from cliente_veiculo where ident_tipo='provisorio' and situacao='ATIVO' limit 1").fetchone()
checar("8943: a vaga 'a definir' nasce com identificador provisorio", vaga is not None)
nucleo.definir_placa(con, vaga[0], "ABC 1D23", "teste")
v = con.execute("select ident_tipo, ident from cliente_veiculo where id=?", (vaga[0],)).fetchone()
checar("placa definida: mesmo veiculo, identificador novo", v == ("placa", "ABC1D23"), v)
checar("placa definida: ficou evento com de e para", con.execute("select count(*) from evento where tipo='PLACA_DEFINIDA' and veiculo_id=? and para='ABC1D23'", (vaga[0],)).fetchone()[0] == 1)
try:
    nucleo.definir_placa(con, vaga[0], "XYZ 9Z99", "teste"); recusou = False
except ValueError: recusou = True
checar("placa definida: recusa veiculo que ja tem placa", recusou)

# 4. reajuste: muda o valor sem termo, guarda o anterior e pede motivo
con = banco(); nucleo.aplicar_termo(con, t8918, linhas[8918], "teste")
vid, item, val = con.execute("select veiculo_id, item, valor_mensal_cent from inventario where natureza='MENSAL' and situacao='VIGENTE' limit 1").fetchone()
try: nucleo.reajustar(con, vid, item, val + 500, "teste", ""); recusou = False
except ValueError: recusou = True
checar("reajuste: recusa sem motivo", recusou)
nucleo.reajustar(con, vid, item, val + 500, "teste", "reajuste anual")
novo = con.execute("select valor_mensal_cent, valor_anterior_cent from inventario where veiculo_id=? and item=? and situacao='VIGENTE'", (vid, item)).fetchone()
checar("reajuste: valor novo vigente com o anterior guardado", novo == (val + 500, val), novo)
checar("reajuste: a linha antiga nao some", con.execute("select count(*) from inventario where veiculo_id=? and item=?", (vid, item)).fetchone()[0] == 2)

# 5. base da WESO + termo: a substituicao leva o equipamento para o veiculo que entra
con = banco()
t8922 = next(t for t in termos if int(t["termo"]) == 8922)
doc = t8922["cliente_doc_digitos"]
base = [{"Placa": "JRG 1I98", "Apelido": "CARRO A", "Razão Social": "CLIENTE X", "Nome Fantasia": "X", "Perfil": "P", "Numero de Série": "S123", "Rastreador": "XT40", "Grupo de Eventos": "G", "Telefone": "T1", "Operadora": "VIVO", "IccId": "ICC1", "Apn": "a", "Marca": "", "Modelo": ""}]
r = carga_base.carregar(con, base, {"CLIENTEX": {doc: ("CLIENTE X", "X")}}, "teste", "teste")
checar("base: veiculo novo com equipamento", r["veiculos_novos"] == 1 and r["equipamento"] == 1, r)
r2 = carga_base.carregar(con, base, {"CLIENTEX": {doc: ("CLIENTE X", "X")}}, "teste", "teste")
checar("base: carregar de novo nao duplica", r2["veiculos_novos"] == 0 and con.execute("select count(*) from cliente_veiculo").fetchone()[0] == 1, r2)
nucleo.aplicar_termo(con, t8922, linhas[8922], "teste")
a = con.execute("select id, situacao, pre_existente from cliente_veiculo where ident='JRG1I98'").fetchall()
b = con.execute("select id, situacao, veio_de from cliente_veiculo where ident='RCV0E76'").fetchone()
checar("substituicao sobre veiculo da base: usa o MESMO registro (nao duplica)", len(a) == 1 and a[0][1] == "ENCERRADO", a)
checar("substituicao: o que entra aponta para o da base", b and b[2] == a[0][0], b)
checar("substituicao: rastreador e chip passam para o veiculo que entra", con.execute("select rastreador_serie, chip_iccid from equipamento_instalado where veiculo_id=?", (b[0],)).fetchone() == ("S123", "ICC1"))
# 6. troca sobre veiculo que JA tem inventario: herda e nao duplica o que o termo repete
con = banco()
vA = con.execute("INSERT INTO cliente_veiculo (cliente_chave, ident_tipo, ident, pre_existente) VALUES (?,?,?,1)", (doc, "placa", "JRG1I98")).lastrowid
con.execute("INSERT INTO termo VALUES (1,'CONTRATO',?,?,?,?,NULL,NULL,NULL,'{}')", (doc, doc, "X", "teste"))
con.execute("INSERT INTO termo_linha (termo, seq, tipo_linha, bruto_json) VALUES (1,1,'ITEM','{}')")
nomes = [(l.get("item_servico") or l.get("equipamento") or "").strip() for l in linhas[8922] if l["tipo_linha"] == "ITEM" and nucleo.natureza(l) == "COMODATO"]
for nome in nomes[:1] + ["Plano Antigo"]:
    con.execute("INSERT INTO inventario (veiculo_id, item, natureza, valor_mensal_cent, termo_entrada, seq_entrada) VALUES (?,?,?,?,1,1)", (vA, nome, "MENSAL" if nome == "Plano Antigo" else "COMODATO", 7990 if nome == "Plano Antigo" else None))
nucleo.aplicar_termo(con, t8922, linhas[8922], "teste")
vB = con.execute("select id from cliente_veiculo where ident='RCV0E76'").fetchone()[0]
itens_b = [r[0] for r in con.execute("select item from inventario where veiculo_id=? and situacao='VIGENTE'", (vB,))]
checar("troca: o veiculo que entra herda o plano mensal do que saiu", "Plano Antigo" in itens_b, itens_b)
checar("troca: item herdado que o termo repete nao entra duas vezes", len(itens_b) == len(set(itens_b)), itens_b)
checar("troca: o inventario do que saiu fica encerrado", con.execute("select count(*) from inventario where veiculo_id=? and situacao='VIGENTE'", (vA,)).fetchone()[0] == 0)
con = banco()
rb = carga_base.carregar(con, [dict(base[0], Placa="CHASSI:9BD281AJPTYBM3741")], {"CLIENTEX": {doc: ("CLIENTE X", "X")}}, "teste", "teste")
checar("base: 'CHASSI:...' entra como chassi, sem o prefixo", con.execute("select ident_tipo, ident from cliente_veiculo").fetchone() == ("chassi", "9BD281AJPTYBM3741"))
checar("placa antiga e Mercosul sao a mesma chave", nucleo.chave_placa("BYC 2826") == nucleo.chave_placa("BYC2I26") == "BYC2I26")

print("\n%d falha(s)" % len(falhas))
sys.exit(1 if falhas else 0)
