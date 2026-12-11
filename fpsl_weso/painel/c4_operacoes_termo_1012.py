"""O termo na mesma linha do Histórico de operação (C4, mockup 5, 10/12/2026).

🔵 Dele, 10/12: *"o caminho para pegar os dados de termo é pela OS e o
histórico delas que contém o termo detalhado na descrição"*. Mockups aprovados
no mesmo dia.

SÓ LEITURA DE TABELA LOCAL -- nenhuma ida ao Harmonit (a tela abre 100 rodadas).

De onde vem cada coluna:
- placas que ENTRAM / SAEM: as OS operacionais que a própria rodada criou
  (`operacoes_passo`, etapa 4), pelo rótulo gravado e pelo perfil;
- valor por placa, adicionais e cobranças únicas: os itens da OS FINANCEIRA do
  termo -- a mesma lista que a descrição dela traz ("FINANCEIRO — TERMO X |
  placas | itens: …", `operacoes_os.montar_financeira`) -- lidos do
  `os_historico.materiais_json`. Medido em 10/12: 87 de 88 financeiras estão lá.

🚨 SEM DADO É None, NUNCA ZERO. Rodada sem financeira, ou financeira que o
`os_historico` ainda não viu, devolve None -- a tela mostra "—". Zero diria
"não tem adicional", que ninguém mediu.
"""
from __future__ import annotations

import json
import re
import sqlite3

from . import operacoes_config as cfg

# Perfis em que TODA placa da rodada entra ou sai do contrato.
ENTRA = frozenset({"contrato_novo", "aditivo", "transferencia_novo_titular"})
SAI = frozenset({"rescisao", "transferencia_antigo_titular"})

_ACAO_CRIADA = ("criado", "criado_incompleto")
_FINANCEIRA = "(financeira)"
_TRANSFERE = re.compile(r"transfere para o contrato\s+(\S+)", re.I)
_ADICIONAL = re.compile(r"^\s*adicional mensal\s*:\s*", re.I)
_MENSALIDADE = re.compile(r"^\s*mensalidade\b\s*\+?\s*", re.I)
# Só "Mensalidade" SOZINHA é o valor da placa. "Mensalidade + Sinal 4G" vale
# R$ 5,00 em produção (10/12): é o 4G, adicional -- não o plano. Medido nas 230
# rodadas: a mensalidade da placa nunca vem na OS (o preço está na planilha).
# Recorrentes que não trazem "mensal" no nome (medido nas 87 financeiras).
_RECORRENTES = {"central 24 horas": "Central 24 horas",
                "plataforma videotelemetria": "Plataforma videotelemetria"}


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def classificar_itens(itens: list[dict]) -> dict:
    """Itens da OS financeira -> valor por placa, adicionais, cobranças únicas.

    Item de valor zero e "ENTREGA OS" não entram em nada.
    """
    valor_placa = None
    adicionais: list[dict] = []
    unicas: list[dict] = []
    for i in itens:
        nome = " ".join(str(i.get("descricao") or "").split())
        valor = _num(i.get("valor"))
        qtd = _num(i.get("quantidade"))
        qtd = int(qtd) if qtd == int(qtd) else qtd
        if valor <= 0 or not nome:
            continue
        if _ADICIONAL.match(nome):
            adicionais.append({"descricao": _ADICIONAL.sub("", nome), "valor": valor, "quantidade": qtd})
        elif _MENSALIDADE.match(nome):
            resto = _MENSALIDADE.sub("", nome)
            if resto:
                adicionais.append({"descricao": resto, "valor": valor, "quantidade": qtd})
            elif valor_placa is None:
                valor_placa = valor
        elif nome.lower() in _RECORRENTES:
            adicionais.append({"descricao": _RECORRENTES[nome.lower()], "valor": valor, "quantidade": qtd})
        elif i.get("cobrar"):
            unicas.append({"descricao": nome, "valor": valor, "quantidade": qtd})
    return {"valor_por_placa": valor_placa, "adicionais": adicionais, "cobrancas_unicas": unicas}


def _sem_dup(placas: list[dict]) -> list[dict]:
    vistos, saida = set(), []
    for p in placas:
        if p["placa"] not in vistos:
            vistos.add(p["placa"])
            saida.append(p)
    return saida


