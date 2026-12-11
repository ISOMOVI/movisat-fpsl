"""Varredura PARA TRÁS das OS do Harmonit (10/12/2026) — só LEITURA no Harmonit.

🔵 Dele, 10/12: *"pode rodar o scan sim"* e *"o caminho para pegar os dados de
termo é pela OS e o histórico delas, que contém o termo detalhado na descrição"*.
Serve ao pareamento (as 52 das 60 placas sem prova e as 291 sem par): dá a OS
DATADA de cada movimento de placa desde 09/2024.

🚨 NÃO TOCA NO `os_historico` NEM NO `os_scan_checkpoint` do FPSL: eles alimentam
a varredura de 5 min (para FRENTE) e o painel da Operação — mexer neles faria a
varredura de lá voltar para trás. Grava num ARQUIVO À PARTE
(`data/os_historico_antigo.db`), com a DESCRIÇÃO inteira (é onde o termo
detalhado está) e o termo já extraído pelo `termo_da_descricao` do FPSL.

⚠️ RITMO SEGURO (o pool do Harmonit cai sob carga): uma leitura a cada 1,5 s,
só das 20:00 às 06:00 (Brasília), no máximo 900 por noite; para no disjuntor
aberto do Harmonit ou depois de 5 falhas seguidas. Retoma de onde parou (o menor
número lido fica no próprio arquivo). Faixa: 16449 descendo até 13000.

Uso (cron 20:05):  venv/bin/python scripts/varrer_os_para_tras_1012.py
                   --forcar  ignora o horário (teste de 1-2 leituras com --max)
"""
import argparse
import asyncio
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fastapi import HTTPException  # noqa: E402

from fpsl_weso import harmonit_client  # noqa: E402
from fpsl_weso.termo_da_os import termo_da_descricao  # noqa: E402

AQUI = ZoneInfo("America/Sao_Paulo")
ARQ = RAIZ / "data" / "os_historico_antigo.db"
TOPO, FUNDO = 16449, 13000
PAUSA_S = 1.5
FALHAS_MAX = 5


def abrir() -> sqlite3.Connection:
    c = sqlite3.connect(ARQ)
    c.execute("""CREATE TABLE IF NOT EXISTS os_antiga (
        numero_os INTEGER PRIMARY KEY, existe INTEGER NOT NULL, lida_em TEXT NOT NULL,
        os_id INTEGER, tipo INTEGER, problema INTEGER, produto_id INTEGER,
        cliente_id INTEGER, data_previsao TEXT, status INTEGER, status_str TEXT,
        situacao_id INTEGER, termo TEXT, descricao TEXT, oficinas TEXT, materiais TEXT)""")
    c.execute("CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT)")
    return c


def proximo(c: sqlite3.Connection) -> int:
    r = c.execute("SELECT MIN(numero_os) FROM os_antiga").fetchone()[0]
    return (r - 1) if r else TOPO


def no_horario() -> bool:
    h = datetime.now(AQUI).hour
    return h >= 20 or h < 6


def log(msg: str) -> None:
    print(f"{datetime.now(AQUI):%Y-%m-%d %H:%M:%S}  {msg}", flush=True)


async def rodar(maximo: int, forcar: bool) -> int:
    c = abrir()
    n = proximo(c)
    if n < FUNDO:
        log(f"CONCLUÍDO: a faixa {TOPO}..{FUNDO} já foi toda lida. Nada a fazer.")
        return 0
    if not forcar and not no_horario():
        log("fora do horário (20:00–06:00); nada feito")
        return 0
    await harmonit_client.start_harmonit_client()
    lidas = existentes = falhas = 0
    try:
        while n >= FUNDO and lidas < maximo:
            if not forcar and not no_horario():
                log("o horário acabou; retomo amanhã")
                break
            if harmonit_client.estado()["aberto"]:
                log(f"disjuntor do Harmonit ABERTO: paro (última OS lida {n + 1})")
                break
            agora = datetime.now(AQUI).isoformat(timespec="seconds")
            try:
                r = await harmonit_client.harmonit_get(
                    "/OrdemServico/ObterOrdemServicoPorNumero", params={"numeroOs": n})
                # o MESMO desembrulho do `os_scan_router._unwrap`
                d = r.get("data") if (isinstance(r, dict) and r.get("data")) else r
                d = d[0] if isinstance(d, list) else d
                falhas = 0
            except HTTPException as e:
                # o MESMO critério do `os_scan_router._eh_nao_encontrada`: só a
                # frase do Harmonit conta como "não existe"; timeout/502 é falha.
                txt = str(getattr(e, "detail", "")).lower()
                if "não encontrada" in txt or "nao encontrada" in txt:
                    d = None
                    falhas = 0
                else:
                    falhas += 1
                    log(f"OS {n}: falha {e.status_code} ({falhas}/{FALHAS_MAX})")
                    if falhas >= FALHAS_MAX:
                        log("5 falhas seguidas: paro por hoje")
                        break
                    time.sleep(PAUSA_S * 4)
                    continue
            if d:
                existentes += 1
                c.execute("""INSERT OR REPLACE INTO os_antiga VALUES
                    (?,1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    n, agora, d.get("id"), d.get("tipo"), d.get("problema"),
                    d.get("produtoId"), d.get("parceiro") or d.get("clienteId"),
                    d.get("dataPrevisao"), d.get("status"), d.get("statusStr"),
                    d.get("situacaoId"), termo_da_descricao(d.get("descricao")),
                    d.get("descricao"), json.dumps(d.get("oficina") or [], ensure_ascii=False),
                    json.dumps(d.get("materiais") or [], ensure_ascii=False)))
            else:
                c.execute("INSERT OR REPLACE INTO os_antiga (numero_os, existe, lida_em) "
                          "VALUES (?,0,?)", (n, agora))
            c.commit()
            lidas += 1
            n -= 1
            time.sleep(PAUSA_S)
    finally:
        await harmonit_client.stop_harmonit_client()
        c.close()
    log(f"rodada: {lidas} leituras ({existentes} OS existentes); próxima: {n}; "
        f"faltam {max(0, n - FUNDO + 1)}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=900)
    ap.add_argument("--forcar", action="store_true")
    a = ap.parse_args()
    sys.exit(asyncio.run(rodar(a.max, a.forcar)))
