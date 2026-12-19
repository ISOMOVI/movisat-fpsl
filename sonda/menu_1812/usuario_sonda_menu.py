"""Usuario EFEMERO da sonda do menu lateral (18/12). Vive o tempo da sonda e e apagado.
Recebe as telas que existem em tela_concedida (para o menu ter itens) e a foto de um colega
(so o CAMINHO, o arquivo nao e tocado). O token vai para /dev/shm/sonda_menu_1812/a.token (600)."""
import os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco
LOGIN = "zz_sonda_menu_1812"; PASTA = "/dev/shm/sonda_menu_1812"; ARQ = PASTA + "/a.token"
banco.abrir()
def apagar():
    banco.executar("DELETE FROM tela_concedida WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (LOGIN,))
    banco.executar("DELETE FROM preferencia_atendente WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (LOGIN,))
    banco.executar("DELETE FROM atendente WHERE login = %s", (LOGIN,))
    if os.path.exists(ARQ): os.remove(ARQ)
modo = os.environ.get("SONDA", "criar")
apagar()
if modo == "criar":
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    foto = None if os.environ.get("FOTO") == "0" else banco.um("SELECT foto FROM atendente WHERE id = 124")["foto"]
    aid = banco.um("INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo, foto) VALUES (%s, %s, %s, 'x', 'atendimento', true, %s) RETURNING id",
                   ("Zz Sonda Menu", LOGIN, LOGIN + "@exemplo.invalid", foto))["id"]
    for r in banco.varios("SELECT DISTINCT codigo_tela FROM tela_concedida"):
        banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (aid, r["codigo_tela"], aid))
    fd = os.open(ARQ, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write(auth.criar_token(LOGIN))
    print("usuario efemero criado, id", aid)
else:
    print("usuario efemero apagado; restam:", banco.um("SELECT count(*) AS n FROM atendente WHERE login = %s", (LOGIN,))["n"])
