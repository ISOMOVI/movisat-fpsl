"""C1 (10/12/2026) — o CLIENTE do Financeiro: competência e placas, termos.

🔵 Mockups 1 e 2 APROVADOS por ele em 10/12 (*"mockups aprovados ... é para
hoje"*), pontos 4 e 5 do texto dele do Financeiro. A proposta aprovada está em
`Desktop\\propostas_financeiro_catalogo_101226.md` §"Proposta 1".

O QUE CADA NÚMERO É (e de onde vem -- nada inventado):
  · linhas da competência = toda linha da PLANILHA do cliente (`carteira_placa`)
    + toda placa do CONTRATO (`contrato_placa`) que a planilha não tem.
    🚨 "A planilha é a lei" (D25/D30): o VALOR só vem da planilha. O contrato
    não tem preço -- `contrato_item.valor_mensal` vazio em 6.463 de 6.463.
  · "cobrar" padrão = a linha é COBRÁVEL na competência (a mesma régua da
    `car_prefatura.linhas_da_planilha`: `COBRAVEL`, com valor, `encerra_em` não
    vencido). A marcação à mão (`car_cobrar_flag`) vale para a linha a partir da
    competência em que foi feita, até ser mudada -- a Proposta 1.3, com quem e
    quando.
  · saldo líquido (termos) = placas do contrato ainda dentro (ATIVA ou EM AVISO
    PRÉVIO, a situação que `contratos_eventos.situacao_das_placas` calcula). O
    par MOVISAT/INSTITUTO conta uma vez porque a chave é a placa.
  · entraram/saíram na competência = `carteira_ficha` ENTRA/SAI daquele mês,
    sem os anulados.
  · valor mensal = soma, em CENTAVOS INTEIROS, das linhas com "cobrar" ligado
    que têm valor. 🚨 `SUM` em texto perderia os centavos ("77,22" vira 77).

🆕 10/12: a marcação VALE NA COBRANÇA. `linhas_desligadas()` é a regra única:
`car_prefatura._desligadas` a chama, e a placa com "cobrar" desligado (da
competência marcada em diante) sai da pré-fatura, do lote e do cartão
Expectativa (`receita_leitura.cartoes`). Sem a tabela, nada muda.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import car_prefatura as prefatura
from . import contratos_eventos as ce

TABELA = "car_cobrar_flag"
NO_CONTRATO = ("ATIVA", "EM_AVISO_PREVIO")
ENTRADA = ("ENTRA", "UPGRADE")
SAIDA = ("SAI", "RESCINDE")
PAR = ("MOVISAT", "INSTITUTO")

TIPOS = {
    "CONTRATO": "Contrato", "CONTRATO_NOVO": "Contrato", "ADITIVO": "Aditivo",
    "RESCISAO": "Rescisão", "RESSARCIMENTO_RESCISAO": "Ressarcimento / rescisão",
    "SUBSTITUICAO": "Substituição", "TRANSFERENCIA": "Transferência",
    "UPGRADE": "Upgrade", "SEM_ARQUIVO": "Sem arquivo",
    "EMPRESTIMO_TESTE": "Empréstimo / teste",
}
RESERVA = {
    "nao_existe_na_ctr": ("Na planilha, fora do contrato", "aviso"),
    "sem_placa": ("Linha da planilha sem placa", "aviso"),
    "chassi": ("Chassi ou código na planilha", "aviso"),
    "rescindida": ("Rescindida no contrato", "aviso"),
    "substituida": ("Substituída no contrato", "aviso"),
    "em_aviso_previo": ("Em aviso prévio", "aviso"),
}
SO_CONTRATO = {
    "ATIVA": ("No contrato, fora da planilha", "aviso"),
    "EM_AVISO_PREVIO": ("Em aviso prévio", "aviso"),
    "RESCINDIDA": ("Rescindida", "neutro"),
    "SUBSTITUIDA": ("Substituída", "neutro"),
}
PLANILHA_FORA = {"ENCERRADA": "Encerrada", "CALADA": "Carnê terminado"}


class Recusa(Exception):
    """Pedido que não pode ser gravado; a frase vai para a tela."""


# ── a tabela da marcação ─────────────────────────────────────────────────────
def criar(conn) -> None:
    """Idempotente. 🚨 Em PRODUÇÃO quem chama é o script
    `scripts/criar_c1_cobrar_1012.py` (aplicado à mão); a rota NÃO cria."""
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {TABELA} (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj        TEXT    NOT NULL,
            -- A linha marcada: (numero, placa_chave, item) da planilha, ou
            -- ('', placa_chave, '') para a placa que só o contrato tem.
            numero      TEXT    NOT NULL DEFAULT '',
            placa_chave TEXT    NOT NULL DEFAULT '',
            item        TEXT    NOT NULL DEFAULT '',
            cobrar      INTEGER NOT NULL,
            -- 'AAAA-MM': vale desta competência em diante, até mudar.
            a_partir    TEXT    NOT NULL,
            motivo      TEXT,
            por         TEXT    NOT NULL,
            criado_em   TEXT    NOT NULL
        )""")
    conn.execute(f"""CREATE INDEX IF NOT EXISTS idx_{TABELA}_linha
                       ON {TABELA}(cnpj, numero, placa_chave, item)""")


