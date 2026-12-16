"""Usuario EFEMERO da sonda de navegador (14/12). Nasce com as 3 telas do Operacional concedidas, vive o tempo da sonda e e apagado.
Uso: python - criar | apagar   (o token vai para /dev/shm/sonda_ope.token, 600; nunca e exibido)
"""
import os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco
LOGIN = "zz_sonda_ope_1412"; ARQ = "/dev/shm/sonda_ope.token"
banco.abrir()
def apagar():
    banco.executar("DELETE FROM tela_concedida WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (LOGIN,))
    banco.executar("DELETE FROM atendente WHERE login = %s", (LOGIN,))
    if os.path.exists(ARQ): os.remove(ARQ)
modo = os.environ.get("SONDA", "criar")
apagar()
if modo == "criar":
    aid = banco.um("INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo) VALUES (%s, %s, %s, 'x', 'atendimento', true) RETURNING id",
                   ("Zz Sonda Operacional", LOGIN, LOGIN + "@movisat.com.br"))["id"]
    for cod in ("OPE_1.1", "OPE_2.1", "OPE_3.1"):
        banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (aid, cod, aid))
    fd = os.open(ARQ, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write(auth.criar_token(LOGIN))
    print("usuario efemero criado, id", aid)
else:
    print("usuario efemero apagado; restam:", banco.um("SELECT count(*) AS n FROM atendente WHERE login = %s", (LOGIN,))["n"])
