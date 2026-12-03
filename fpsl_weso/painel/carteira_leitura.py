"""Leitura da carteira para a aba Contratos (`CTR_1.1`). 2026-12-02.

Mockup aprovado por ele em 02/12: artboards *Contratos · Carteira* e
*Contratos · Ficha*.

🚨 SÓ LEITURA. Nenhuma rota daqui escreve: a carga inicial é script de uma
passada (`carteira_importar`), e as alterações futuras entram por API ou pela
tela, cada uma como um fato novo na ficha.

🚨 NENHUMA EXPLICAÇÃO VAI PARA A TELA. Regra dele, 02/12: *"certificar que os
comentarios, explicações e lixos de tela não atrapalham eles"*. O que esta
camada devolve é **número, rótulo curto e chave** -- nunca frase que ensina.
O motivo de cada coisa mora aqui, no código, e no doc dono. A varredura
`conferir_prosa_na_tela.py` mede isso e falha se a tela voltar a explicar.

📏 Os rótulos de `MOTIVOS` e `SITUACOES` são de UMA PALAVRA ou duas, de
propósito: a tela os desenha em selo, e selo com oração dentro vira parágrafo.
"""
from . import contratos_registro as registro
from . import carteira_tabelas as ct

# Rótulo curto por motivo de reserva. O texto longo não existe.
MOTIVOS = {
    ct.RESERVA_RESCINDIDA: "rescindida no termo",
    ct.RESERVA_SEM_CTR: "fora da CTR",
    ct.RESERVA_SEM_PLACA: "linha sem placa",
    ct.RESERVA_CHASSI: "chassi",
    ct.RESERVA_AVISO: "em aviso prévio",
    ct.RESERVA_SUBSTITUIDA: "substituída",
}

SITUACOES = {"COBRAVEL": "cobrável", "CALADA": "calada", "ENCERRADA": "encerrada"}

ACOES = {ct.ENTRA: "entrada", ct.VALOR: "valor", ct.SAI: "saída",
         ct.FIM_CARNE: "fim de carnê", ct.RESERVA: "reserva", ct.ANULA: "anulada"}

TETO = 200   # o corte da lista. A tela mostra "N de M", e nada mais.


def _tem_tabela(conn) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='carteira_placa'"
    ).fetchone())


def _centavos(texto):
    """"1.234,5678" -> 123457 centavos. `None` quando não converte.

    🚨 A CONVERSÃO ACONTECE NUM LUGAR SÓ, e é aqui para esta camada. O valor
    guardado tem os decimais da planilha inteiros (`81,9055`), e o
    arredondamento acontece **na leitura**, nunca no banco.

    ⚠️ 📏 ELE ARREDONDA CADA LINHA ANTES DE SOMAR, e isso tem um preço medido:
    a soma das 1.650 cobráveis sai **R$ 141.274,55** aqui e **R$ 141.274,08**
    no relatório da importação, que soma com os 4 decimais e arredonda no fim
    -- **47 centavos** em 1.650 arredondamentos de meio centavo.

    🔵 É de propósito, e a razão é consistência entre telas: o
    `car_prefatura._somar`, que a `CAR_1.2` usa, arredonda exatamente assim.
    Somar em precisão cheia aqui faria a aba Contratos e a de Contas a Receber
    exibirem totais diferentes para a mesma carteira, e tela que discorda da
    tela vizinha é pior que tela com 47 centavos de resíduo.

    ⚠️ A primeira versão deste docstring dizia que as casas apareciam "na
    soma", o que descrevia outro comportamento. Trocar o código por causa
    disso é mudança de regra de dinheiro: fica como pendência para ele.
    """
    if not texto:
        return None
    limpo = "".join(c for c in str(texto) if c.isdigit() or c in ",.")
    limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return int(round(float(limpo) * 100))
    except (ValueError, TypeError):
        return None


def _reais(centavos):
    if centavos is None:
        return None
    return f"{centavos // 100},{centavos % 100:02d}"


