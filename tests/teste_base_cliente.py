"""Testes da base do cliente (15/12). Bancos temporários; não toca em produção.
Uso: ./venv/bin/python tests/teste_base_cliente.py   (sai com código 1 se algo falhar)

🔵 Dele, 15/12: "todos os itens que vem dos termos devem encontrar destino ... tudo tem destino e não podemos
perder" · "RD é outro rastreador, significa 2 por placa mesmo, 2 pagamentos" · "o que tem na WESO é o que
aparece ao cliente de fato" · "ajustar cada cliente base 1 a 1".
"""
import os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fpsl_interno import base_cliente as bc, bases, nucleo
try: sys.stdout.reconfigure(encoding="utf-8")
except Exception: pass
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)) if (detalhe != "" and not cond) else ""))
    if not cond: falhas.append(nome)

checar("RD na frente (WESO) e RD no fim (Planilha Lei) são a mesma unidade", bc.unidade("RDCUB0764") == bc.unidade("CUB0764RD") == ("CUB0H64", True), bc.unidade("RDCUB0764"))
checar("placa antiga e Mercosul são a mesma unidade; '(RD) OPU 4F64' da OS também casa", bc.unidade("CUB-0764") == ("CUB0H64", False) and bc.unidade("(RD) OPU 4F64") == ("OPU4F64", True))
checar("placa que começa com RD e tem 7 caracteres não é redundância", bc.unidade("RDA1B23") == ("RDA1B23", False))
checar("valor da planilha vira centavos", (bc.centavos("79,9"), bc.centavos("61,9745"), bc.centavos("1.234,50"), bc.centavos(""), bc.centavos("x")) == (7990, 6197, 123450, None, None))
checar("o perfil da WESO vira o nome do plano", bc.nome_do_plano("03 - FULL MANAGER + CHECKLIST") == "PLANO FULL MANAGER + CHECKLIST" and bc.nome_do_plano(None) == bc.ITEM_SEM_PERFIL)

d = tempfile.mkdtemp(prefix="fpsl_interno_")
con = nucleo.abrir(os.path.join(d, "novo.db")); bases.preparar(con)
atual = sqlite3.connect(os.path.join(d, "atual.db"))
atual.executescript("""
CREATE TABLE carteira_placa (id INTEGER PRIMARY KEY, cnpj TEXT, numero TEXT, placa_chave TEXT, valor_vigente TEXT, situacao TEXT, vigente_desde TEXT, reservado_motivo TEXT);
CREATE TABLE contrato_placa (cnpj TEXT, placa_chave TEXT, situacao TEXT, termo_vigente TEXT);
CREATE TABLE harmonit_clientes (id INTEGER, cnpj_cpf TEXT);
CREATE TABLE os_historico (numero_os INTEGER, tipo INTEGER, data_previsao TEXT, status_str TEXT, oficinas_json TEXT, cliente_id INTEGER, excluida INTEGER);
CREATE TABLE tipos_os (tipo_id INTEGER, nome TEXT, codigo INTEGER);
INSERT INTO harmonit_clientes VALUES (9, '11.222.333/0001-44');
INSERT INTO tipos_os VALUES (57, 'Retirada', 11);
INSERT INTO os_historico VALUES (100, 57, '01/12/2026 10:00:00', 'Finalizada', '[{"veiculoPlaca": "(RD) AAA 1A11"}]', 9, 0);
INSERT INTO os_historico VALUES (101, 57, '05/12/2026 10:00:00', 'Iniciada', '[{"veiculoPlaca": "ZZZ 9Z99"}]', 9, 0);
""")
C = "11222333000144"; agora = nucleo.agora()
con.execute("INSERT INTO cliente (chave, doc, razao, criado_em) VALUES (?,?,?,?)", (C, C, "Cliente de Teste", agora))
def produto(codigo, nome, tipo="servico"):
    con.execute("INSERT INTO produto (codigo, nome, tipo, unidade, ativo, clonado_em) VALUES (?,?,?,'un',1,?)", (codigo, nome, tipo, agora))