def tem_tabela(conn) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABELA,)).fetchone())


def _tabela_existe(conn, nome) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone())


def _colunas(conn, tabela) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})")}


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _texto(c):
    """centavos inteiros -> '1080,00' (o formato que a tela já formata)."""
    if c is None:
        return None
    s = str(abs(c)).rjust(3, "0")
    return ("-" if c < 0 else "") + s[:-2] + "," + s[-2:]


# ── leituras ─────────────────────────────────────────────────────────────────
def _marcacoes(conn, cnpj, competencia) -> dict:
    """A marcação vigente na competência, por linha: a mais recente com
    `a_partir` <= competência."""
    if not tem_tabela(conn):
        return {}
    saida: dict = {}
    for num, k, item, cobrar, a_partir, por, em, motivo in conn.execute(
            f"""SELECT numero, placa_chave, item, cobrar, a_partir, por, criado_em, motivo
                  FROM {TABELA} WHERE cnpj = ? AND a_partir <= ?
                 ORDER BY a_partir, id""", (cnpj, competencia)):
        saida[(num, k, item)] = {"cobrar": bool(cobrar), "a_partir": a_partir,
                                 "por": por, "em": em, "motivo": motivo}
    return saida


def _ficha(conn, cnpj) -> list:
    """ENTRA/SAI da planilha do cliente, sem anulados nem anulações."""
    if not _tabela_existe(conn, "carteira_ficha"):
        return []
    linhas = conn.execute(
        """SELECT id, numero, placa_chave, item, acao, competencia, anula_id
             FROM carteira_ficha WHERE cnpj = ?""", (cnpj,)).fetchall()
    anulados = {r[6] for r in linhas if r[6] is not None}
    return [r for r in linhas
            if r[6] is None and r[0] not in anulados and r[4] in ("ENTRA", "SAI")]


def _eventos_do_contrato(conn, cnpj) -> tuple[list, list]:
    """(termos ordenados, eventos válidos) do cliente."""
    termos = [dict(zip(("id", "numero", "empresa", "tipo", "assinado"), r)) for r in conn.execute(
        """SELECT id, numero, empresa, tipo, assinado FROM contrato_termo
            WHERE cnpj = ?""", (cnpj,))]
    # o MOVISAT antes do INSTITUTO de mesmo número (o par conta no MOVISAT)
    termos.sort(key=lambda t: (ce._ordem(t), (t["empresa"] or "").upper() != "MOVISAT", t["id"]))
    cols = _colunas(conn, "contrato_evento")
    corrige = "e.corrige_evento_id" if "corrige_evento_id" in cols else "NULL"
    evs = conn.execute(
        f"""SELECT e.id, e.termo_id, e.placa_chave, e.placa_texto, e.acao, {corrige}
              FROM contrato_evento e JOIN contrato_termo t ON t.id = e.termo_id
             WHERE t.cnpj = ?""", (cnpj,)).fetchall()
    anulados = {r[5] for r in evs if r[5] is not None}
    sem_placa = getattr(ce, "_SEM_PLACA", {""})
    validos = [r for r in evs if r[4] != "ANULA" and r[0] not in anulados
               and (r[2] or "") not in sem_placa]
    return termos, validos


def _nome(conn, cnpj):
    r = conn.execute("SELECT nome FROM contrato_cliente WHERE cnpj = ?", (cnpj,)).fetchone()
    return r[0] if r else None


