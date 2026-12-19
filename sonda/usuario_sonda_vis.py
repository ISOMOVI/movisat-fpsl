"""Usuario EFEMERO da sonda do Financeiro (18/12). So a PNL_1.4; vive o tempo da sonda e e apagado.
O token vai para /dev/shm/sonda_vis_1812/a.token (600); nunca e exibido."""
import os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco
LOGIN = "zz_sonda_vis_1812"; PASTA = "/dev/shm/sonda_vis_1812"; ARQ = PASTA + "/a.token"
banco.abrir()
def apagar():
    banco.executar("DELETE FROM tela_concedida WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (LOGIN,))
    banco.executar("DELETE FROM atendente WHERE login = %s", (LOGIN,))
    if os.path.exists(ARQ): os.remove(ARQ)
modo = os.environ.get("SONDA", "criar")
apagar()
if modo == "criar":
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    aid = banco.um("INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo) VALUES (%s, %s, %s, 'x', 'atendimento', true) RETURNING id",
                   ("Zz Sonda Visita", LOGIN, LOGIN + "@exemplo.invalid"))["id"]
    banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (aid, "PNL_1.4", aid))
    banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (aid, "PNL_1.1", aid))
    fd = os.open(ARQ, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write(auth.criar_token(LOGIN))
    print("usuario efemero criado, id", aid)
else:
    print("usuario efemero apagado; restam:", banco.um("SELECT count(*) AS n FROM atendente WHERE login = %s", (LOGIN,))["n"])