produto("S-200", "PLANO FULL MANAGER"); produto("S-001", "Mensalidade de rastreamento")
def veiculo(ident, perfil="03 - FULL MANAGER", tipo="placa", equip=True):
    vid = con.execute("INSERT INTO cliente_veiculo (cliente_chave, ident_tipo, ident, pre_existente) VALUES (?,?,?,1)", (C, tipo, ident)).lastrowid
    if equip: con.execute("INSERT INTO equipamento_instalado (veiculo_id, rastreador_modelo, perfil, fonte, lido_em) VALUES (?,?,?,'teste',?)", (vid, "Suntech ST310", perfil, agora))
    return vid
def lei(numero, placa, valor, situacao="COBRAVEL"):
    atual.execute("INSERT INTO carteira_placa (cnpj, numero, placa_chave, valor_vigente, situacao, vigente_desde) VALUES (?,?,?,?,?,'2026-11')", (C, numero, placa, valor, situacao))
def termo(placa, situacao="ATIVA"):
    atual.execute("INSERT INTO contrato_placa VALUES (?,?,?,?)", (C, placa, situacao, "8711"))

a = veiculo("AAA1A11"); lei("8711", "AAA1A11", "79,9"); termo("AAA1A11")              # bate nas três
r = veiculo("RDAAA1A11", tipo="provisorio"); lei("8711", "AAA1A11RD", "84,9"); termo("AAA1A11RD")  # o segundo rastreador da mesma placa
b = veiculo("BBB2B22"); termo("BBB2B22")                                             # na WESO, sem cobrança
c = veiculo("CCC3C33", perfil=None); lei("8800", "CCC3C33", "50", "CALADA"); termo("CCC3C33", "RESCINDIDA")   # carnê terminado; rescindida nos termos
x = veiculo("ADEFINIR8962", tipo="provisorio", equip=False)                          # contrato sem veículo indicado
lei("8711", "ZZZ9Z99", "79,9")                                                       # cobrando sem WESO (tem OS)
lei("8711", "YYY8Y88", "79,9", "ENCERRADA")                                          # encerrada: história, não entra
termo("WWW7W77")                                                                     # ativa nos termos, fora de tudo
lei("8900", "", "79,9")                                                              # contrato sem veículo indicado
con.commit(); atual.commit()

p = bc.montar(con, atual, C)
por = {l["ident"]: l for l in p["linhas"]}
checar("uma linha por unidade da WESO (inclusive a que não tem equipamento)", len(p["linhas"]) == 5 and set(por) == {"AAA1A11", "RDAAA1A11", "BBB2B22", "CCC3C33", "ADEFINIR8962"}, sorted(por))
checar("a placa e o RD dela são duas linhas, cada uma com o seu valor", (por["AAA1A11"]["valor_cent"], por["RDAAA1A11"]["valor_cent"]) == (7990, 8490))
checar("o item é o plano, com o código do catálogo; sem perfil vira a mensalidade", por["AAA1A11"]["item"] == "PLANO FULL MANAGER" and por["AAA1A11"]["codigo"] == "S-200" and por["CCC3C33"]["codigo"] == "S-001")
checar("sem cobrança na planilha: a linha entra sem valor nem termo", por["BBB2B22"]["valor_cent"] is None and por["BBB2B22"]["termo"] is None)
checar("carnê terminado entra com o valor que tinha", por["CCC3C33"]["valor_cent"] == 5000 and por["CCC3C33"]["termo"] == 8800)
m = " | ".join(x["motivo"] for x in p["pendencias"])
checar("pendência: na WESO sem cobrança", "BBB2B22: está na WESO e sem cobrança" in m, m)
checar("pendência: cobrando sem estar na WESO, com a última OS", "ZZZ9Z99: cobrando na Planilha Lei (termo 8711, R$ 79,9) e NÃO está na WESO · última OS nº 101 (Retirada, 05/12/2026, Iniciada)" in m, m)
checar("pendência: carnê terminado e rescindida nos termos", "CCC3C33: carnê terminado" in m and "CCC3C33: está na WESO e nos termos está RESCINDIDA" in m, m)
checar("pendência: ativa nos termos, fora da WESO e da planilha", "WWW7W77: ativa nos termos" in m, m)
checar("linha ENCERRADA da planilha não vira linha nem pendência", "YYY8Y88" not in m)
checar("o que bate nas três não gera pendência", "AAA1A11:" not in m and "AAA1A11 (RD):" not in m, m)
checar("linha da planilha sem placa vira 'contrato sem veículo indicado'", "contrato sem veículo indicado: a Planilha Lei cobra R$ 79,9 pelo termo 8900 sem placa" in m, m)
# 15/12 (noite): o TIPO da pendência -- limite do cruzamento × divergência
tp = {x["motivo"].split(" · ")[0]: x["tipo"] for x in p["pendencias"]}
checar("toda pendência nasce com tipo, e só existem os dois", all(x.get("tipo") in bc.TIPOS for x in p["pendencias"]) and bc.TIPOS == ("divergencia", "limite_do_cruzamento"), tp)
checar("identificador que não é placa, na WESO e fora dos termos: limite do cruzamento", tp.get("ADEFINIR8962: está na WESO e não aparece nos termos") == bc.TIPO_LIMITE, tp)
checar("o mesmo identificador sem cobrança continua divergência (a planilha não depende da placa nos termos)", tp.get("ADEFINIR8962: está na WESO e sem cobrança na Planilha Lei") == bc.TIPO_DIVERGENCIA, tp)
checar("placa de verdade com termos no cliente: divergência (rescindida, cobrando fora da WESO, ativa fora de tudo)",
       tp.get("CCC3C33: está na WESO e nos termos está RESCINDIDA") == tp.get("WWW7W77: ativa nos termos (termo 8711), fora da WESO e sem cobrança na Planilha Lei") == bc.TIPO_DIVERGENCIA
       and tp.get("ZZZ9Z99: cobrando na Planilha Lei (termo 8711, R$ 79,9) e NÃO está na WESO") == bc.TIPO_DIVERGENCIA, tp)
