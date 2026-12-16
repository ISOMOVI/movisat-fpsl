import subprocess
LINHA = "40 2 * * * /usr/bin/python3 /home/claude/fpsl_interno/deploy/backup.py >> /home/claude/logs/fpsl_interno_backup.log 2>&1"
atual = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
if "fpsl_interno/deploy/backup.py" in atual: print("cron ja tem a linha"); raise SystemExit
novo = atual.rstrip("\n") + "\n# 14/12/2026: backup diario do FPSL interno (banco + termos + checklist), 14 dias\n" + LINHA + "\n"
subprocess.run(["crontab", "-"], input=novo, text=True, check=True)
depois = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
print("linhas antes:", len(atual.splitlines()), "| depois:", len(depois.splitlines()), "| todas as antigas preservadas:", all(l in depois for l in atual.splitlines()))
