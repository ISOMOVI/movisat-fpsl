"""Clona para o FPSL interno as bases de apoio da OS. Idempotente: substitui a cópia.

    cd ~/fpsl_interno && ./venv/bin/python deploy/clonar_bases.py
🚨 O FPSL atual é aberto SÓ PARA LEITURA (`mode=ro`). Não lê `config` nem segredo.
O catálogo vem de `entrada/catalogo_movizap.json` (ver `exportar_catalogo_movizap.py`).
"""
import json, os, sqlite3, sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from fpsl_interno import amarracao, nucleo, bases

atual = sqlite3.connect("file:" + os.path.expanduser("~/fpsl_weso/data/fpsl.db") + "?mode=ro", uri=True)
con = nucleo.abrir(os.path.join(os.environ.get("FPSL_INTERNO_DADOS", os.path.join(RAIZ, "dados")), "fpsl_interno.db"))
bases.preparar(con)
agora = nucleo.agora()
so_digitos = lambda s: "".join(c for c in str(s or "") if c.isdigit()) or None

con.execute("DELETE FROM cliente_cadastro")
n = 0
for r in atual.execute("SELECT id, nome, nome_fantasia, codigo_cliente, situacao_desc, cnpj_cpf, ativo, cep, endereco, numero, bairro, cidade, uf, email, telefone FROM harmonit_clientes"):
    codigo = str(r[0])            # o código do cliente é o ID do cadastro de origem (o mesmo que a Operações usa); a coluna `codigo_cliente` de lá não é confiável (traz CEP em parte das linhas)
    con.execute("INSERT OR REPLACE INTO cliente_cadastro VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (codigo, r[0], (r[1] or "").strip() or "(sem nome)", (r[2] or "").strip() or None, so_digitos(r[5]), r[4], int(bool(r[6])), r[7], r[8], str(r[9] or "") or None, r[10], r[11], r[12], r[13], r[14], agora)); n += 1
print("clientes:", n)

con.execute("DELETE FROM tecnico")
n = con.executemany("INSERT INTO tecnico VALUES (?,?,?,?,?)", [(r[0], r[1], r[3], int(not r[2]), agora) for r in atual.execute("SELECT tecnico_id, nome, excluido, email FROM tecnicos")]).rowcount
print("técnicos:", n, "· ativos:", con.execute("SELECT count(*) FROM tecnico WHERE ativo=1").fetchone()[0])

con.execute("DELETE FROM vinculo_item")
n = con.executemany("INSERT INTO vinculo_item (id, nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, oculto, nas_duas, clonado_em) VALUES (?,?,?,?,?,?,?,?)", [tuple(r) + (agora,) for r in atual.execute("SELECT id, nome_contrato, harmonit_id, harmonit_tipo, harmonit_descricao, oculto, coalesce(nas_duas,0) FROM painel_vinculos_itens")]).rowcount
print("vínculos item do termo → produto:", n)

con.execute("DELETE FROM modelo_produto")
n = con.executemany("INSERT INTO modelo_produto (id, modelo_weso, harmonit_produto_id, harmonit_descricao, valor_patrimonial, clonado_em) VALUES (?,?,?,?,?,?)", [tuple(r) + (agora,) for r in atual.execute("SELECT id, modelo_weso, harmonit_produto_id, harmonit_descricao, valor_patrimonial FROM painel_modelos_produto")]).rowcount
print("modelos de rastreador → produto:", n)

arq = os.path.join(RAIZ, "entrada", "catalogo_movizap.json")
if os.path.exists(arq):
    itens = json.load(open(arq, encoding="utf-8"))
    con.execute("DELETE FROM produto")
    for i in itens:
        con.execute("INSERT OR REPLACE INTO produto (codigo, nome, tipo, cobranca, unidade, preco_cent, patrimonial_cent, harmonit_id, harmonit_tipo, ativo, clonado_em, "
                    "estoque_tipo, estoque_grupo, estoque_subgrupo, harmonit_operadora_id, harmonit_modelo_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (i["codigo"], i["nome"], i["tipo"], i["cobranca"], i["unidade"] or "un", i["preco_centavos"],
                     i["valor_patrimonial_centavos"], i["harmonit_id"], i["harmonit_tipo"], int(bool(i["ativo"])), agora,
                     i.get("estoque_tipo"), i.get("estoque_grupo"), i.get("estoque_subgrupo"), i.get("harmonit_operadora_id"), i.get("harmonit_modelo_id")))
    print("produtos do catálogo:", len(itens))
    sem = con.execute("SELECT count(*) FROM vinculo_item v WHERE v.harmonit_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM produto p WHERE p.harmonit_id=v.harmonit_id)").fetchone()[0]
    print("vínculos cujo produto NÃO está no catálogo:", sem)