checar("a regra é uma só: placa fora dos termos é divergência com termos no cliente e limite sem nenhum",
       (bc.tipo_da_pendencia("DDD4D44: está na WESO e não aparece nos termos · sem OS", "DDD4D44", True), bc.tipo_da_pendencia("DDD4D44: está na WESO e não aparece nos termos", "DDD4D44", False),
        bc.tipo_da_pendencia("9BWAG45U0LT045693: está na WESO e não aparece nos termos", "9BWAG45U0LT045693", True)) == (bc.TIPO_DIVERGENCIA, bc.TIPO_LIMITE, bc.TIPO_LIMITE))
checar("placa antiga convertida e Mercosul são placa; chassi, provisório e vazio não", bc.e_placa("CUB0H64") and bc.e_placa("OPU4F64") and not bc.e_placa("9BWAG45U0LT045693") and not bc.e_placa("ADEFINIR8962") and not bc.e_placa(""))
atual.execute("DELETE FROM contrato_placa WHERE placa_chave = 'AAA1A11RD'"); atual.commit()
checar("o RD vale pelo termo da placa-base (os termos não listam a redundância à parte)", "AAA1A11 (RD):" not in " | ".join(x["motivo"] for x in bc.montar(con, atual, C)["pendencias"]))

con.execute("UPDATE produto SET ativo = 0 WHERE codigo = 'S-200'"); con.commit()
try: bc.carregar(con, atual, C, "teste"); recusou = False
except ValueError as e: recusou = "plano sem código" in str(e)
checar("plano sem código no catálogo: recusa e nada é gravado", recusou and con.execute("SELECT count(*) FROM inventario").fetchone()[0] == 0 and con.execute("SELECT count(*) FROM termo").fetchone()[0] == 0)
con.rollback(); con.execute("UPDATE produto SET ativo = 1 WHERE codigo = 'S-200'"); con.commit()

res = bc.carregar(con, atual, C, "teste"); con.commit()
um = lambda s, a=(): con.execute(s, a).fetchone()[0]
checar("grava as 5 linhas mensais com o código e soma o mensal", res["linhas"] == 5 and um("SELECT count(*) FROM inventario WHERE natureza='MENSAL' AND situacao='VIGENTE'") == 5 and res["mensal_cent"] == 7990 + 8490 + 5000, res)
checar("o termo de base é negativo: -8711, -8800, -8900 e o da WESO do cliente", res["termos_de_base"] == sorted([-8711, -8800, -8900, bc.termo_base_weso(C)]), res["termos_de_base"])
checar("toda linha do inventário aponta para termo+linha (a trava do núcleo continua valendo)",
       um("SELECT count(*) FROM inventario i WHERE NOT EXISTS (SELECT 1 FROM termo_linha l WHERE l.termo=i.termo_entrada AND l.seq=i.seq_entrada)") == 0)
