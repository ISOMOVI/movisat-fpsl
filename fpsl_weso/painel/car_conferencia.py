"""P8 — a conferencia: o que a `CAR_1.2` GERARIA x o que a planilha DIZ.

FASE 1 do plano de 03/12 (`Desktop\\FinCont_Estrutura_0312.md`), passagem P8 do
`Fin+Cont -Definitivo.md`: *"comparar, por cliente e por competencia, o que a
CAR_1.2 geraria contra o que a planilha diz, e listar as divergencias"*.

🔵 **Por que isto e o produto, e nao uma checagem de seguranca.** Pela D23 a
CAR nao gera titulo: *"primeiro montaremos como uma contraprova do harmonit"*.
Contraprova e mais exigente que cobranca -- ela so vale se bater com o que o
Harmonit ja cobra. Entao a lista de divergencias E a entrega.

🚨 A GERACAO VEM DO MOTOR DE VERDADE: `car_prefatura.montar()`, a mesma funcao
que a `CAR_1.2` chama. Reescrever a regra aqui daria uma conferencia que
confere a minha copia da regra contra a planilha, e passaria verde justamente
no dia em que as duas regras divergissem -- que e o unico dia que importa.
Vale a licao de `semear_cadastros.py`: chamar a funcao que esta no ar.

🚨 **`carteira_executado.valor` E TEXTO EM FORMATO BRASILEIRO** (`"77,22"`), e
isto e o achado mais caro de 03/12. `SUM(valor)` no SQLite **nao da erro**: ele
le o prefixo numerico e para na virgula, entao `"77,22"` vale **77**.
📏 Medido na competencia 2026-11: `SUM(valor)` devolve **140.238,00** e a soma
correta e **141.274,08** -- **R$ 1.036,08 de centavos perdidos**, num numero
redondo e plausivel. Toda conversao aqui passa por `car_prefatura._centavos`,
que e o mesmo conversor da `CAR_1.2`.

⚠️ **O ARREDONDAMENTO E POR LINHA, NAO NO FIM**, e nao foi escolha minha: e o
que `car_prefatura._somar` faz, e a razao esta escrita la -- somar em precisao
cheia aqui faria a aba Contratos e a de Contas a Receber exibirem totais
diferentes para a mesma carteira. 📏 O residuo e de 47 centavos em 1.650
arredondamentos, e e pendencia dele, nao coisa para eu consertar sozinho.

⚠️ **ESTA NAO E A CONFERENCIA QUE ACHOU AS 1.538 DIVERGENCIAS.** Aquela
comparou, DENTRO da planilha, a soma das linhas contra o `hControl` da linha
"TOTAL DO MES" -- e 📏 o `hControl` **nao foi guardado na importacao**: nao
existe coluna para ele em `carteira_executado`. Reproduzi-la exige os `.xlsx`
outra vez. Esta aqui compara o FPSL contra a planilha, que e outra pergunta e e
a que o plano pede. Os 241/1.538 ficam como referencia de tamanho, nao como
numero a bater.
"""
import logging

from . import car_prefatura as pref

log = logging.getLogger("fpsl.car_conferencia")

# O teto da lista. ⚠️ A tela diz "N de M", como a CAD_2.2 e a carteira.
TETO = 300

# 🔵 O corte de R$ 2,05, da pendencia 11. ⚠️ ELE NAO ESCONDE NADA: a resposta
# traz as duas contagens -- todas as divergencias e as acima do corte -- porque
# 📏 1.206 das 1.538 que 02/12 achou eram o MESMO ~R$ 1,99 de arredondamento.
# Cartao que acusa quase todo mundo e ruido; cartao que esconde e omissao.
# Qual dos dois a tela destaca e decisao dele (pendencia 11), e por isso os
# dois numeros sobem.
CORTE_CENTAVOS = 205

# ⚠️ Linha CANCELADA nao se cobra, e a propria planilha diz isso no texto
# (`"CANCELADA em 24/06/2026 - sem cobranca nesta competencia"`). Somar essas
# linhas inflaria o lado da planilha e inventaria divergencia onde nao ha.
# 📏 Sao 109+109+95+90+72+61+... linhas, em dezenas de datas diferentes: o
# criterio e a PALAVRA, nao a lista de datas.
MARCA_CANCELADA = "CANCELADA"


