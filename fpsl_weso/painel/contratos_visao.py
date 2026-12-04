"""As tres telas novas do modulo Contratos: Resumo, Movimentacao, Auditoria.

Estrutura pedida por ele em 03/12: Contratos > Resumo · Fichas Contratuais ·
Movimentacao · Auditoria · Relatorios. A `CTR_1.1` ja e Fichas Contratuais;
estas tres sao as que faltavam.

🚨 ESTE MODULO SO LE. Nenhuma funcao daqui escreve: o motor de eventos
(`contratos_eventos`) e o registro (`contratos_registro`) continuam sendo os
unicos donos da escrita. Tela de resumo que corrige dado e tela que muda o que
esta medindo.

🚨 O ACHADO QUE DESENHOU A TELA DE MOVIMENTACAO (medido em 03/12):
`contrato_evento.criado_em` esta em **2026-10 para os 12.132 eventos** -- e a
data da CARGA, nao a do que aconteceu. `carteira_ficha.criado_em` esta em
**2026-12 para os 3.613**, pelo mesmo motivo. Um histograma "movimentacao por
mes" sobre `criado_em` desenharia uma barra unica e diria que o contrato
inteiro se mexeu num mes so: tela que mente (`M12`) com cara de grafico.

A data que vale e outra em cada caso:
  · evento de contrato → `contrato_termo.assinado_em` (quando o papel foi assinado)
  · lancamento de carteira → `carteira_ficha.competencia` (o mes a que ele pertence)

⚠️ E 📏 **3.772 dos 12.132 eventos (31%) nao tem data de termo.** Eles NAO
entram no grafico, e por isso a tela diz quantos ficaram de fora. Grafico que
descarta um terço dos dados em silencio e pior que grafico nenhum.
"""

# O teto das listas. ⚠️ O MESMO CRITERIO DA CAD_2.2: a lista diz o teto e diz
# quantas linhas ficaram fora, em vez de cortar calada.
TETO = 300


def _um(conn, sql, p=()):
    linha = conn.execute(sql, p).fetchone()
    return linha[0] if linha else None


def resumo(conn) -> dict:
    """Os numeros do modulo Contratos, todos medidos na hora.

    🚨 CADA NUMERO DIZ DE QUAL TABELA SAIU, no campo `de`. Sem isso, "2.763
    placas ativas" e "1.650 cobraveis" parecem contradicao, quando na verdade
    sao duas perguntas diferentes -- o contrato e a carteira -- e a diferenca
    e justamente o que interessa olhar.
    """
    def contar(sql, p=()):
        return _um(conn, sql, p) or 0

    termos = {
        "total": contar("SELECT COUNT(*) FROM contrato_termo"),
        "assinados": contar("SELECT COUNT(*) FROM contrato_termo WHERE assinado = 1"),
        "sem_assinar": contar("SELECT COUNT(*) FROM contrato_termo WHERE assinado = 0"),
        "a_revisar": contar("SELECT COUNT(*) FROM contrato_termo WHERE revisar = 1"),
        "sem_arquivo": contar("SELECT COUNT(*) FROM contrato_termo WHERE tipo = 'SEM_ARQUIVO'"),
        "por_tipo": [{"tipo": t, "quantos": n} for t, n in conn.execute(
            "SELECT tipo, COUNT(*) FROM contrato_termo GROUP BY tipo "
            "ORDER BY 2 DESC LIMIT 12")],
    }

    # 🚨 DUAS CONTAGENS DE PLACA, E ELAS NAO SE SOMAM. `contrato_placa` e o que
    # o PAPEL diz; `carteira_placa` e o que se COBRA. Juntar as duas num
    # numero so seria inventar uma terceira verdade que nao existe.
    placas_contrato = {t: n for t, n in conn.execute(
        "SELECT situacao, COUNT(*) FROM contrato_placa GROUP BY situacao")}
    placas_carteira = {t: n for t, n in conn.execute(
        "SELECT situacao, COUNT(*) FROM carteira_placa GROUP BY situacao")}

    contratos_carteira = {t: n for t, n in conn.execute(
        "SELECT situacao, COUNT(*) FROM carteira_contrato GROUP BY situacao")}

    # ⚠️ A auditoria e de UMA rodada so, e a data vem junto: achado velho
    # mostrado como atual e o jeito mais facil de a tela mentir.
    auditoria = {
        "rodada_em": _um(conn, "SELECT MAX(rodada_em) FROM contrato_achado"),
        "total": contar("SELECT COUNT(*) FROM contrato_achado"),
        # 🚨 QUANTOS CLIENTES, e nao so quantos achados. 📏 2.422 achados em
        # **398** clientes: sem o segundo numero, o primeiro nao diz se e meia
        # base ou dez clientes com cem achados cada. E a tela filha (Auditoria)
        # mostra os 398 -- dois cartoes que nao se reconciliam fazem quem olha
        # desconfiar do certo.
        #
        # ⚠️ `COUNT(DISTINCT cnpj)` NAO conta a linha de cnpj NULO, e 📏 sao
        # 322 achados sem cliente amarrado. A tela filha os nomeia como
        # "(sem cliente amarrado)" e soma 1; aqui a conta e a mesma, para os
        # dois numeros serem o mesmo numero.
        "clientes_com_achado": (
            contar("SELECT COUNT(DISTINCT cnpj) FROM contrato_achado "
                   "WHERE cnpj IS NOT NULL AND cnpj <> ''")
            + (1 if contar("SELECT COUNT(*) FROM contrato_achado "
                           "WHERE cnpj IS NULL OR cnpj = ''") else 0)),
        "por_tipo": [{"tipo": t, "quantos": n} for t, n in conn.execute(
            "SELECT tipo, COUNT(*) FROM contrato_achado GROUP BY tipo ORDER BY 2 DESC")],
    }

    return {
        "clientes": contar("SELECT COUNT(*) FROM contrato_cliente"),
        "termos": termos,
        "placas_no_papel": {"de": "contrato_placa",
                            "total": sum(placas_contrato.values()),
                            "por_situacao": placas_contrato},
        "placas_na_carteira": {"de": "carteira_placa",
                               "total": sum(placas_carteira.values()),
                               "por_situacao": placas_carteira},
        "contratos_na_carteira": {"de": "carteira_contrato",
                                  "total": sum(contratos_carteira.values()),
                                  "por_situacao": contratos_carteira},
        "eventos": contar("SELECT COUNT(*) FROM contrato_evento"),
        "lancamentos_carteira": contar("SELECT COUNT(*) FROM carteira_ficha"),
        "auditoria": auditoria,
    }