checar("toda linha de termo tem destino; pendência aponta para termo+linha",
       um("SELECT count(*) FROM termo_linha WHERE destino='SEM_DESTINO'") == 0 and um("SELECT count(*) FROM pendencia p WHERE NOT EXISTS (SELECT 1 FROM termo_linha l WHERE l.termo=p.termo AND l.seq=p.seq)") == 0)
checar("as pendências ficam gravadas e em aberto", um("SELECT count(*) FROM pendencia WHERE resolvida_em IS NULL") == res["pendencias"] == len(p["pendencias"]))
checar("o veículo continua ATIVO e com o equipamento", um("SELECT count(*) FROM cliente_veiculo WHERE situacao='ATIVO'") == 5 and um("SELECT count(*) FROM equipamento_instalado") == 4)
checar("o tipo fica gravado: 1 limite do cruzamento e o resto divergência", res.get("limite_do_cruzamento") == 1 and um("SELECT count(*) FROM pendencia WHERE tipo='limite_do_cruzamento'") == 1
       and um("SELECT count(*) FROM pendencia WHERE tipo='divergencia'") == res["pendencias"] - 1 and um("SELECT motivo FROM pendencia WHERE tipo='limite_do_cruzamento'").startswith("ADEFINIR8962:"))
con.execute("UPDATE pendencia SET tipo='divergencia'"); con.commit()          # como estava antes de existir o tipo
ens = bc.reclassificar(con, atual)
checar("reclassificar sem gravar só conta", ens["mudam"] == 1 and ens["limite_do_cruzamento"] == 1 and ens["lidas"] == res["pendencias"] and um("SELECT count(*) FROM pendencia WHERE tipo='limite_do_cruzamento'") == 0, ens)
rec = bc.reclassificar(con, atual, gravar=True); con.commit()
checar("reclassificar gravando chega ao mesmo tipo de quem nasce, e rodar de novo não muda nada", um("SELECT count(*) FROM pendencia WHERE tipo='limite_do_cruzamento'") == 1 and bc.reclassificar(con, atual, gravar=True)["mudam"] == 0, rec)
velho = sqlite3.connect(os.path.join(d, "velho.db"))
velho.executescript(nucleo.ESQUEMA.replace(",\n  tipo TEXT NOT NULL DEFAULT 'divergencia');", ");")); velho.execute("INSERT INTO pendencia (termo, seq, motivo) VALUES (-1, 1, 'antiga')"); velho.commit(); velho.close()
v2 = nucleo.abrir(os.path.join(d, "velho.db"))
checar("banco que já existia ganha a coluna ao abrir, e a pendência antiga vira divergência", v2.execute("SELECT tipo FROM pendencia").fetchone()[0] == "divergencia")
v2.close()
try: bc.carregar(con, atual, C, "teste"); de_novo = False
except ValueError as e: de_novo = "já foi carregada" in str(e)
checar("carregar duas vezes é recusado", de_novo)
con.execute("INSERT INTO termo (numero, tipo, cliente_chave, bruto_json) VALUES (8970, 'ADITIVO', ?, '{}')", (C,))
con.execute("INSERT INTO termo_linha (termo, seq, tipo_linha, destino, bruto_json) VALUES (8970, 1, 'ITEM', 'inventario', '{}')")
con.execute("INSERT INTO inventario (veiculo_id, item, natureza, termo_entrada, seq_entrada) VALUES (?, 'ITEM DE TERMO DE VERDADE', 'COMODATO', 8970, 1)", (a,)); con.commit()
d2 = bc.desfazer(con, C, "teste"); con.commit()
checar("desfazer apaga só a base (o termo de verdade e a linha dele ficam)", d2["linhas"] == 5 and um("SELECT count(*) FROM termo") == 1 and um("SELECT count(*) FROM inventario") == 1 and um("SELECT count(*) FROM pendencia") == 0, d2)

sys.exit(1 if falhas else 0)
