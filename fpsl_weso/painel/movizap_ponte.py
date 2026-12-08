# -*- coding: utf-8 -*-
"""A ponte de leitura para o MoviZap. 2026-12-03.

🔵 **DELE, 03/12:** *"a tela de interno deve ser baseada no Movizap -- ajuste e
cruze os dados"*. E a decisão 2 do plano: *"FPSL lê MoviZap por ponte de
leitura — D1 não cai: MoviZap não se mexe, só se lê"*.

🚨 **SÓ LEITURA, E A CHAVE É A MESMA DA OUTRA PONTE** (`PONTE_FPSL_SEGREDO`, já
no `.env` dos dois lados). Até 03/12 a ponte corria num sentido só: o MoviZap
chamava o FPSL (`fpsl_ponte.py` lá). Este é o sentido de volta.

🚨 **PONTE CAÍDA NÃO ESTOURA A TELA, E TAMBÉM NÃO MENTE.** Ela devolve
`ligada: False` com o motivo, e a tela mostra a lista do FPSL dizendo que o
cruzamento não foi feito. As duas alternativas são piores: estourar tira do ar
uma tela que tem dado próprio, e devolver lista vazia afirmaria que ninguém
trabalha no atendimento.

⚠️ **A CHAVE DO CRUZAMENTO É O E-MAIL, e isso foi MEDIDO**, não escolhido por
gosto. 📏 Em 03/12, nas 9 contas do painel do FPSL contra os 11 atendentes do
MoviZap: **e-mail casa 9 de 9**; **login casa 7 de 9** — `admin` do FPSL é
`owner` no MoviZap, e `Karla` é `financeiro`. Cruzar por login perderia os dois.
"""
from __future__ import annotations

import logging

from ..config import settings

log = logging.getLogger(__name__)

# 🚨 DO `settings`, NAO DE `os.environ`. O `.env` do FPSL e carregado pelo
# pydantic e **nao** e exportado para o processo: `os.environ.get` devolveria
# `None` mesmo com a linha no arquivo, e a ponte diria "nao configurada" para
# sempre -- um defeito calado atras de outro.
#
# ⚠️ Lidos por FUNCAO, nao em constante de modulo: constante congela o valor no
# import e um `.env` corrigido exigiria reiniciar para ser visto. Aqui basta a
# proxima chamada.
def _base() -> str:
    return (getattr(settings, "movizap_base_url", "") or "").rstrip("/")


def _segredo() -> str:
    return getattr(settings, "ponte_fpsl_segredo", "") or ""

# 🚨 Teto de espera curto. Esta é uma chamada de rede dentro do desenho de uma
# tela de cadastro: se o MoviZap estiver lento, a tela do FPSL tem de aparecer
# sem ele, não ficar girando. Foi exatamente a queixa dele em 03/12 -- *"está
# travado"* -- sobre uma tela que não tinha nem ponte.
TIMEOUT = 4.0


def configurada() -> bool:
    """Se não há endereço ou segredo, a ponte está desligada -- e quem desenha
    a tela precisa poder dizer isso em vez de tentar e falhar."""
    return bool(_base() and _segredo())


def _norm(v) -> str | None:
    s = str(v or "").strip().lower()
    return s or None


def atendentes() -> dict:
    """As pessoas do MoviZap. **Nunca estoura**: devolve `ligada` + `motivo`.

    O formato é sempre o mesmo, ponte de pé ou não, para a tela não ter dois
    caminhos de desenho -- dois caminhos é como nasce a tela que mente num
    deles.
    """
    vazio = {"ligada": False, "atendentes": [], "total": 0, "ativos": 0}
    if not configurada():
        return {**vazio, "motivo": "a ponte com o MoviZap não está "
                                   "configurada neste servidor "
                                   "(MOVIZAP_BASE_URL e PONTE_FPSL_SEGREDO)"}
    try:
        import httpx
        r = httpx.get(f"{_base()}/api/ponte-fpsl/atendentes",
                      headers={"X-Ponte-Key": _segredo()},
                      timeout=TIMEOUT)
    except Exception as e:                       # rede, DNS, timeout
        log.warning("ponte MoviZap indisponível: %s", e)
        return {**vazio, "motivo": f"o MoviZap não respondeu ({type(e).__name__})"}
    if r.status_code == 401:
        # ⚠️ Motivo que diz o que fazer. 401 aqui é quase sempre .env desigual.
        return {**vazio, "motivo": "o MoviZap recusou a chave da ponte "
                                   "(os dois .env estão iguais?)"}
    if r.status_code == 404:
        # Foi o caso de 07 e 08/12, até a rota voltar ao ar do outro lado.
        # Dizer "404" seria jogar o código na cara de quem olha.
        return {**vazio, "motivo": "a rota de leitura ainda não existe no "
                                   "MoviZap"}
    if r.status_code != 200:
        return {**vazio, "motivo": f"o MoviZap respondeu {r.status_code}"}
    try:
        d = r.json()
    except Exception:
        return {**vazio, "motivo": "o MoviZap respondeu algo que não é JSON"}
    lista = d.get("atendentes") or []
    return {"ligada": True, "atendentes": lista, "total": len(lista),
            "ativos": sum(1 for p in lista if p.get("ativo")),
            "motivo": None}


