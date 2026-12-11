# -*- coding: utf-8 -*-
"""O CARD QUE NASCE NA ETAPA CERTA — lado do FPSL (10/12/2026).

🔵 **DELE, 10/12 (D21):** *"os cards já nasçam nas etapas devidas e se tiver
disparos automáticos, 5 seg depois do card nascer, já dispara também — isso
deve ser em código e não em rotina"*.

Duas chamadas ao MoviZap, pela mesma chave da ponte (`PONTE_FPSL_SEGREDO`):

  1. `GET /api/ponte-fpsl/etapa-inicial` — o MAPA tipo de OS (problema do
     Harmonit) -> etapa do Painel OP. O mapa MORA NO MOVIZAP (Configurações ›
     Disparos Operação), porque é lá que se decide o fluxo do painel.
  2. `POST /api/ponte-fpsl/nascimento` — "a OS N nasceu na etapa X". O
     MoviZap registra o nascimento (uma vez por OS) e, se a etapa tem disparo
     ligado, manda o aviso ao cliente 5 s depois — no código dele, sem cron.

🚨 **A GERAÇÃO NUNCA ESPERA NEM CAI POR CAUSA DO MOVIZAP.** As duas funções
nunca levantam. MoviZap fora do ar = a OS nasce em 16487, como sempre nasceu,
e nenhum aviso sai. É a mesma régua da `movizap_ponte`: ponte caída não
estoura a tela.

🚨 **SÓ A OPERACIONAL QUE NASCERIA EM 16487.** A financeira e os perfis que já
escolhem outra situação ficam como estão: o mapa troca o PADRÃO, não a escolha.

⚠️ AS DUAS GERAÇÕES (Operações e Gerar OS) chamam ESTE módulo, e só ele: a
geração nasceu duas vezes, e a regra não pode nascer duas vezes também.
"""
from __future__ import annotations

import logging
import time

from . import movizap_ponte
from .operacoes_config import SITUACAO_NOVA_ID

log = logging.getLogger(__name__)

# Curto: está dentro da geração de OS, que tem caixa de progresso.
TIMEOUT = 3.0
# O mapa muda pouco; um lote de 30 OS não precisa perguntar 30 vezes.
CACHE_S = 60
_CACHE: dict = {"em": 0.0, "mapa": None}


def _limpar_cache() -> None:
    _CACHE["em"], _CACHE["mapa"] = 0.0, None


async def mapa_de_etapas() -> dict[int, int]:
    """`problema_id` -> etapa. Vazio quando a ponte não está configurada ou o
    MoviZap não respondeu (e aí tudo nasce em 16487). Nunca levanta."""
    if not movizap_ponte.configurada():
        return {}
    agora = time.monotonic()
    if _CACHE["mapa"] is not None and agora - _CACHE["em"] < CACHE_S:
        return _CACHE["mapa"]
    try:
        import httpx
        async with httpx.AsyncClient(timeout=TIMEOUT) as c:
            r = await c.get(f"{movizap_ponte._base()}/api/ponte-fpsl/etapa-inicial",
                            headers={"X-Ponte-Key": movizap_ponte._segredo()})
        if r.status_code != 200:
            log.warning("etapa inicial: o MoviZap respondeu %s", r.status_code)
            return {}
        mapa = {int(k): int(v) for k, v in (r.json().get("mapa") or {}).items()}
    except Exception as e:  # noqa: BLE001 -- rede, DNS, JSON torto
        log.warning("etapa inicial: MoviZap indisponível (%s); OS nasce em %s",
                    type(e).__name__, SITUACAO_NOVA_ID)
        return {}
    _CACHE["em"], _CACHE["mapa"] = agora, mapa
    return mapa


async def aplicar_etapa_inicial(op: dict) -> None:
    """Troca a situação PADRÃO (16487) pela etapa do mapa, no próprio `op`.
    Não mexe em financeira nem em quem já veio com outra situação."""
    if op.get("eh_financeira") or op.get("situacao_id") != SITUACAO_NOVA_ID:
        return
    try:
        problema = int(op.get("problema_id") or 0)
    except (TypeError, ValueError):
        return
    etapa = (await mapa_de_etapas()).get(problema)
    if etapa:
        op["situacao_id"] = etapa


async def avisar_nascimento(op: dict, os_id, numero) -> bool:
    """Diz ao MoviZap que a OS nasceu. Devolve se ele recebeu. Nunca levanta."""
    if not numero or op.get("eh_financeira") or not movizap_ponte.configurada():
        return False
    corpo = {"numero_os": int(numero), "os_id": int(os_id) if os_id else None,
             "situacao_id": int(op.get("situacao_id") or SITUACAO_NOVA_ID),
             "problema_id": int(op["problema_id"]) if op.get("problema_id") else None}
    try:
        import httpx
        async with httpx.AsyncClient(timeout=TIMEOUT) as c:
            r = await c.post(f"{movizap_ponte._base()}/api/ponte-fpsl/nascimento",
                             json=corpo,
                             headers={"X-Ponte-Key": movizap_ponte._segredo()})
        if r.status_code != 200:
            log.warning("nascimento da OS %s: o MoviZap respondeu %s",
                        numero, r.status_code)
            return False
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("nascimento da OS %s: MoviZap indisponível (%s)",
                    numero, type(e).__name__)
        return False