def resumo(conn) -> dict:
    """As contagens do topo da aba. `existe: False` quando não há carga.

    ⚠️ `existe: False` NÃO É ZERO, e a tela tem de mostrar a diferença: "a
    carteira não foi carregada" e "a carteira está vazia" são afirmações
    diferentes, e foi essa confusão que fez o espelho do Harmonit desenhar
    R$ 0,00 em outubro.
    """
    if not _tem_tabela(conn):
        return {"existe": False}

    por_situacao = {s: n for s, n in conn.execute(
        "SELECT situacao, COUNT(*) FROM carteira_placa GROUP BY situacao")}
    por_motivo = {MOTIVOS.get(m, m): n for m, n in conn.execute(
        "SELECT reservado_motivo, COUNT(*) FROM carteira_placa "
        "WHERE reservado = 1 GROUP BY reservado_motivo ORDER BY 2 DESC")}
    contratos = {s: n for s, n in conn.execute(
        "SELECT situacao, COUNT(*) FROM carteira_contrato GROUP BY situacao")}

    soma = 0
    achou = False
    for (v,) in conn.execute(
            "SELECT valor_vigente FROM carteira_placa WHERE situacao = 'COBRAVEL'"):
        c = _centavos(v)
        if c is not None:
            soma += c
            achou = True

    calada_cent, calada_n = 0, 0
    for (v,) in conn.execute(
            "SELECT valor_vigente FROM carteira_placa WHERE situacao = 'CALADA'"):
        c = _centavos(v)
        calada_n += 1
        if c is not None:
            calada_cent += c

    mais_antiga = conn.execute(
        "SELECT MIN(vigente_desde) FROM carteira_placa WHERE situacao = 'CALADA'"
    ).fetchone()[0]

    return {
        "existe": True,
        "contratos": sum(contratos.values()),
        "contratos_ativos": contratos.get("ATIVO", 0),
        "contratos_encerrados": contratos.get("ENCERRADO", 0),
        "placas": sum(por_situacao.values()),
        "cobraveis": por_situacao.get("COBRAVEL", 0),
        "caladas": por_situacao.get("CALADA", 0),
        "encerradas": por_situacao.get("ENCERRADA", 0),
        "reservadas": sum(por_motivo.values()),
        "por_motivo": por_motivo,
        # `None`, nunca "0,00": nulo diz "não sabemos", zero afirma "não cobra".
        "soma_vigente": _reais(soma) if achou else None,
        "caladas_valor": _reais(calada_cent) if calada_n else None,
        "caladas_desde": mais_antiga,
    }


def linhas(conn, q: str | None = None, situacao: str | None = None,
           limite: int = TETO) -> dict:
    """A lista da carteira. Devolve `mostrando` e `de`, sempre.

    ⚠️ O CORTE SE DECLARA. A tela diz "200 de 2.138" porque lista que corta em
    silêncio faz o operador concluir que o resto não existe.
    """
    if not _tem_tabela(conn):
        return {"existe": False, "linhas": [], "mostrando": 0, "de": 0}

    onde, args = [], []
    if situacao:
        onde.append("p.situacao = ?")
        args.append(situacao.upper())
    if q:
        alvo = f"%{q.strip().upper()}%"
        onde.append("(UPPER(p.placa_texto) LIKE ? OR p.placa_chave LIKE ? "
                    "OR p.numero LIKE ? OR p.cnpj LIKE ? OR UPPER(c.nome) LIKE ?)")
        args += [alvo, alvo, alvo, alvo, alvo]
    filtro = (" WHERE " + " AND ".join(onde)) if onde else ""

    de = conn.execute(
        "SELECT COUNT(*) FROM carteira_placa p "
        "LEFT JOIN contrato_cliente c ON c.cnpj = p.cnpj" + filtro, args
    ).fetchone()[0]

    sql = ("SELECT p.cnpj, c.nome, p.numero, p.placa_texto, p.placa_chave, "
           "       p.valor_vigente, p.vigente_desde, p.parcela_fim, "
           "       p.situacao, p.reservado, p.reservado_motivo, k.termo_id "
           "  FROM carteira_placa p "
           "  LEFT JOIN contrato_cliente c ON c.cnpj = p.cnpj "
           "  LEFT JOIN carteira_contrato k ON k.cnpj = p.cnpj AND k.numero = p.numero"
           + filtro +
           " ORDER BY c.nome, p.numero, p.placa_texto LIMIT ?")
    fora = []
    for r in conn.execute(sql, args + [int(limite)]):
        fora.append({
            "cnpj": r[0], "cliente": r[1], "contrato": r[2],
            "placa": r[3], "placa_chave": r[4],
            "valor": r[5], "desde": r[6], "parcela": r[7],
            "situacao": SITUACOES.get(r[8], r[8]),
            "reservado": bool(r[9]),
            "reserva": MOTIVOS.get(r[10]) if r[9] else None,
            # 🚨 Termo nulo é FATO, não erro: a planilha cobra um contrato que a
            # CTR não conhece. O selo diz isso em duas palavras.
            "sem_termo": r[11] is None,
        })
    return {"existe": True, "linhas": fora, "mostrando": len(fora), "de": de}