def movimentacao(conn, desde: str | None = None, ate: str | None = None,
                 cnpj: str | None = None, acao: str | None = None) -> dict:
    """O que se mexeu, por mes, pela data que REALMENTE diz quando foi.

    `desde` e `ate` sao competencias `AAAA-MM`. Nulos, pega tudo.
    """
    # ── eventos de contrato, pela data do termo ──────────────────────────
    onde, p = ["t.assinado_em IS NOT NULL", "t.assinado_em <> ''"], []
    if desde:
        onde.append("substr(t.assinado_em,1,7) >= ?"); p.append(desde)
    if ate:
        onde.append("substr(t.assinado_em,1,7) <= ?"); p.append(ate)
    if cnpj:
        onde.append("t.cnpj = ?"); p.append(cnpj)
    if acao:
        onde.append("e.acao = ?"); p.append(acao)
    filtro = " AND ".join(onde)

    # 🚨 SEM COLUNA DE DINHEIRO AQUI, e a ausencia e deliberada. 📏 Medido em
    # 03/12: `contrato_evento.valor_mensal` esta vazio nos **12.132** eventos
    # -- 100%, em todas as 5 acoes. Uma coluna "valor" somaria zero sempre e a
    # tela diria, com cara de numero, que o contrato nao movimentou dinheiro
    # nenhum em 91 meses. `M12`: preferivel nao mostrar a mostrar zero falso.
    # O valor que existe de verdade mora em `contrato_item.valor_mensal` e em
    # `carteira_placa.valor_vigente`, que sao outra pergunta.
    por_mes = [{"mes": m, "acao": a, "quantos": n}
               for m, a, n in conn.execute(f"""
        SELECT substr(t.assinado_em,1,7) m, e.acao, COUNT(*)
        FROM contrato_evento e JOIN contrato_termo t ON t.id = e.termo_id
        WHERE {filtro} GROUP BY m, e.acao ORDER BY m DESC, 3 DESC""", p)]

    # 🚨 OS QUE FICARAM DE FORA SAO PARTE DO RESULTADO, nao um detalhe. 📏 Sao
    # 3.772 dos 12.132 (31%): um grafico que os esconde conta um terco a menos
    # da historia e parece completo.
    sem_data = _um(conn, """
        SELECT COUNT(*) FROM contrato_evento e
        LEFT JOIN contrato_termo t ON t.id = e.termo_id
        WHERE t.assinado_em IS NULL OR t.assinado_em = ''""") or 0

    # ── lancamentos de carteira, pela competencia ────────────────────────
    onde_c, pc = ["1=1"], []
    if desde:
        onde_c.append("competencia >= ?"); pc.append(desde)
    if ate:
        onde_c.append("competencia <= ?"); pc.append(ate)
    if cnpj:
        onde_c.append("cnpj = ?"); pc.append(cnpj)
    carteira = [{"mes": m, "acao": a, "quantos": n} for m, a, n in conn.execute(
        f"""SELECT competencia, acao, COUNT(*) FROM carteira_ficha
            WHERE {' AND '.join(onde_c)} GROUP BY competencia, acao
            ORDER BY competencia DESC, 3 DESC""", pc)]

    # ── as ultimas linhas, para quem quer ver o caso e nao o agregado ────
    linhas = [{"quando": q, "cnpj": c, "cliente": nome, "acao": a,
               "placa": pl, "termo": num, "tipo": tp}
              for q, c, nome, a, pl, num, tp in conn.execute(f"""
        SELECT substr(t.assinado_em,1,10), t.cnpj,
               COALESCE(cc.nome, t.empresa, ''), e.acao, e.placa_texto,
               t.numero, t.tipo
        FROM contrato_evento e JOIN contrato_termo t ON t.id = e.termo_id
        LEFT JOIN contrato_cliente cc ON cc.cnpj = t.cnpj
        WHERE {filtro} ORDER BY t.assinado_em DESC LIMIT ?""", p + [TETO])]

    total = sum(x["quantos"] for x in por_mes)
    return {"por_mes": por_mes, "carteira_por_mes": carteira,
            "linhas": linhas, "mostrando": len(linhas), "teto": TETO,
            "total_eventos_no_filtro": total,
            "fora_do_grafico": sem_data,
            "por_que_fora": "evento sem data de assinatura no termo: nao da "
                            "para dizer em que mes ele aconteceu",
            # ⚠️ A TELA DIZ POR QUE NAO HA DINHEIRO AQUI, em vez de so nao ter
            # a coluna. Ausencia sem explicacao vira pergunta de quem olha.
            "sem_valor": "o evento de contrato nao guarda valor: "
                         "`valor_mensal` esta vazio nos 12.132. O valor vive "
                         "na ficha do item e na carteira"}


