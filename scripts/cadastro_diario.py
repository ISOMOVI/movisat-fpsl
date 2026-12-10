"""O Cadastro do FPSL se atualiza sozinho (09/12/2026, mescla 2.2a).

Recarrega o espelho `harmonit_clientes` (só leitura do ERP) e roda a
semeadura de `cadastro_empresa` -- os MESMOS dois passos dos botões
"Atualizar espelho" e "Preencher do que já se sabe" da tela Cadastros, chamados
pelas mesmas funções das rotas. Ficha editada à mão continua preservada.

🔵 Dele, 09/12: o botão "Preencher do que já se sabe" sai quando a mescla
rodar -- a base passa a se atualizar sozinha. Por isso este script vira cron.

⚠️ Espelho que falha NÃO roda a semeadura: semear sobre espelho velho só
reescreveria o mesmo dado, e o erro tem de aparecer no log.

Uso: venv/bin/python scripts/cadastro_diario.py   (cron 05:20 e 17:20)
"""
import asyncio
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fpsl_weso.harmonit_client import start_harmonit_client  # noqa: E402
from fpsl_weso.painel.routers import cadastros_router as R  # noqa: E402

ROTINA = {"login": "rotina-cadastro"}


async def rodar(com_espelho: bool = True) -> dict:
    saida: dict = {}
    if com_espelho:
        await start_harmonit_client()
        saida["espelho"] = await R.atualizar_espelho(usuario=ROTINA)
    saida["semeadura"] = await R.semear_empresas(usuario=ROTINA)
    return saida


if __name__ == "__main__":
    print(json.dumps(asyncio.run(rodar()), ensure_ascii=False, default=str)[:2000])