def ficha(conn, cnpj: str, numero: str | None = None) -> dict:
    """A ficha de um contrato: placas e a movimentação, em ordem de competência."""
    if not _tem_tabela(conn):
        return {"existe": False}

    onde = "cnpj = ?"
    args = [cnpj]
    if numero:
        onde += " AND numero = ?"
        args.append(numero)

    contratos = [{"numero": n, "situacao": s, "dia_vencimento": d,
                  "dias_distintos": dd, "vigente_desde": vd, "sem_termo": t is None}
                 for n, s, d, dd, vd, t in conn.execute(
                     "SELECT numero, situacao, dia_vencimento, dias_distintos, "
                     "       vigente_desde, termo_id FROM carteira_contrato "
                     "WHERE " + onde + " ORDER BY numero", args)]

    placas = [{"numero": n, "placa": pt, "placa_chave": pk, "item": it,
               "valor": v, "desde": vd, "parcela": pf,
               "situacao": SITUACOES.get(s, s),
               "reserva": MOTIVOS.get(rm) if rm else None}
              for n, pt, pk, it, v, vd, pf, s, rm in conn.execute(
                  "SELECT numero, placa_texto, placa_chave, item, valor_vigente, "
                  "       vigente_desde, parcela_fim, situacao, reservado_motivo "
                  "  FROM carteira_placa WHERE " + onde +
                  " ORDER BY numero, placa_texto", args)]

    movimento = [{"competencia": c, "acao": ACOES.get(a, a), "placa": pk,
                  "de": vde, "para": vpa, "motivo": mo}
                 for c, a, pk, vde, vpa, mo in conn.execute(
                     "SELECT competencia, acao, placa_chave, valor_de, valor_para, motivo "
                     "  FROM carteira_ficha WHERE " + onde +
                     " ORDER BY competencia, id", args)]

    # O histograma: soma por competência do que a planilha registrou, com a
    # procedência (executado × agendado) ao lado de cada barra.
    # 🚨 O SEPARADOR NÃO PODE SER VÍRGULA. A primeira versão desta consulta usou
    # `GROUP_CONCAT(valor)`, que junta com vírgula -- e os valores **têm**
    # vírgula decimal (`117,54`). O `split(",")` devolvia `117` e `54`, e a
    # barra do mês somava R$ 171,00 no lugar de R$ 117,54. Pipe resolve porque
    # nenhum valor da planilha o contém.
    serie = []
    for comp, fut, soma_txt in conn.execute(
            "SELECT competencia, MAX(futura), GROUP_CONCAT(valor, '|') "
            "  FROM carteira_executado WHERE " + onde +
            " GROUP BY competencia ORDER BY competencia", args):
        cent, achou = 0, False
        for parte in (soma_txt or "").split("|"):
            c = _centavos(parte)
            if c is not None:
                cent += c
                achou = True
        serie.append({"competencia": comp, "agendado": bool(fut),
                      "total": _reais(cent) if achou else None})

    return {"existe": True, "cnpj": cnpj, "contratos": contratos,
            "placas": placas, "movimento": movimento, "serie": serie}


# ─── as pontes assíncronas, no molde do `contratos_grid` ─────────────────────
async def ler_resumo() -> dict:
    return await registro._exec(resumo)


async def ler_linhas(**kw) -> dict:
    return await registro._exec(linhas, **kw)


async def ler_ficha(cnpj: str, numero: str | None = None) -> dict:
    return await registro._exec(ficha, cnpj, numero)
