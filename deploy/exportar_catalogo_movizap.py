"""Exporta o catálogo de itens do MoviZap (`catalogo_item`) para um JSON que o FPSL interno clona.

Roda com o venv do MoviZap, dentro de ~/movizap_painel (é o processo que lê o `.env` dele):
    cd ~/movizap_painel && ./venv/bin/python ~/fpsl_interno/deploy/exportar_catalogo_movizap.py
SÓ LÊ. Não imprime dado: só a contagem.
"""
import json, os, sys
sys.path.insert(0, os.getcwd())
from movizap import banco, catalogo

banco.abrir()
try:
    # 15/12: o item do estoque É o produto do catálogo; a classificação e a operadora do chip vão junto.
    itens = banco.varios("""SELECT c.codigo, c.nome, c.tipo, c.cobranca, c.unidade, c.preco_centavos, c.valor_patrimonial_centavos,
                                    c.harmonit_id, c.harmonit_tipo, c.ativo, t.nome AS estoque_tipo, g.nome AS estoque_grupo,
                                    s.nome AS estoque_subgrupo, i.harmonit_operadora_id, i.harmonit_modelo_id
                               FROM catalogo_item c
                               LEFT JOIN estoque_item i ON i.catalogo_id = c.id
                               LEFT JOIN estoque_subgrupo s ON s.id = i.subgrupo_id
                               LEFT JOIN estoque_grupo g ON g.id = s.grupo_id
                               LEFT JOIN estoque_tipo t ON t.id = g.tipo_id
                              ORDER BY c.id""")
finally:
    banco.fechar()
destino = os.path.expanduser("~/fpsl_interno/entrada/catalogo_movizap.json")
with open(destino, "w", encoding="utf-8") as f:
    json.dump(itens, f, ensure_ascii=False, default=str)
os.chmod(destino, 0o600)
print("itens do catálogo exportados:", len(itens), "· ativos:", sum(1 for i in itens if i["ativo"]), "· com id do Harmonit:", sum(1 for i in itens if i["harmonit_id"]),
      "· itens do estoque:", sum(1 for i in itens if i["estoque_tipo"]))
