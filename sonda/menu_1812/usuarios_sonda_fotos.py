"""Dois usuarios EFEMEROS da sonda das fotos (18/12): A (com a foto de um colega -- so o CAMINHO, o arquivo
nao e tocado) e B (sem foto, perfil admin para ver Cadastro > Atendentes). Vivem o tempo da sonda.
Tokens em /dev/shm/sonda_fotos_1812/{a,b}.token (600); ids em ids.json. Nunca exibidos."""
import json, os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco
PASTA = "/dev/shm/sonda_fotos_1812"
LOGINS = {"a": "zz_sonda_foto_a_1812", "b": "zz_sonda_foto_b_1812"}
banco.abrir()
def apagar():
    for login in LOGINS.values():
        banco.executar("DELETE FROM tela_concedida WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (login,))
        banco.executar("DELETE FROM preferencia_atendente WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (login,))
        banco.executar("DELETE FROM atendente WHERE login = %s", (login,))
    for f in ("a.token", "b.token", "ids.json"):
        p = os.path.join(PASTA, f)
        if os.path.exists(p): os.remove(p)
apagar()
if os.environ.get("SONDA", "criar") == "criar":
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    foto = banco.um("SELECT foto FROM atendente WHERE id = 124")["foto"]
    ids = {}
    for k, login in LOGINS.items():
        ids[k] = banco.um(
            "INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo, foto) VALUES (%s, %s, %s, 'x', %s, true, %s) RETURNING id",
            ("Zz Sonda " + k.upper(), login, login + "@exemplo.invalid", "admin" if k == "b" else "atendimento",
             foto if k == "a" else None))["id"]
        for r in banco.varios("SELECT DISTINCT codigo_tela FROM tela_concedida"):
            banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                           (ids[k], r["codigo_tela"], ids[k]))
        fd = os.open(os.path.join(PASTA, k + ".token"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write(auth.criar_token(login))
    fd = os.open(os.path.join(PASTA, "ids.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(ids, f)
    print("usuarios efemeros criados:", ids)
else:
    print("usuarios efemeros apagados; restam:",
          banco.um("SELECT count(*) AS n FROM atendente WHERE login = ANY(%s)", (list(LOGINS.values()),))["n"])
