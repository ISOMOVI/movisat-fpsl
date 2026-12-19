"""SO LEITURA: a lista de salas do chat do dono (121) -- so quem, se tem foto e tema; sem texto de mensagem."""
import sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import banco, chat
banco.abrir()
for eu in (121, 122):
    s = chat.salas(eu)
    print("== atendente", eu, "salas:", len(s))
    for l in s:
        print("  ", l.get("id"), l.get("tipo"), "| com:", l.get("com"), "| com_id:", l.get("com_id"), "| com_tem_foto:", l.get("com_tem_foto"), "| com_tema:", l.get("com_tema"), "| escondida:", l.get("escondida"))
    try:
        c = chat.com_quem_falar(eu)
        print("   com_quem_falar:", [(x.get("id"), x.get("nome"), sorted(k for k in x.keys())) for x in c][:3])
    except Exception as e:
        print("   com_quem_falar erro:", e)
