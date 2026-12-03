"""Leitura das duas abas novas do dinheiro: Financeiro e Cobrança. 2026-12-02.

Mockups aprovados por ele em 02/12. Spec: `Desktop\\Fin+Cont -Definitivo.md`
§5.2 (Financeiro, D19) e §5.4 (Cobrança, D16/D20).

🚨 AS DUAS ABAS SÃO DE LEITURA. Nenhuma função aqui escreve. A Cobrança
**assume** a rotina de inadimplência e ela **continua desligada**: o
interruptor aparece na tela e quem o liga é ele.

🚨 QUEM COBRA É O HARMONIT (decisão dele, 02/12: *"não ha integrações ativas
entre painel FPSL e boletos no plano e deve ficar assim"*). Estas telas
**comparam**: o que o contrato diz × o que o ERP cobrou. Por isso a Cobrança
tem três macros que hoje respondem **"não sabemos"**, e dizer isso é o trabalho
delas -- R$ 0,00 afirmaria que ninguém pagou.

🚨 NENHUMA EXPLICAÇÃO VAI PARA A TELA (regra dele, 02/12). Esta camada devolve
número, rótulo curto e estado. A varredura `conferir_prosa_na_tela.py` mede.
"""
from . import contratos_registro as registro

# As faixas de envelhecimento do atraso (D20 item 2). Rótulos curtos.
FAIXAS = ("a vencer", "1 a 7", "8 a 30", "31 a 60", "60+")

# A situação na CTR que conta como "o termo sustenta". O resto é achado.
SUSTENTA = "ATIVA"


def _tem(conn, tabela: str) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabela,)
    ).fetchone())


def _config(conn, chave: str):
    if not _tem(conn, "config"):
        return None
    r = conn.execute("SELECT valor FROM config WHERE chave = ?", (chave,)).fetchone()
    return r[0] if r else None


def _centavos(texto):
    if not texto:
        return None
    limpo = "".join(c for c in str(texto) if c.isdigit() or c in ",.")
    limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return int(round(float(limpo) * 100))
    except (ValueError, TypeError):
        return None


def _reais(centavos):
    return None if centavos is None else f"{centavos // 100},{centavos % 100:02d}"


# ─────────────────────────────────────────────────────────────────────────────
# Financeiro (D19): quanto entrou, quanto falta entrar
# ─────────────────────────────────────────────────────────────────────────────
def serie(conn) -> list:
    """Uma linha por competência: total e se é executado ou agendado.

    ⚠️ AS `CANCELADA` FICAM FORA: a planilha as escreve com valor zero e o
    texto *"sem cobranca nesta competencia"*. Somá-las não muda o total, mas
    contá-las como linha faria o número de itens do mês mentir.
    """
    if not _tem(conn, "carteira_executado"):
        return []
    fora = []
    for comp, agendado, linhas, soma_txt in conn.execute(
            "SELECT competencia, MAX(futura), COUNT(*), GROUP_CONCAT(valor, '|') "
            "  FROM carteira_executado "
            " WHERE COALESCE(situacao_planilha, '') NOT LIKE '%CANCELADA%' "
            " GROUP BY competencia ORDER BY competencia"):
        cent, achou = 0, False
        for parte in (soma_txt or "").split("|"):
            c = _centavos(parte)
            if c is not None:
                cent += c
                achou = True
        fora.append({"competencia": comp, "agendado": bool(agendado),
                     "linhas": linhas, "total": _reais(cent) if achou else None})
    return fora


def espelho(conn) -> dict:
    """O estado do espelho do ERP. `lido: False` quando ele nunca passou.

    🚨 A DATA VEM JUNTO, SEMPRE. Em 02/12 o espelho tinha 3.070 linhas de
    **30/10** e a `CAR_1.2` chamava aquilo de *"cobrado hoje"* -- 33 dias de
    atraso com rótulo de hoje. Número de espelho sem a data do espelho é o
    `M12` à espera de acontecer.
    """
    if not _tem(conn, "car_faturado"):
        return {"lido": False, "porque": "o espelho do ERP nunca foi criado"}
    linhas = conn.execute("SELECT COUNT(*) FROM car_faturado").fetchone()[0]
    ativa = (_config(conn, "faturado_sync_ativa") or "false").lower() == "true"
    return {
        "lido": linhas > 0,
        "linhas": linhas,
        "sincronizado_em": _config(conn, "faturado_sync_manual_em"),
        "rotina_ativa": ativa,
        "rotina_ultima_em": _config(conn, "rotina_faturado_ultima_em"),
        "rotina_resultado": _config(conn, "rotina_faturado_resultado"),
        "porque": None if linhas else "a rotina do espelho ainda não passou",
    }