def auditoria_por_cliente(conn, teto: int = TETO) -> dict:
    """Os achados somados por CLIENTE -- a pergunta que a lista crua nao responde.

    A rota `/auditoria/achados` ja agrupa por TIPO. Por tipo se ve qual defeito
    e mais comum; por cliente se ve com quem falar primeiro, que e outra
    pergunta e e a que a tela de Auditoria precisa.

    ⚠️ A TABELA E REFEITA A CADA RODADA e hoje so houve UMA (📏 14/10). A data
    sobe junto para a tela poder dizer a idade: achado de dois meses mostrado
    sem carimbo e tela que mente.
    """
    # 🚨 OS SEM DONO SAO UMA LINHA COM NOME, nao uma linha em branco. 📏
    # Medido em 03/12: **322 achados tem `cnpj` nulo**, e todos sao do tipo
    # `EM_USO_SEM_CONTRATO` -- o que faz sentido, porque e justamente o achado
    # de placa em uso sem cliente amarrado. Agrupa-los numa linha vazia
    # esconderia 13% dos achados atras de um espaco; descarta-los esconderia
    # mais ainda. Eles viram uma linha chamada pelo que sao.
    SEM_DONO = "(sem cliente amarrado)"
    linhas = [{"cnpj": c or "", "cliente": (nome or (SEM_DONO if not c else "")),
               "sem_dono": not c, "total": n,
               "tipos": (tipos or "").split(",")}
              for c, nome, n, tipos in conn.execute("""
        SELECT a.cnpj, cc.nome, COUNT(*),
               GROUP_CONCAT(DISTINCT a.tipo)
        FROM contrato_achado a
        LEFT JOIN contrato_cliente cc ON cc.cnpj = a.cnpj
        GROUP BY a.cnpj, cc.nome ORDER BY 3 DESC LIMIT ?""", (teto,))]
    # ⚠️ `COUNT(DISTINCT cnpj)` NAO CONTA O NULO -- e essa e a regra do SQL,
    # nao um descuido. Sem o `+1` o rodape diria 396 grupos e a lista traria
    # 397, e a diferenca de 1 passaria despercebida por meses.
    total_clientes = _um(conn, "SELECT COUNT(DISTINCT cnpj) FROM contrato_achado") or 0
    if _um(conn, "SELECT COUNT(*) FROM contrato_achado WHERE cnpj IS NULL OR cnpj = ''"):
        total_clientes += 1
    return {"rodada_em": _um(conn, "SELECT MAX(rodada_em) FROM contrato_achado"),
            "clientes_com_achado": total_clientes,
            "mostrando": len(linhas), "teto": teto,
            "fora_do_teto": max(0, total_clientes - len(linhas)),
            "linhas": linhas}