else:
    print("catálogo: arquivo de entrada não encontrado; a tabela produto ficou como estava")
con.commit()

# ---- o vínculo é pelo CÓDIGO do catálogo (decisão dele, 14/12): cada vínculo e cada modelo recebe o código do item ----
con.execute("""UPDATE vinculo_item SET codigo = coalesce(
    (SELECT p.codigo FROM produto p WHERE p.harmonit_id = vinculo_item.harmonit_id AND p.harmonit_tipo = vinculo_item.harmonit_tipo ORDER BY p.ativo DESC LIMIT 1),
    (SELECT p.codigo FROM produto p WHERE p.harmonit_id = vinculo_item.harmonit_id ORDER BY p.ativo DESC LIMIT 1))""")
con.execute("UPDATE modelo_produto SET codigo = (SELECT p.codigo FROM produto p WHERE p.harmonit_id = modelo_produto.harmonit_produto_id ORDER BY p.ativo DESC LIMIT 1)")
con.commit()

# ---- 16/12 (dele, sobre os vínculos sem código: "crie como fez dos demais"): o vínculo sem id de origem acha o código
# pelo NOME do item no catálogo (sem acento, sem caixa). O nome do item criado é o próprio nome do contrato.
from deploy.itens_de_contrato import chave as _chave
_por_nome = {}
for _codigo, _nome in con.execute("SELECT codigo, nome FROM produto WHERE ativo = 1 ORDER BY (tipo = 'produto'), codigo"):
    _por_nome.setdefault(_chave(_nome), _codigo)
_n = 0
for _id, _nome in con.execute("SELECT id, nome_contrato FROM vinculo_item WHERE codigo IS NULL").fetchall():
    if _chave(_nome) in _por_nome:
        con.execute("UPDATE vinculo_item SET codigo = ? WHERE id = ?", (_por_nome[_chave(_nome)], _id)); _n += 1
con.commit()
print("vínculos que ganharam código pelo nome:", _n)

# ---- 15/12: o que o cliente tem (rastreador, chip, linha de contrato) recebe o código do INVENTÁRIO ----
# 16/12: o retrato do cruzamento com o Harmonit (chip a chip, série a série), se houver -- ver `deploy/cruzar_com_harmonit.py`
cruz = os.path.join(RAIZ, "entrada", "cruzamento_harmonit.json")
if os.path.exists(cruz):
    print("cruzamento com o Harmonit aplicado:", amarracao.aplicar_cruzamento(con, json.load(open(cruz, encoding="utf-8"))))
else:
    print("cruzamento com o Harmonit: arquivo não encontrado; valem só o nome do modelo e o da operadora")
r = amarracao.amarrar_equipamentos(con)
linhas_de_contrato = amarracao.amarrar_inventario(con)
con.commit()
print("itens do estoque (com classificação):", con.execute("SELECT count(*) FROM produto WHERE estoque_tipo IS NOT NULL").fetchone()[0])
print("veículos ativos:", r["veiculos_ativos"], "· sem equipamento indicado:", r["sem_equipamento"])
print("rastreadores com código do inventário:", r["rastreador_com_codigo"], "· sem código:", r["rastreador_sem_codigo"])
print("chips com código do inventário:", r["chip_com_codigo"], "· sem código:", r["chip_sem_codigo"])
print("linhas de contrato que ganharam código agora:", linhas_de_contrato)
um = lambda s: con.execute(s).fetchone()[0]
print("vínculos com código do catálogo:", um("SELECT count(*) FROM vinculo_item WHERE codigo IS NOT NULL"), "de", um("SELECT count(*) FROM vinculo_item"),
      "· ocultos (não vão à OS):", um("SELECT count(*) FROM vinculo_item WHERE oculto=1"))
for nome, hid, desc, oculto in con.execute("SELECT nome_contrato, harmonit_id, harmonit_descricao, oculto FROM vinculo_item WHERE codigo IS NULL ORDER BY oculto, nome_contrato"):
    print("   sem código:", nome, "| id de origem", hid, "|", desc, "| oculto" if oculto else "")
print("modelos de rastreador com código do catálogo:", um("SELECT count(*) FROM modelo_produto WHERE codigo IS NOT NULL"), "de", um("SELECT count(*) FROM modelo_produto"),
      "· sem produto na origem:", um("SELECT count(*) FROM modelo_produto WHERE harmonit_produto_id IS NULL"))
for modelo, hid in con.execute("SELECT modelo_weso, harmonit_produto_id FROM modelo_produto WHERE codigo IS NULL AND harmonit_produto_id IS NOT NULL ORDER BY 1"):
    print("   modelo sem código:", modelo, "| id de origem", hid)
