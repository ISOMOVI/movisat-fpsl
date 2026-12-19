"""Dois usuarios EFEMEROS para a prova NO AR das fotos (18/12): A e B, ambos SEM foto (A sobe a propria
durante a prova, na pasta dele). Tokens em /dev/shm/sonda_fotos_vivo/{a,b}.token (600); ids em ids.json.
Ao apagar: remove o arquivo de foto de A/B, se houver, e a pasta vazia dele."""
import json, os, pathlib, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco
PASTA = "/dev/shm/sonda_fotos_vivo"
LOGINS = {"a": "zz_sonda_fvivo_a_1812", "b": "zz_sonda_fvivo_b_1812"}
banco.abrir()


def apagar():
    for login in LOGINS.values():
        l = banco.um("SELECT id, foto FROM atendente WHERE login = %s", (login,))
        if l and l["foto"]:
            f = pathlib.Path(l["foto"])
            f.unlink(missing_ok=True)
            if f.parent.name == str(l["id"]) and f.parent.exists() and not any(f.parent.iterdir()):
                f.parent.rmdir()
        banco.executar("DELETE FROM tela_concedida WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (login,))
        banco.executar("DELETE FROM preferencia_atendente WHERE atendente_id IN (SELECT id FROM atendente WHERE login = %s)", (login,))
        banco.executar("DELETE FROM atendente WHERE login = %s", (login,))
    for f in ("a.token", "b.token", "ids.json"):
        p = os.path.join(PASTA, f)
        if os.path.exists(p): os.remove(p)


if os.environ.get("SONDA", "criar") == "criar":
    apagar()
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    ids = {}
    for k, login in LOGINS.items():
        ids[k] = banco.um(
            "INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo, foto) VALUES (%s, %s, %s, 'x', %s, true, NULL) RETURNING id",
            ("Zz Sonda " + k.upper(), login, login + "@exemplo.invalid", "admin" if k == "b" else "atendimento"))["id"]
        for r in banco.varios("SELECT DISTINCT codigo_tela FROM tela_concedida"):
            banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                           (ids[k], r["codigo_tela"], ids[k]))
        fd = os.open(os.path.join(PASTA, k + ".token"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write(auth.criar_token(login))
    fd = os.open(os.path.join(PASTA, "ids.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(ids, f)
    print("usuarios efemeros criados:", ids)
else:
    ids = None
    apagar()
    print("usuarios efemeros apagados; restam:",
          banco.um("SELECT count(*) AS n FROM atendente WHERE login = ANY(%s)", (list(LOGINS.values()),))["n"])