def topo(conn) -> dict:
    """Os cartões do Financeiro. `None` onde não se sabe -- nunca zero."""
    s = serie(conn)
    executadas = [x for x in s if not x["agendado"]]
    agendadas = [x for x in s if x["agendado"]]
    ultimo = executadas[-1] if executadas else None
    proximo = agendadas[0] if agendadas else None

    cobraveis = com_valor = 0
    if _tem(conn, "carteira_placa"):
        cobraveis, com_valor = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN valor_vigente IS NOT NULL "
            "       AND TRIM(valor_vigente) <> '' THEN 1 ELSE 0 END) "
            "  FROM carteira_placa WHERE situacao = 'COBRAVEL'").fetchone()

    # 🚨 A COBERTURA COMPARA COM A CTR, NÃO COM ELA MESMA, e a primeira versão
    # desta função fazia o segundo: dividia as cobráveis COM valor pelas
    # cobráveis, o que dá **100%** por construção -- todas têm valor, senão não
    # seriam cobráveis. 📏 O número que o operador precisa é outro: das placas
    # que o termo assinado sustenta como ATIVAS, quantas a carteira precifica.
    # Em 02/12 a pré-fatura mostrou isso valendo **39,6%**, e um cartão dizendo
    # 100% ao lado dela seria tela mentindo para tela.
    ativas_na_ctr = 0
    if _tem(conn, "contrato_placa"):
        ativas_na_ctr = conn.execute(
            "SELECT COUNT(*) FROM contrato_placa WHERE situacao = 'ATIVA'"
        ).fetchone()[0]
    return {
        "executado": ultimo,
        "agendado": proximo,
        "placas_cobraveis": cobraveis,
        "placas_com_valor": com_valor or 0,
        "placas_ativas_na_ctr": ativas_na_ctr,
        "cobertura": (round(100 * cobraveis / ativas_na_ctr, 1)
                      if ativas_na_ctr else None),
        "espelho": espelho(conn),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Cobrança (D16, D20)
# ─────────────────────────────────────────────────────────────────────────────
def contraprova(conn, competencia: str) -> dict:
    """O que a planilha cobra na competência × o que o termo assinado sustenta.

    🚨 É O ITEM 4 DA D20, e ele é **alarme de cobrança no lugar errado**, não de
    cliente que não pagou. As duas coisas não se somam e não dividem tela.
    """
    vazio = {"existe": False, "placas": 0, "sustentadas": 0, "achados": 0,
             "por_situacao": {}}
    if not (_tem(conn, "carteira_executado") and _tem(conn, "contrato_placa")):
        return vazio
    por = {}
    total = 0
    for situacao, n in conn.execute(
            "SELECT COALESCE(p.situacao, 'não existe na CTR'), COUNT(DISTINCT e.placa_chave) "
            "  FROM carteira_executado e "
            "  LEFT JOIN contrato_placa p "
            "         ON p.cnpj = e.cnpj AND p.placa_chave = e.placa_chave "
            " WHERE e.competencia = ? AND e.placa_chave <> '' "
            "   AND COALESCE(e.situacao_planilha, '') NOT LIKE '%CANCELADA%' "
            " GROUP BY 1 ORDER BY 2 DESC", (competencia,)):
        por[situacao] = n
        total += n
    sustentadas = por.get(SUSTENTA, 0)
    return {"existe": total > 0, "competencia": competencia, "placas": total,
            "sustentadas": sustentadas, "achados": total - sustentadas,
            "por_situacao": por}


def rotina_inadimplencia(conn) -> dict:
    """O interruptor, a carência e a última passada. Nasce desligada.

    🚨 É A ÚNICA ESCRITA DE COBRANÇA DO FPSL, e ela não mexe em dinheiro: marca
    o cliente na WESO, o que bloqueia o rastreamento. Por isso o estado dela
    aparece na tela em vez de morar só no banco.
    """
    return {
        "ligada": (_config(conn, "inadimplencia_sync") or "false").lower() == "true",
        "carencia_dias": _config(conn, "inadimplencia_grace_days"),
        "ultima_em": _config(conn, "rotina_inadimplencia_ultima_em"),
        "resultado": _config(conn, "rotina_inadimplencia_resultado"),
    }


def cobranca(conn, competencia: str) -> dict:
    """As quatro macros da D20, com as três que hoje não têm dado dizendo isso."""
    esp = espelho(conn)
    s = {x["competencia"]: x for x in serie(conn)}
    do_mes = s.get(competencia)
    return {
        # 1 — cobrado × entrou
        "contrato_diz": (do_mes or {}).get("total"),
        "linhas_do_mes": (do_mes or {}).get("linhas"),
        "erp_cobrou": None,
        "recebido": None,
        "em_aberto": None,
        "espelho": esp,
        # 2 — envelhecimento: desenhado e vazio enquanto o espelho não passar
        "faixas": [{"faixa": f, "clientes": None, "valor": None} for f in FAIXAS],
        # 3 — quem deve: lista vazia, e o motivo é o espelho
        "devedores": [],
        # 4 — a contraprova
        "contraprova": contraprova(conn, competencia),
        "rotina": rotina_inadimplencia(conn),
    }


# ─── pontes assíncronas ──────────────────────────────────────────────────────
async def ler_topo() -> dict:
    return await registro._exec(topo)


async def ler_serie() -> dict:
    return await registro._exec(lambda conn: {"serie": serie(conn)})


async def ler_cobranca(competencia: str) -> dict:
    return await registro._exec(cobranca, competencia)