def _reais(centavos):
    """Centavos -> texto brasileiro. `None` continua `None`.

    🚨 `None` NUNCA VIRA `'0,00'`: zero afirma "nao cobra nada" e nulo diz
    "nao sabemos". A diferenca e o que a tela precisa mostrar, e e a mesma
    regra do `car_prefatura.somar_textos`.
    """
    if centavos is None:
        return None
    sinal = "-" if centavos < 0 else ""
    c = abs(centavos)
    return f"{sinal}{c // 100},{c % 100:02d}"


def planilha_do_mes(conn, competencia: str, cnpj: str | None = None) -> dict:
    """O que a planilha diz, por cliente, na competencia. Em CENTAVOS.

    Devolve `{cnpj: {"centavos", "linhas", "canceladas", "sem_valor",
    "placas_em_branco"}}`.

    🚨 SOMA EM PYTHON, LINHA POR LINHA, pelo motivo do topo: `SUM(valor)` no
    SQL perderia os centavos de todas as 24.877 linhas sem reclamar.
    """
    sql = ("SELECT cnpj, valor, situacao_planilha, placa_texto "
           "FROM carteira_executado WHERE competencia = ?")
    p = [competencia]
    if cnpj:
        sql += " AND cnpj = ?"
        p.append(cnpj)

    saida = {}
    for doc, valor, situacao, placa in conn.execute(sql, p):
        d = saida.setdefault(doc, {"centavos": 0, "linhas": 0, "canceladas": 0,
                                   "sem_valor": 0, "placas_em_branco": 0,
                                   "nao_somados": []})
        if MARCA_CANCELADA in (situacao or "").upper():
            d["canceladas"] += 1
            continue
        if "(em branco)" in (placa or ""):
            # ⚠️ CONTA, MAS SOMA. A linha de placa em branco tem valor e a
            # planilha a cobra; o que ela nao tem e placa. Tira-la da soma
            # criaria divergencia artificial em 2.205 linhas.
            d["placas_em_branco"] += 1
        c = pref._centavos(valor)
        if c is None:
            d["sem_valor"] += 1
            if valor:
                d["nao_somados"].append(str(valor))
            continue
        d["centavos"] += c
        d["linhas"] += 1
    return saida


def gerado_do_mes(conn, competencia: str, cnpj: str | None = None) -> dict:
    """O que a `CAR_1.2` geraria, por cliente. Em CENTAVOS.

    🚨 CHAMA `car_prefatura.montar()`, que e o motor no ar. Sem `weso`: a regua
    da WESO muda `em_uso_weso` por linha, nao o valor, e injetar um cache de
    idade desconhecida numa conferencia de dinheiro trocaria uma pergunta
    respondivel por duas.
    """
    prefatura = pref.montar(conn, competencia, cnpj=cnpj)
    saida = {}
    for cliente in prefatura.get("clientes") or []:
        doc = cliente.get("cnpj")
        d = saida.setdefault(doc, {"centavos": None, "linhas": 0, "sem_valor": 0,
                                   "nome": cliente.get("nome"),
                                   "nao_somados": []})
        for contrato in cliente.get("contratos") or []:
            for linha in contrato.get("linhas") or []:
                c = pref._centavos(linha.get("valor"))
                if c is None:
                    # ⚠️ O QUE NAO SOMA NAO E SILENCIADO -- mesma regra do
                    # `_somar`: placa sem preco e o defeito que a CAR_1.2 ja
                    # mostra, e aqui ela nao pode virar zero.
                    d["sem_valor"] += 1
                    if linha.get("valor"):
                        d["nao_somados"].append(str(linha["valor"]))
                    continue
                # 🚨 `None` ATE A PRIMEIRA LINHA COM PRECO, e nunca 0 antes
                # disso. 📏 Achado ao rodar a P8 em 03/12: iniciando em zero,
                # **246 dos 478** clientes da competencia 2026-11 apareciam na
                # lista com `0,00` -- e o que eles tem nao e preco zero, e
                # placa sem preco (um deles, 34 placas sem nenhuma precificada).
                # Zero afirma "nao cobra nada"; nulo diz "nao sabemos". A tela
                # de conferencia que troca um pelo outro acusa 246 clientes de
                # uma divergencia de dinheiro que nao existe, e esconde o
                # defeito que existe: a carteira nao sabe o preco.
                d["centavos"] = (d["centavos"] or 0) + c
                d["linhas"] += 1
    return saida