def competencia(conn, cnpj: str, comp: str) -> dict:
    """A aba Competência do cliente: o resumo numa linha e as placas."""
    marc = _marcacoes(conn, cnpj, comp)
    ficha = _ficha(conn, cnpj)
    entrou_linha, saiu_linha, entrou_placa = {}, {}, {}
    entraram, sairam = set(), set()
    for _id, num, k, item, acao, c, _a in ficha:
        chave = (num, k or "", item or "")
        if acao == "ENTRA":
            entrou_linha[chave] = min(entrou_linha.get(chave, c), c)
            if k:
                entrou_placa[k] = min(entrou_placa.get(k, c), c)
            if c == comp:
                entraram.add(chave)
        else:
            saiu_linha[chave] = max(saiu_linha.get(chave, c), c)
            if c == comp:
                sairam.add(chave)

    contrato = {k: {"texto": t, "situacao": s, "termo": tv} for k, t, s, tv in conn.execute(
        """SELECT placa_chave, placa_texto, situacao, termo_vigente
             FROM contrato_placa WHERE cnpj = ?""", (cnpj,))}
    termos, evs = _eventos_do_contrato(conn, cnpj)
    num_do_termo = {t["id"]: t["numero"] for t in termos}
    saiu_por = {}
    for _id, tid, k, _t, acao, _c in evs:
        if acao in SAIDA:
            saiu_por[k] = num_do_termo.get(tid)
    id_do_numero = {}
    for t in termos:
        id_do_numero.setdefault(str(t["numero"]), t["id"])

    linhas = []
    na_planilha = set()
    tem_carteira = _tabela_existe(conn, "carteira_placa")
    cols = _colunas(conn, "carteira_placa") if tem_carteira else set()
    encerra = "encerra_em" if "encerra_em" in cols else "NULL"
    rows = conn.execute(
        f"""SELECT id, numero, placa_chave, placa_texto, item, valor_vigente, situacao,
                   reservado_motivo, {encerra}
              FROM carteira_placa WHERE cnpj = ? ORDER BY numero, placa_texto, id""",
        (cnpj,)).fetchall() if tem_carteira else []
    inicio = comp + "-01"
    for lid, num, k, texto, item, valor, sit, res, enc in rows:
        k, item = k or "", item or ""
        na_planilha.add(k)
        centavos = prefatura._centavos(valor)
        cobravel = (sit == "COBRAVEL" and centavos is not None
                    and (enc is None or enc >= inicio))
        no_ct = contrato.get(k) if k else None
        if cobravel:
            rotulo, tom = RESERVA.get(res) or (("Ativa", "ok") if no_ct else
                                               ("Na planilha, fora do contrato", "aviso"))
        elif sit == "COBRAVEL":
            rotulo, tom = ("Encerrada", "neutro") if enc else ("Sem valor na planilha", "aviso")
        else:
            rotulo, tom = PLANILHA_FORA.get(sit, sit.capitalize()), "neutro"
        chave = (num, k, item)
        m = marc.get(chave)
        linhas.append({
            "origem": "planilha", "id": lid, "numero": num, "placa_chave": k, "item": item,
            "placa": texto or "(sem placa)", "termo": num,
            "termo_id": id_do_numero.get(str(num)),
            "situacao": rotulo, "tom": tom,
            "entrou": entrou_linha.get(chave) or (entrou_placa.get(k) if k else None),
            "saiu": None if cobravel else (saiu_linha.get(chave) or (enc[:7] if enc else None)),
            "valor": _texto(centavos) if cobravel else None,
            "valor_centavos": centavos if cobravel else None,
            "padrao": cobravel,
            "cobrar": m["cobrar"] if m else cobravel,
            "marcacao": m, "fonte": "planilha",
            "dentro": (cobravel or bool(no_ct and no_ct["situacao"] in NO_CONTRATO)
                       or bool(m and m["cobrar"])),
        })
    for k, p in sorted(contrato.items(), key=lambda x: x[1]["texto"] or ""):
        if k in na_planilha:
            continue
        rotulo, tom = SO_CONTRATO.get(p["situacao"], (p["situacao"], "neutro"))
        m = marc.get(("", k, ""))
        linhas.append({
            "origem": "contrato", "id": None, "numero": "", "placa_chave": k, "item": "",
            "placa": p["texto"], "termo": p["termo"],
            "termo_id": id_do_numero.get(str(p["termo"])),
            "situacao": rotulo, "tom": tom,
            "entrou": entrou_placa.get(k),
            "saiu": None if p["situacao"] in NO_CONTRATO else (
                ("termo " + str(saiu_por[k])) if saiu_por.get(k) else None),
            "valor": None, "valor_centavos": None,
            "padrao": False,
            "cobrar": m["cobrar"] if m else False,
            "marcacao": m, "fonte": "contrato",
            "dentro": p["situacao"] in NO_CONTRATO or bool(m and m["cobrar"]),
        })

    ligadas = [l for l in linhas if l["cobrar"]]
    soma = sum(l["valor_centavos"] or 0 for l in ligadas)
    numeros = sorted({str(l["termo"]) for l in linhas if l["termo"]},
                     key=lambda n: ce._ordem({"numero": n}))
    return {
        "cnpj": cnpj, "nome": _nome(conn, cnpj), "competencia": comp,
        "resumo": {
            "saldo_liquido": sum(1 for p in contrato.values() if p["situacao"] in NO_CONTRATO),
            "entraram": len(entraram),
            "sairam": len(sairam),
            "com_cobrar": len(ligadas),
            "com_cobrar_sem_valor": sum(1 for l in ligadas if l["valor_centavos"] is None),
            "valor": _texto(soma) if any(l["valor_centavos"] is not None for l in ligadas) else None,
            "valor_centavos": soma,
        },
        "contratos": numeros,
        "placas": linhas,
        "marcacao_disponivel": tem_tabela(conn),
    }


