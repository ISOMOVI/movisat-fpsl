import os, secrets
p = os.path.expanduser("~/fpsl_interno/.chave")
if os.path.exists(p): print("chave ja existe (mantida)")
else:
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f: f.write(secrets.token_urlsafe(48))
    print("chave criada (600), sem exibir")
