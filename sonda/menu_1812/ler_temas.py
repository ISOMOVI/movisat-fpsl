"""SO LEITURA: o tema de cada atendente ativo hoje, e as linhas gravadas da chave de tema."""
import sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import banco, tema
banco.abrir()
ids = [r["id"] for r in banco.varios("SELECT id FROM atendente WHERE ativo ORDER BY id")]
print("CHAVE:", tema.CHAVE, "| do_dia:", tema.do_dia(tema.hoje()))
for r in banco.varios("SELECT atendente_id, valor, atualizado_em FROM preferencia_atendente WHERE chave = %s ORDER BY atendente_id", (tema.CHAVE,)):
    print("gravado", r["atendente_id"], r["valor"], r["atualizado_em"])
dv = tema.de_varios(ids)
nomes = {r["id"]: (r["nome"], r["foto"] is not None) for r in banco.varios("SELECT id, nome, foto FROM atendente WHERE ativo")}
for i in ids:
    print(i, nomes[i][0], "| foto:", nomes[i][1], "| ativo():", tema.ativo(i), "| de_varios:", dv.get(i))
