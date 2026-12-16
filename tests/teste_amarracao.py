"""Testes da amarra com o inventário (15/12). Banco temporário; não toca em produção.
Uso: ./venv/bin/python tests/teste_amarracao.py   (sai com código 1 se algo falhar)

🔵 Dele, 15/12: "a aba 'inventário' das telas de gestão de contrato deve ter a mesma origem" ·
"itens de contrato ganham vínculo de nascimento do inventário, quando chegarem no contrato" ·
"mesmo que não tenha rastreador vinculado à placa, está ativo e cobrando no contrato".
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fpsl_interno import amarracao, bases, nucleo
try: sys.stdout.reconfigure(encoding="utf-8")
except Exception: pass
falhas = []
def checar(nome, cond, detalhe=""):
    print(("ok     " if cond else "FALHA  ") + nome + (("  -> " + str(detalhe)) if (detalhe != "" and not cond) else ""))
    if not cond: falhas.append(nome)

con = nucleo.abrir(os.path.join(tempfile.mkdtemp(prefix="fpsl_interno_"), "teste.db"))
bases.preparar(con)
agora = nucleo.agora()
cols = lambda t: [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
checar("as colunas da amarra existem no banco novo", {"rastreador_codigo", "chip_codigo"} <= set(cols("equipamento_instalado")) and "codigo" in cols("inventario")
       and {"estoque_tipo", "harmonit_operadora_id"} <= set(cols("produto")), (cols("equipamento_instalado"), cols("inventario")))

def produto(codigo, nome, tipo="produto", operadora=None, estoque_tipo=None):
    con.execute("INSERT INTO produto (codigo, nome, tipo, unidade, ativo, clonado_em, estoque_tipo, harmonit_operadora_id) VALUES (?,?,?,'un',1,?,?,?)",
                (codigo, nome, tipo, agora, estoque_tipo, operadora))
produto("P-090", "ST310U", estoque_tipo="Rastreador")
produto("P-022", "CHIP DE DADOS MULTIBAND", operadora=853, estoque_tipo="Chip")
produto("S-010", "MENSALIDADE", tipo="servico")
produto("P-003", "BLOQUEIO DE MOTO", estoque_tipo="Acessório")
con.execute("INSERT INTO modelo_produto (id, modelo_weso, harmonit_produto_id, clonado_em, codigo) VALUES (1, 'Suntech ST310', 20314, ?, 'P-090')", (agora,))
con.execute("INSERT INTO vinculo_item (id, nome_contrato, harmonit_id, clonado_em, codigo) VALUES (1, 'Bloqueio de Moto', 29156, ?, 'P-003')", (agora,))
con.execute("INSERT INTO vinculo_item (id, nome_contrato, harmonit_id, clonado_em, codigo) VALUES (2, 'Item sem código', NULL, ?, NULL)", (agora,))

def veiculo(ident, tipo="placa"):
    return con.execute("INSERT INTO cliente_veiculo (cliente_chave, ident_tipo, ident, pre_existente) VALUES ('1', ?, ?, 1)", (tipo, ident)).lastrowid
def equip(vid, modelo, operadora):
    con.execute("INSERT INTO equipamento_instalado (veiculo_id, rastreador_serie, rastreador_modelo, chip_operadora, chip_iccid, fonte, lido_em) VALUES (?,?,?,?,?,'teste',?)",
                (vid, "S" + str(vid), modelo, operadora, "I" + str(vid), agora))
a = veiculo("AAA1A11"); equip(a, "Suntech ST310", "ESEYE")
b = veiculo("BBB2B22"); equip(b, "suntech st310 ", "VIVO")          # caixa e espaço não atrapalham; VIVO é ambíguo
c = veiculo("CCC3C33"); equip(c, "Modelo Que Não Existe", "")
d = veiculo("ADEFINIR8962", "provisorio")                             # contrato sem veículo indicado: sem equipamento
con.commit()

r = amarracao.amarrar_equipamentos(con)
eq = {x[0]: (x[1], x[2]) for x in con.execute("SELECT veiculo_id, rastreador_codigo, chip_codigo FROM equipamento_instalado")}
checar("rastreador ganha o código do item pelo modelo; chip, pela operadora", eq[a] == ("P-090", "P-022"), eq[a])
checar("modelo casa sem diferenciar caixa/espaço; operadora ambígua fica sem código", eq[b] == ("P-090", None), eq[b])
checar("modelo desconhecido fica sem código (nada se adivinha)", eq[c] == (None, None), eq[c])
checar("o resumo conta e nomeia o que ficou sem código", r["rastreador_com_codigo"] == 2 and r["rastreador_sem_codigo"] == [("Modelo Que Não Existe", 1)]
       and r["chip_com_codigo"] == 1 and sorted(r["chip_sem_codigo"]) == [("(sem operadora)", 1), ("VIVO", 1)], r)
checar("veículo sem equipamento continua ATIVO e é contado", r["veiculos_ativos"] == 4 and r["sem_equipamento"] == 1
       and con.execute("SELECT situacao FROM cliente_veiculo WHERE id=?", (d,)).fetchone()[0] == "ATIVO", r)
con.execute("UPDATE modelo_produto SET codigo = 'P-003'")
amarracao.amarrar_equipamentos(con)
checar("amarrar de novo recalcula (idempotente, segue o vínculo atual)", con.execute("SELECT rastreador_codigo FROM equipamento_instalado WHERE veiculo_id=?", (a,)).fetchone()[0] == "P-003")

def linha(vid, item, valor=None, nat="COMODATO"):
    return con.execute("INSERT INTO inventario (veiculo_id, item, natureza, valor_mensal_cent, termo_entrada, seq_entrada) VALUES (?,?,?,?,1,1)", (vid, item, nat, valor)).lastrowid
l1 = linha(a, "BLOQUEIO DE MOTO"); l2 = linha(a, "Item sem código"); l3 = linha(a, "Item que ninguém vinculou"); l4 = linha(a, "Bloqueio de moto", 1000, "MENSAL")
n = amarracao.amarrar_inventario(con)
cod = lambda i: con.execute("SELECT codigo FROM inventario WHERE id=?", (i,)).fetchone()[0]
checar("a linha de contrato nasce com o código pelo vínculo do nome", n == 2 and cod(l1) == "P-003" and cod(l4) == "P-003", (n, cod(l1), cod(l4)))
checar("vínculo sem código e item sem vínculo ficam sem código", cod(l2) is None and cod(l3) is None)
con.execute("UPDATE vinculo_item SET codigo = 'P-090' WHERE id = 1")
checar("o código de nascimento não muda quando o vínculo muda depois", amarracao.amarrar_inventario(con) == 0 and cod(l1) == "P-003")
nucleo.reajustar(con, a, "Bloqueio de moto", 1500, "teste", "reajuste anual")
nova = con.execute("SELECT codigo, valor_mensal_cent FROM inventario WHERE veiculo_id=? AND natureza='MENSAL' AND situacao='VIGENTE'", (a,)).fetchone()
checar("o reajuste mantém o código de nascimento na linha nova", tuple(nova) == ("P-003", 1500), tuple(nova))

# ---- 16/12: o cruzamento com o Harmonit vem antes do nome da planilha ----
produto("P-200", "Chip Allcom Vivo 20MB", operadora=854, estoque_tipo="Chip")
con.execute("INSERT INTO produto (codigo, nome, tipo, unidade, ativo, clonado_em, estoque_tipo, harmonit_modelo_id) VALUES ('P-201', 'RASTREADOR PORTATIL NT16', 'produto', 'un', 1, ?, 'Rastreador', 991)", (agora,))
con.execute("UPDATE modelo_produto SET codigo = 'P-090'")
r2 = amarracao.aplicar_cruzamento(con, {"chip_operadora_por_veiculo": {str(b): 854, str(c): 0, str(a): 854}, "modelo_por_veiculo": {str(c): 991}})
amarracao.amarrar_equipamentos(con)
eq = {x[0]: (x[1], x[2]) for x in con.execute("SELECT veiculo_id, rastreador_codigo, chip_codigo FROM equipamento_instalado")}
checar("o chip 'VIVO' ganha o código do item que o Harmonit cadastrou (Allcom)", r2 == {"chips": 3, "modelos": 1} and eq[b] == ("P-090", "P-200"), (r2, eq[b]))
checar("o Harmonit vence o nome da planilha quando os dois existem", eq[a][1] == "P-200", eq[a])
checar("modelo que a WESO escreve diferente casa pela série; operadora 0 do Harmonit não vira código", eq[c] == ("P-201", None), eq[c])
amarracao.aplicar_cruzamento(con, {})
amarracao.amarrar_equipamentos(con)
checar("sem o retrato do cruzamento volta a valer só o nome (o retrato é substituído, não acumulado)", con.execute("SELECT chip_codigo FROM equipamento_instalado WHERE veiculo_id=?", (a,)).fetchone()[0] == "P-022")

g = veiculo("GGG7G77"); equip(g, "Suntech ST310", "Genérica")
amarracao.amarrar_equipamentos(con)
checar("'Genérica' sem resposta do Harmonit vale como Eseye (palavra dele)", con.execute("SELECT chip_codigo FROM equipamento_instalado WHERE veiculo_id=?", (g,)).fetchone()[0] == "P-022")

sys.exit(1 if falhas else 0)
