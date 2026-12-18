"""Usuarios EFEMEROS da sonda de celular de 17/12 (chat interno e e-mail). Uso: SONDA=criar|conferir|apagar
Os tokens vao para /dev/shm (600) e nunca sao exibidos. Tudo o que a sonda cria e apagado em `apagar`."""
import json
import os
import sys

sys.path.insert(0, "/home/claude/movizap_painel")
from movizap import auth, banco

LOGINS = ("zz_sonda_cel_a_1712", "zz_sonda_cel_b_1712")
PASTA = "/dev/shm/sonda_cel_1712"
banco.abrir()


def ids():
    return [r["id"] for r in banco.varios("SELECT id FROM atendente WHERE login = ANY(%s) ORDER BY login", (list(LOGINS),))]


def apagar():
    meus = ids()
    if meus:
        banco.executar("DELETE FROM figurinha WHERE atendente_id = ANY(%s)", (meus,))
        salas = [r["sala_id"] for r in banco.varios("SELECT DISTINCT sala_id FROM chat_membro WHERE atendente_id = ANY(%s)", (meus,))]
        for s in salas:
            outros = banco.um("SELECT count(*) AS n FROM chat_membro WHERE sala_id = %s AND NOT (atendente_id = ANY(%s))", (s, meus))["n"]
            assert outros == 0, f"sala {s} tem gente de verdade: nao apago"
            arquivos = [r["caminho"] for r in banco.varios("SELECT caminho FROM midia WHERE sala_id = %s", (s,))]
            banco.executar("DELETE FROM chat_mensagem WHERE sala_id = %s", (s,))
            banco.executar("DELETE FROM midia WHERE sala_id = %s", (s,))
            banco.executar("DELETE FROM chat_sala WHERE id = %s", (s,))
            for a in arquivos:
                if a and os.path.exists(a):
                    os.remove(a)
        banco.executar("DELETE FROM tela_concedida WHERE atendente_id = ANY(%s)", (meus,))
        banco.executar("DELETE FROM atendente WHERE id = ANY(%s)", (meus,))
    for nome in ("a.token", "b.token", "ids.json"):
        if os.path.exists(os.path.join(PASTA, nome)):
            os.remove(os.path.join(PASTA, nome))


modo = os.environ.get("SONDA", "criar")
if modo == "conferir":
    meus = ids()
    print("figurinhas salvas pelos efemeros:", banco.varios(
        "SELECT f.atendente_id, f.midia_id, f.origem_mensagem_id IS NULL AS sem_origem FROM figurinha f WHERE f.atendente_id = ANY(%s)", (meus,)))
elif modo == "criar":
    apagar()
    os.makedirs(PASTA, exist_ok=True)
    criados = {}
    for letra, login in zip("ab", LOGINS):
        aid = banco.um("INSERT INTO atendente (nome, login, email, senha_hash, perfil, ativo) VALUES (%s, %s, %s, 'x', 'atendimento', true) RETURNING id",
                       ("Zz Sonda Celular " + letra.upper(), login, login + "@movisat.com.br"))["id"]
        for cod in ("ATD_6.1", "EML_1.1"):
            banco.executar("INSERT INTO tela_concedida (atendente_id, codigo_tela, concedida_por) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (aid, cod, aid))
        fd = os.open(os.path.join(PASTA, letra + ".token"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(auth.criar_token(login))
        criados[letra] = aid
    with open(os.path.join(PASTA, "ids.json"), "w") as f:
        json.dump(criados, f)
    print("efemeros criados:", criados)
else:
    apagar()
    print("efemeros apagados; restam:", len(ids()))