def conferir(conn, competencia: str, cnpj: str | None = None,
             teto: int = TETO) -> dict:
    """A conferencia da competencia: os dois lados, e as divergencias.

    🚨 A TRAVA QUE PROVA, pela P8: *"um cliente cuja soma difere da parcela tem
    de APARECER NA LISTA, nao passar"*. Por isso a lista nao filtra por corte
    -- ela ordena pela diferenca e diz quantas passam do corte.
    """
    gerado = gerado_do_mes(conn, competencia, cnpj)
    planilha = planilha_do_mes(conn, competencia, cnpj)

    # 🚨 A UNIAO DOS DOIS LADOS, nao a interseccao. Cliente que o FPSL gera e a
    # planilha nao tem (e o contrario) e exatamente o achado mais grave -- e um
    # `for` sobre um lado so o perderia, calado.
    docs = sorted(set(gerado) | set(planilha))

    nomes = pref.nomes_dos_clientes(conn)
    linhas, iguais, acima_do_corte = [], 0, 0

    # 🚨 CINCO DESFECHOS, E CADA UM PEDE OUTRA INVESTIGACAO. A primeira versao
    # desta funcao tinha dois ("so no FPSL" / "so na planilha") e por isso
    # jogava 246 clientes sem preco no mesmo balaio de quem tem divergencia de
    # dinheiro. Balaio errado e pior que lista longa: manda olhar o lugar
    # errado.
    BALDES = {
        "divergem": "os dois tem valor, e eles nao batem",
        "so_no_fpsl": "o FPSL cobra e a planilha nao tem o cliente no mes",
        "so_na_planilha": "a planilha cobra e o FPSL nao gera nada",
        "fpsl_sem_preco": "o FPSL tem placas do cliente, mas NENHUMA com "
                          "preco: nao da para dizer quanto cobrar",
        "ninguem_sabe": "nem o FPSL precifica nem a planilha cobra",
    }
    contagem = {k: 0 for k in BALDES}

    for doc in docs:
        g = gerado.get(doc)
        p = planilha.get(doc)
        cg = g["centavos"] if g else None
        cp = p["centavos"] if p else None
        # ⚠️ "o FPSL tem o cliente" e "o FPSL sabe o preco" sao coisas
        # diferentes, e a diferenca e o balde `fpsl_sem_preco`.
        tem_no_fpsl = g is not None

        if cg is not None and cp is not None:
            if cg == cp:
                iguais += 1
                continue
            balde = "divergem"
        elif cg is not None:
            balde = "so_no_fpsl"
        elif tem_no_fpsl:
            # 🚨 O FPSL CONHECE O CLIENTE E NAO SABE O PRECO. Este e o balde
            # dos 246, e ele vem ANTES de "so na planilha": se a planilha
            # tambem cobra, o assunto continua sendo o preco que falta, nao
            # um cliente que o FPSL ignora.
            balde = "fpsl_sem_preco"
        elif cp is not None:
            balde = "so_na_planilha"
        else:
            balde = "ninguem_sabe"
        contagem[balde] += 1

        dif = None if (cg is None or cp is None) else cg - cp
        if dif is not None and abs(dif) >= CORTE_CENTAVOS:
            acima_do_corte += 1

        linhas.append({
            "cnpj": doc,
            "cliente": (g or {}).get("nome") or nomes.get(doc) or "",
            "gerado": _reais(cg),
            "planilha": _reais(cp),
            "diferenca": _reais(dif),
            # ⚠️ O DESFECHO EM PALAVRA, nao so o numero: "o FPSL cobra mais" e
            # "o FPSL nao sabe o preco" levam a investigacoes diferentes.
            "desfecho": balde,
            "o_que_e": BALDES[balde],
            "lado": None if dif is None else
                    ("FPSL cobra mais" if dif > 0 else "planilha cobra mais"),
            "acima_do_corte": dif is not None and abs(dif) >= CORTE_CENTAVOS,
            "placas_com_preco": (g or {}).get("linhas"),
            "placas_sem_preco": (g or {}).get("sem_valor") or 0,
            "linhas_na_planilha": (p or {}).get("linhas"),
            "canceladas_na_planilha": (p or {}).get("canceladas") or 0,
            "placas_em_branco": (p or {}).get("placas_em_branco") or 0,
            # ⚠️ ORDEM: diferenca de dinheiro primeiro, da maior para a menor;
            # depois o que nao tem diferenca calculavel. O contrario -- os
            # `None` no topo, como na primeira versao -- enterrava a maior
            # divergencia de verdade atras de 246 linhas sem numero.
            "_ordem": (1, abs(dif)) if dif is not None else (0, 0),
        })

    linhas.sort(key=lambda x: x["_ordem"], reverse=True)
    for x in linhas:
        del x["_ordem"]

    # ⚠️ SOMA SO O QUE TEM VALOR. `None` nao entra como zero -- entra na
    # contagem de quem nao se sabe, logo acima.
    total_g = sum(v["centavos"] for v in gerado.values()
                  if v["centavos"] is not None)
    total_p = sum(v["centavos"] for v in planilha.values()
                  if v["centavos"] is not None)

    return {
        "competencia": competencia,
        "cnpj": cnpj,
        "clientes": {
            "no_fpsl": len(gerado),
            "na_planilha": len(planilha),
            "nos_dois": len(set(gerado) & set(planilha)),
            "com_preco_no_fpsl": sum(1 for v in gerado.values()
                                     if v["centavos"] is not None),
        },
        # 🚨 OS CINCO DESFECHOS, cada um com o que ele quer dizer. A tela
        # mostra isto antes da lista: 373 linhas sem balde nao dizem onde olhar.
        "desfechos": contagem,
        "o_que_cada_um_e": BALDES,
        "totais": {
            "gerado": _reais(total_g),
            "planilha": _reais(total_p),
            "diferenca": _reais(total_g - total_p),
        },
        "divergencias": len(linhas),
        "iguais": iguais,
        # 🔵 OS DOIS NUMEROS, e qual deles a tela destaca e a pendencia 11.
        "acima_do_corte": acima_do_corte,
        "corte": _reais(CORTE_CENTAVOS),
        "mostrando": min(len(linhas), teto),
        "teto": teto,
        "fora_do_teto": max(0, len(linhas) - teto),
        "linhas": linhas[:teto],
        # 🚨 O QUE ESTA CONFERENCIA NAO CONFERE, dito na resposta (`M12`): a
        # conferencia de 02/12 que achou 1.538 comparou a planilha consigo
        # mesma (soma das linhas x `hControl`), e o `hControl` nao foi guardado
        # na importacao. Sao perguntas diferentes, e quem olha a tela precisa
        # saber qual das duas esta vendo.
        "nao_confere": "a consistencia interna da planilha (soma das linhas "
                       "contra o total `hControl` de cada mes): o `hControl` "
                       "nao foi guardado na importacao, e so existe nos .xlsx",
    }


def competencias(conn) -> dict:
    """As competencias que a planilha tem, e quais sao futuras.

    ⚠️ `futura` marca a cauda do carne (parcela que ainda nao venceu).
    📏 Sao 8.528 linhas em 10 competencias futuras, de 24.877. Conferir uma
    competencia futura compara o FPSL de hoje com parcela que ainda nao
    aconteceu -- a tela precisa poder dizer isso.
    """
    return {"linhas": [{"competencia": c, "linhas": n, "futuras": f}
                       for c, n, f in conn.execute("""
        SELECT competencia, COUNT(*), SUM(futura)
        FROM carteira_executado GROUP BY competencia
        ORDER BY competencia DESC""")]}