def _placas(perfil: str, oss: list[tuple[str, str]]) -> tuple[list[dict], list[dict]]:
    entram, saem = [], []
    for placa, rotulo in oss:
        r = (rotulo or "").strip()
        m = _TRANSFERE.search(r)
        if m:
            entram.append({"placa": placa, "contrato": m.group(1)})
            saem.append({"placa": placa})
        elif r.lower().startswith("instala") and perfil == "substituicao":
            entram.append({"placa": placa})
        elif r.lower().startswith("retirada") or r.lower().startswith("rescis"):
            saem.append({"placa": placa})
        elif perfil in ENTRA:
            entram.append({"placa": placa})
        elif perfil in SAI:
            saem.append({"placa": placa})
    return _sem_dup(entram), _sem_dup(saem)


def _rotulo(perfil: str) -> str:
    p = cfg.PERFIS.get(perfil) or {}
    return p.get("label") or perfil or "—"


def linhas(conn: sqlite3.Connection, limite: int = 100) -> list[dict]:
    """As rodadas mais recentes, cada uma com os dados do termo na linha."""
    conn.row_factory = sqlite3.Row
    lotes = conn.execute("""
        SELECT l.lote, l.criado_em, l.usuario, l.perfil, l.termo, l.documento,
               (SELECT COUNT(*) FROM operacoes_passo p
                 WHERE p.lote = l.lote AND p.acao = 'falhou') AS falhas
          FROM operacoes_lote l
         ORDER BY l.criado_em DESC LIMIT ?""", (int(limite),)).fetchall()
    if not lotes:
        return []
    ids = [r["lote"] for r in lotes]
    marca = ",".join("?" * len(ids))
    passos: dict[str, list] = {}
    for p in conn.execute(f"""
            SELECT lote, placa_gravada, descricao, id_externo FROM operacoes_passo
             WHERE lote IN ({marca}) AND etapa = 4 AND acao IN ('criado', 'criado_incompleto')
             ORDER BY id""", ids):
        passos.setdefault(p["lote"], []).append(p)

    fin_ids = [p["id_externo"] for ps in passos.values() for p in ps
               if p["placa_gravada"] == _FINANCEIRA and p["id_externo"]]
    financeiras: dict[int, sqlite3.Row] = {}
    cols = {r[1] for r in conn.execute("PRAGMA table_info(os_historico)")}
    if fin_ids and {"os_id", "materiais_json"} <= cols:
        m2 = ",".join("?" * len(fin_ids))
        for o in conn.execute(f"SELECT os_id, numero_os, materiais_json FROM os_historico"
                              f" WHERE os_id IN ({m2})", fin_ids):
            financeiras[o["os_id"]] = o

    nomes: dict[str, str] = {}
    docs = sorted({r["documento"] for r in lotes if r["documento"]})
    tem_cliente = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                               " AND name='contrato_cliente'").fetchone()
    if docs and tem_cliente:
        m3 = ",".join("?" * len(docs))
        nomes = {r["cnpj"]: r["nome"] for r in conn.execute(
            f"SELECT cnpj, nome FROM contrato_cliente WHERE cnpj IN ({m3})", docs)}

    saida = []
    for r in lotes:
        ps = passos.get(r["lote"], [])
        oss = [(p["placa_gravada"], p["descricao"]) for p in ps
               if p["placa_gravada"] and p["placa_gravada"] != _FINANCEIRA]
        entram, saem = _placas(r["perfil"] or "", oss)
        # ⚠️ 2 rodadas em produção têm DUAS financeiras: soma os itens de todas.
        achadas = [financeiras[p["id_externo"]] for p in ps
                   if p["placa_gravada"] == _FINANCEIRA and p["id_externo"] in financeiras]
        itens = None
        for a in achadas:
            try:
                itens = (itens or []) + json.loads(a["materiais_json"] or "[]")
            except ValueError:
                pass
        achada = achadas[0] if achadas else None
        dados = (classificar_itens(itens) if itens is not None
                 else {"valor_por_placa": None, "adicionais": None, "cobrancas_unicas": None})
        perfil = r["perfil"] or ""
        saida.append({
            "lote": r["lote"],
            "criado_em": r["criado_em"],
            "usuario": r["usuario"],
            "perfil": perfil,
            "operacao": _rotulo(perfil),
            "termo": r["termo"] or None,
            "cliente": nomes.get(r["documento"]) if r["documento"] else None,
            "entram": entram,
            "saem": saem,
            "sentido": "sai" if perfil in SAI else ("entra" if perfil in ENTRA else None),
            "financeira_os": achada["numero_os"] if achada is not None else None,
            "falhas": r["falhas"],
            **dados,
        })
    return saida