def acessos(atendente_id: int, dias: int = 30) -> dict:
    """🆕 08/12: entrada e última atividade por dia + MicroSIP de UMA pessoa do
    MoviZap (`/api/ponte-fpsl/atendentes/{id}/acessos`). Mesmo contrato de
    erro de `atendentes()`: nunca estoura, devolve `ligada` + `motivo`."""
    vazio = {"ligada": False, "dias": [], "microsip": None}
    if not configurada():
        return {**vazio, "motivo": "a ponte com o MoviZap não está configurada"}
    try:
        import httpx
        r = httpx.get(f"{_base()}/api/ponte-fpsl/atendentes/{int(atendente_id)}/acessos",
                      params={"dias": max(1, min(int(dias or 30), 90))},
                      headers={"X-Ponte-Key": _segredo()}, timeout=TIMEOUT)
    except Exception as e:
        log.warning("ponte MoviZap (acessos) indisponível: %s", e)
        return {**vazio, "motivo": f"o MoviZap não respondeu ({type(e).__name__})"}
    if r.status_code != 200:
        return {**vazio, "motivo": f"o MoviZap respondeu {r.status_code}"}
    try:
        d = r.json()
    except Exception:
        return {**vazio, "motivo": "o MoviZap respondeu algo que não é JSON"}
    return {"ligada": True, "dias": d.get("dias") or [], "microsip": d.get("microsip"),
            "motivo": None}


def cruzar(pessoas: list[dict], mz: dict) -> dict:
    """Junta conta do FPSL com atendente do MoviZap, **pelo e-mail**.

    Devolve `{"pessoas", "so_no_movizap", "achados"}`. Cada pessoa do FPSL
    ganha a chave `movizap`, que é `None` quando não casou.

    🚨 **OS DESENCONTROS SÃO O VALOR DA TELA, não o seu defeito.** A primeira
    medição, em 03/12, achou dois na base de verdade:
      1. 📏 **duas contas do FPSL com o MESMO e-mail** — `Caio` e `Thiago`
         ambas em `thiago@movisat.com.br`. Pelo e-mail as duas apontam o mesmo
         atendente, e o `Caio` do MoviZap (`caio@...`, inativo) fica sem par.
      2. 📏 **2 atendentes só no MoviZap**: `Fabio` (inativo) e `Relison`
         (ATIVO, sem conta no FPSL).
    Esconder isso faria a tela parecer certa. Ela nomeia cada caso.
    """
    por_email: dict = {}
    for a in mz.get("atendentes") or []:
        e = _norm(a.get("email"))
        if e:
            por_email.setdefault(e, []).append(a)

    usados, achados = set(), []
    # Quantas contas do FPSL apontam cada e-mail: é o que revela a duplicata.
    quantas = {}
    for p in pessoas:
        e = _norm(p.get("email"))
        if e:
            quantas[e] = quantas.get(e, 0) + 1

    for p in pessoas:
        e = _norm(p.get("email"))
        casou = (por_email.get(e) or [None])[0] if e else None
        p["movizap"] = casou
        if casou:
            usados.add(casou.get("id"))
        if not e:
            achados.append({"tipo": "sem e-mail", "quem": p.get("login"),
                            "detalhe": "a conta do painel não tem e-mail, "
                                       "então não há como cruzar"})
        elif not casou and mz.get("ligada"):
            achados.append({"tipo": "sem atendente", "quem": p.get("login"),
                            "detalhe": f"{e} não existe no MoviZap"})
        if e and quantas.get(e, 0) > 1:
            achados.append({"tipo": "e-mail repetido", "quem": p.get("login"),
                            "detalhe": f"{quantas[e]} contas do painel usam "
                                       f"{e}; o cruzamento aponta a mesma "
                                       f"pessoa para todas"})
        # ⚠️ Ativo de um lado e não do outro é o caso que dá acesso indevido ou
        # tira acesso devido, e passa calado nas duas telas separadas.
        if casou and bool(p.get("ativo")) != bool(casou.get("ativo")):
            achados.append({
                "tipo": "estado diferente", "quem": p.get("login"),
                "detalhe": ("ativo no FPSL e inativo no MoviZap"
                            if p.get("ativo")
                            else "inativo no FPSL e ativo no MoviZap")})

    so_mz = [a for a in (mz.get("atendentes") or [])
             if a.get("id") not in usados]
    for a in so_mz:
        achados.append({"tipo": "só no MoviZap", "quem": a.get("login"),
                        "detalhe": ("atende no MoviZap e não tem conta no "
                                    "painel do FPSL")})
    return {"pessoas": pessoas, "so_no_movizap": so_mz, "achados": achados}
