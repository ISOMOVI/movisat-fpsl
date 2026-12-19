"""Usuarios EFEMEROS da sonda de Compras como aba do Financeiro (18/12). SONDA=criar|apagar
A: PNL_1.4 + PNL_1.6 + PNL_1.7 (ve o Financeiro inteiro) · B: so PNL_1.7. Tokens em /dev/shm (600), nunca exibidos."""
import os, sys
sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco
PASTA = "/dev/shm/sonda_cmp_1812"
USU = {"a": ("zz_sonda_cmp_a_1812", ("PNL_1.4", "PNL_1.6", "PNL_1.7")),
       "b": ("zz_sonda_cmp_b_1812", ("PNL_1.7",))}
banco.abrir()
def apagar():
    logins = [l for l, _ in USU.values()]
    banco.executar("DELETE FROM tela_concedida WHERE atendente_id IN (SELECT id FROM atendente WHERE login = ANY(%s))", (logins,))
    banco.executar("DELETE FROM atendente WHERE login = ANY(%s)", (logins,))
    for k in USU:
        p = os.path.join(PASTA, k + ".token")
        if os.path.exists(p): os.remove(p)
if os.environ.get("SONDA", "criar") == "criar":
    apagar()
    os.makedirs(PASTA, mode=0o700, exist_ok=True)
    for k, (login, telas) in USU.items():
        aid = banco.um("INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo) VALUES (%s, %s, %s, 'x', 'atendimento', true) RETURNING id",
                       ("Zz Sonda Compras " + k.upper(), login, login + "@exemplo.invalid"))["id"]
        for cod in telas:
            banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (aid, cod, aid))
        fd = os.open(os.path.join(PASTA, k + ".token"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write(auth.criar_token(login))
    print("usuarios efemeros criados")
else:
    apagar()
    print("usuarios efemeros apagados; restam:", banco.um("SELECT count(*) n FROM atendente WHERE login LIKE 'zz_sonda_cmp_%%'")["n"])
