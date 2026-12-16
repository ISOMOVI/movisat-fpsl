# -*- coding: utf-8 -*-
"""Leitura apenas: cruza os chips e rastreadores SEM código (planilha da WESO, no FPSL interno) com o cadastro do Harmonit.
Roda com o venv do FPSL atual (cliente do Harmonit). Grava um JSON com o resultado por veículo; não altera nada."""
import asyncio
import json
import re
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, "/home/claude/fpsl_weso")
from fpsl_weso import harmonit_client as h  # noqa: E402
from fpsl_weso.painel import estoque  # noqa: E402

SAIDA = sys.argv[1]
dig = lambda s: re.sub(r"\D", "", str(s or ""))


async def main():
    await h.start_harmonit_client()
    try:
        d = await estoque.ler_harmonit()
        ops, _ = estoque._lista(await h.harmonit_get("/Operadora/ObterOperadoras", {"skip": 0, "take": 100}))
    finally:
        await h.stop_harmonit_client()
    nome_op = {o["id"]: o["descricao"] for o in ops}
    nome_op[0] = "(sem operadora no Harmonit)"
    por_iccid = {dig(c.get("numeroChip")): c for c in d["chips"] if dig(c.get("numeroChip"))}
    por_linha = {dig(c.get("numeroLinha"))[-11:]: c for c in d["chips"] if len(dig(c.get("numeroLinha"))) >= 10}
    por_serie = {str(r.get("equipamento") or "").strip(): r for r in d["rastreadores"] if r.get("equipamento")}

    n = sqlite3.connect("file:/home/claude/fpsl_interno/dados/fpsl_interno.db?mode=ro", uri=True)
    chips = n.execute("""SELECT e.veiculo_id, e.chip_operadora, e.chip_iccid, e.chip_numero FROM equipamento_instalado e
                          JOIN cliente_veiculo v ON v.id = e.veiculo_id WHERE v.situacao = 'ATIVO' AND e.chip_codigo IS NULL""").fetchall()
    res_chip, tab = {}, {}
    for vid, op, iccid, linha in chips:
        c = por_iccid.get(dig(iccid)) or por_linha.get(dig(linha)[-11:] if len(dig(linha)) >= 10 else "x")
        rot = (op or "").strip() or "(sem operadora)"
        como = "achado pelo ICCID" if dig(iccid) in por_iccid else "achado pela linha" if c else "não achado no Harmonit"
        opid = c.get("operadoraId") if c else None
        tab.setdefault(rot, Counter())[(como, nome_op.get(opid, opid) if c else "—")] += 1
        if c:
            res_chip[vid] = opid
    print("== CHIPS sem código, por operadora da planilha → operadora no Harmonit")
    for rot, cnt in sorted(tab.items(), key=lambda kv: -sum(kv[1].values())):
        print(f"  {rot} ({sum(cnt.values())}):")
        for (como, o), q in cnt.most_common(8):
            print(f"      {q:4d}  {como} → {o}")

    rast = n.execute("""SELECT e.veiculo_id, e.rastreador_modelo, e.rastreador_serie FROM equipamento_instalado e
                         JOIN cliente_veiculo v ON v.id = e.veiculo_id WHERE v.situacao = 'ATIVO' AND e.rastreador_codigo IS NULL""").fetchall()
    res_rast, tabr = {}, {}
    for vid, modelo, serie in rast:
        r = por_serie.get(str(serie or "").strip())
        tabr.setdefault(modelo or "(sem modelo)", Counter())[(r.get("modeloEquipamento"), r.get("modeloEquipamentoId")) if r else ("não achado pela série", None)] += 1
        if r:
            res_rast[vid] = r.get("modeloEquipamentoId")
    print("\n== RASTREADORES sem código, por modelo da planilha → modelo no Harmonit (pela série)")
    for modelo, cnt in tabr.items():
        print(f"  {modelo} ({sum(cnt.values())}): {dict((str(k), v) for k, v in cnt.items())}")
    json.dump({"chip_operadora_por_veiculo": res_chip, "modelo_por_veiculo": res_rast}, open(SAIDA, "w"))
    print("\nresultado por veículo gravado em", SAIDA)


asyncio.run(main())