def gravar_marcacao(conn, cnpj: str, comp: str, *, numero, placa_chave, item,
                    cobrar: bool, por: str, motivo: str | None = None) -> dict:
    """Liga/desliga "cobrar" numa linha DESTE cliente, a partir de `comp`.
    Devolve a linha relida. Mesmo estado que o vigente = nada gravado."""
    if not tem_tabela(conn):
        raise Recusa("a marcação \"cobrar\" ainda não foi instalada nesta base")
    numero, placa_chave, item = str(numero or ""), str(placa_chave or ""), str(item or "")
    doc = competencia(conn, cnpj, comp)
    alvo = next((l for l in doc["placas"] if (l["numero"], l["placa_chave"], l["item"])
                 == (numero, placa_chave, item)), None)
    if not alvo:
        raise Recusa("esta linha não é deste cliente")
    gravou = False
    if alvo["cobrar"] != bool(cobrar):
        conn.execute(
            f"""INSERT INTO {TABELA} (cnpj, numero, placa_chave, item, cobrar, a_partir,
                                      motivo, por, criado_em)
                VALUES (?,?,?,?,?,?,?,?,?)""",
            (cnpj, numero, placa_chave, item, 1 if cobrar else 0, comp,
             (motivo or "").strip() or None, por, _agora()))
        gravou = True
    doc = competencia(conn, cnpj, comp)
    linha = next(l for l in doc["placas"] if (l["numero"], l["placa_chave"], l["item"])
                 == (numero, placa_chave, item))
    return {"gravou": gravou, "linha": linha, "resumo": doc["resumo"]}


def historico_marcacao(conn, cnpj: str, numero, placa_chave, item) -> list:
    if not tem_tabela(conn):
        return []
    return [dict(zip(("cobrar", "a_partir", "motivo", "por", "em"), (bool(r[0]),) + r[1:]))
            for r in conn.execute(
                f"""SELECT cobrar, a_partir, motivo, por, criado_em FROM {TABELA}
                     WHERE cnpj = ? AND numero = ? AND placa_chave = ? AND item = ?
                     ORDER BY id DESC""",
                (cnpj, str(numero or ""), str(placa_chave or ""), str(item or "")))]


def linhas_desligadas(conn, comp: str) -> set:
    """(cnpj, numero, placa_chave, item) com "cobrar" DESLIGADO à mão em
    `comp` -- para a pré-fatura respeitar a marcação quando for ligada a ela."""
    if not tem_tabela(conn):
        return set()
    vigente: dict = {}
    for cnpj, num, k, item, cobrar in conn.execute(
            f"""SELECT cnpj, numero, placa_chave, item, cobrar FROM {TABELA}
                 WHERE a_partir <= ? ORDER BY a_partir, id""", (comp,)):
        vigente[(cnpj, num, k, item)] = bool(cobrar)
    return {k for k, v in vigente.items() if not v}


