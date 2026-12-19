"""Card de teste da Visita Improdutiva para a sonda ver na coluna (18/12). CARD=criar | apagar."""
import os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import banco, visita_improdutiva as vi
banco.abrir()
NOME = "Zz Teste Visita 1812 sonda"
def apagar():
    ids = [r["id"] for r in banco.varios("""SELECT s.id FROM formulario_solicitacao s JOIN formulario f ON f.id = s.formulario_id
        WHERE f.codigo = 'VISITA_IMPRODUTIVA' AND s.valores->>'CONTACT_NAME' LIKE 'Zz Teste Visita 1812%%'""")]
    if ids:
        banco.executar("DELETE FROM pipeline_card WHERE solicitacao_id = ANY(%s)", (ids,))
        banco.executar("DELETE FROM formulario_solicitacao WHERE id = ANY(%s)", (ids,))
    return len(ids)
if os.environ.get("CARD") == "criar":
    apagar()
    r = vi.abrir([99918101, 99918102], "cliente ausente no horario combinado", "Zz Pastelaria Velasco", {"id": None, "nome": NOME})
    print("card de teste criado:", r["card_id"])
else:
    print("cards de teste apagados:", apagar(), "| restam:", banco.um("""SELECT count(*) n FROM formulario_solicitacao s JOIN formulario f ON f.id=s.formulario_id
        WHERE f.codigo='VISITA_IMPRODUTIVA'""")["n"])