# ── a aba Termos ─────────────────────────────────────────────────────────────
def _montar_termos(conn, cnpj):
    termos, evs = _eventos_do_contrato(conn, cnpj)
    pos = {t["id"]: i for i, t in enumerate(termos)}
    entrou, saiu = {}, {}
    texto = {}
    for _id, tid, k, t, acao, _c in evs:
        texto.setdefault(k, t)
        if acao in ENTRADA:
            entrou.setdefault(tid, set()).add(k)
        elif acao in SAIDA:
            saiu.setdefault(tid, set()).add(k)
    # o par MOVISAT/INSTITUTO de mesmo número: o INSTITUTO aponta para o MOVISAT
    por_numero: dict = {}
    for t in termos:
        if (t["empresa"] or "").upper() in PAR:
            por_numero.setdefault(str(t["numero"]), {})[(t["empresa"] or "").upper()] = t
    par_de, gemeo = {}, {}
    for d in por_numero.values():
        if "MOVISAT" in d and "INSTITUTO" in d:
            par_de[d["INSTITUTO"]["id"]] = d["MOVISAT"]["id"]
            gemeo[d["MOVISAT"]["id"]] = d["INSTITUTO"]["id"]
    car = {}
    if _tabela_existe(conn, "car_contrato"):
        car = {r[0]: {"situacao": r[1], "motivo": r[2], "divergencia": r[3]} for r in conn.execute(
            "SELECT termo_id, situacao, motivo, divergencia FROM car_contrato WHERE cnpj = ?", (cnpj,))}
    numero_de = {t["id"]: t["numero"] for t in termos}
    info = {}
    for t in termos:
        tid = t["id"]
        ids = {tid} | ({gemeo[tid]} if tid in gemeo else set())
        dentro = set().union(*(entrou.get(i, set()) for i in ids))
        saidas = {}
        for k in dentro:
            for u in termos:
                if pos[u["id"]] > pos[tid] and u["id"] not in ids and k in saiu.get(u["id"], set()):
                    saidas[k] = u["numero"]
        info[tid] = {"termo": t, "entraram": dentro, "saidas": saidas,
                     "saldo": dentro - set(saidas)}
    return termos, info, par_de, car, numero_de, texto


def termos(conn, cnpj: str) -> dict:
    lista, info, par_de, car, numero_de, _ = _montar_termos(conn, cnpj)
    saida = []
    for t in lista:
        tid = t["id"]
        c = car.get(tid, {})
        par = par_de.get(tid)
        saida.append({
            "termo_id": tid, "numero": t["numero"], "empresa": t["empresa"],
            "tipo": TIPOS.get((t["tipo"] or "").upper(), (t["tipo"] or "—").replace("_", " ").capitalize()),
            "assinado": bool(t["assinado"]),
            "situacao": c.get("situacao"), "motivo": c.get("motivo"),
            "divergencia": c.get("divergencia"),
            "placas": 0 if par else len(info[tid]["saldo"]),
            "par_de": par, "par_numero": numero_de.get(par) if par else None,
        })
    return {"cnpj": cnpj, "nome": _nome(conn, cnpj), "termos": saida}


def termo(conn, cnpj: str, termo_id: int, comp: str) -> dict:
    lista, info, par_de, car, numero_de, texto = _montar_termos(conn, cnpj)
    if termo_id not in info:
        raise Recusa("este termo não é deste cliente")
    base = par_de.get(termo_id, termo_id)
    i = info[base]
    t = info[termo_id]["termo"]
    doc = competencia(conn, cnpj, comp)
    por_placa: dict = {}
    for l in doc["placas"]:
        if l["placa_chave"]:
            por_placa.setdefault(l["placa_chave"], []).append(l)
    placas = []
    for k in sorted(i["entraram"], key=lambda x: texto.get(x) or x):
        ls = por_placa.get(k) or [{"placa": texto.get(k) or k, "situacao": "—", "tom": "neutro",
                                    "cobrar": False, "valor": None, "valor_centavos": None,
                                    "numero": "", "placa_chave": k, "item": "", "entrou": None,
                                    "marcacao": None, "fonte": "contrato"}]
        for l in ls:
            placas.append({**l, "saiu_termo": i["saidas"].get(k)})
    no_saldo = [p for p in placas if p["placa_chave"] in i["saldo"] and p["cobrar"]]
    soma = sum(p["valor_centavos"] or 0 for p in no_saldo)
    com_valor = any(p["valor_centavos"] is not None for p in no_saldo)
    return {
        "termo_id": termo_id, "numero": t["numero"], "empresa": t["empresa"],
        "tipo": TIPOS.get((t["tipo"] or "").upper(), (t["tipo"] or "—").replace("_", " ").capitalize()),
        "par_de": par_de.get(termo_id), "par_numero": numero_de.get(par_de.get(termo_id)),
        "competencia": comp,
        "entraram": len(i["entraram"]),
        "sairam": len(i["saidas"]),
        "sairam_por": sorted({str(n) for n in i["saidas"].values()},
                             key=lambda n: ce._ordem({"numero": n})),
        "saldo": len(i["saldo"]),
        "valor": _texto(soma) if com_valor else None,
        "placas": placas,
    }
