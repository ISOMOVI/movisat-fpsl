"""FASE 2 — a ficha contratual: o que ELE decide, por contrato. 2026-12-03.

🔵 **Decisao 4 dele, de 03/12: "o campo dele manda, o medido fica a vista."**
Esta e a regra que da forma ao modulo inteiro. Cada campo da ficha vem com o
numero **medido** na base ao lado, e o medido nunca e gravado nem usado como
padrao -- ele fica visivel para ele decidir sabendo. O exemplo que motivou:
📏 **726 dos 800** contratos tem `dias_distintos = 3` na carteira, isto e, as
parcelas do mesmo contrato vencem em dias diferentes. Esconder isso e deixar o
`dia_pagamento` da ficha parecer a verdade; mostrar e deixa-lo escolher contra
um fato.

🚨 **A FICHA NAO E NUMERO DE DINHEIRO.** Ela nao soma, nao converte e nao
calcula valor. Quem rateia e `car_prefatura.ratear`; quem conta dia e
`car_motor.dias_cobrados`. Esta camada guarda a decisao e mostra o retrato.

⚠️ **Nenhum limite, filtro ou teto novo nasce aqui.** As faixas abaixo
(`1..365` dias de aviso, `1..31` dia de pagamento) **nao sao regra de negocio**:
sao o que o calendario permite -- 400 dias de aviso previo ou dia 32 nao
existem. O teto de verdade do aviso previo continua sendo o **90** fixo do
`contratos_eventos`, e trocar esse 90 e decisao dele.
"""
from __future__ import annotations

from . import car_motor as motor
from . import car_prefatura as pref

# 🚨 As bases de rateio que EXISTEM. `30_comercial` era a outra opcao do quadro
# e ele NAO a escolheu em 03/12 -- entao ela nao esta aqui, e pedir por ela e
# recusado em vez de adivinhar.
BASES = {motor.BASE_DIAS_DO_MES: "dias corridos do mes real"}

PADRAO = {
    "pro_rata": False,
    "pro_rata_base": motor.BASE_DIAS_DO_MES,
    "aviso_previo_dias": None,       # NULO = usa o padrao do sistema
    "forma_pagamento": None,
    "dia_pagamento": None,
    "observacao": None,
}

# ⚠️ O padrao do sistema para aviso previo, hoje. Vive no `contratos_eventos` e
# e repetido aqui SO para a tela poder dizer "vazio = 90 dias". Se o 90 mudar
# la, esta constante mente -- por isso ela e lida de la, nao copiada.
try:
    from .contratos_eventos import AVISO_PREVIO_DIAS as AVISO_PADRAO
except Exception:                                    # pragma: no cover
    AVISO_PADRAO = 90

CAMPOS = ("pro_rata", "pro_rata_base", "aviso_previo_dias",
          "forma_pagamento", "dia_pagamento", "observacao")


def _texto(v):
    """Texto limpo, ou `None`. ⚠️ Vazio vira `None`, nunca string vazia: a
    coluna aceita nulo e `''` apareceria na tela como se algo tivesse sido
    preenchido."""
    s = (str(v).strip() if v is not None else "")
    return s or None


def _inteiro(v, minimo, maximo, nome):
    """Inteiro na faixa, `None` se vazio. Fora da faixa: `ValueError`."""
    if v is None or str(v).strip() == "":
        return None
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: '{v}' nao e numero inteiro")
    if not (minimo <= n <= maximo):
        raise ValueError(f"{nome}: {n} esta fora de {minimo}..{maximo}")
    return n


def validar(corpo: dict) -> dict:
    """Os campos prontos para gravar, ou `ValueError` com o motivo.

    🚨 **Campo ausente no corpo mantem o valor atual; campo presente e vazio
    APAGA.** A diferenca importa: a tela manda o formulario inteiro, e sem essa
    distincao nao haveria como limpar um `aviso_previo_dias` ja gravado. Quem
    chama resolve a mistura (ver `gravar`).
    """
    saida = {}
    if "pro_rata" in corpo:
        saida["pro_rata"] = 1 if corpo["pro_rata"] in (
            True, 1, "1", "true", "True", "on") else 0
    if "pro_rata_base" in corpo:
        base = _texto(corpo["pro_rata_base"]) or motor.BASE_DIAS_DO_MES
        if base not in BASES:
            # 🚨 Recusa em vez de adivinhar: gravar uma base que o motor nao
            # conhece faria o rateio devolver o valor CHEIO calado, e a ficha
            # diria que o pro rata esta ligado. Tela que mente e defeito.
            raise ValueError(
                f"base de rateio desconhecida: '{base}'. "
                f"As que existem: {', '.join(sorted(BASES))}")
        saida["pro_rata_base"] = base
    if "aviso_previo_dias" in corpo:
        saida["aviso_previo_dias"] = _inteiro(
            corpo["aviso_previo_dias"], 1, 365, "aviso previo em dias")
    if "dia_pagamento" in corpo:
        saida["dia_pagamento"] = _inteiro(
            corpo["dia_pagamento"], 1, 31, "dia de pagamento")
    for campo in ("forma_pagamento", "observacao"):
        if campo in corpo:
            saida[campo] = _texto(corpo[campo])
    return saida


def medido(conn, cnpj: str, numero: str) -> dict:
    """🔵 O retrato que fica A VISTA ao lado dos campos dele.

    Nada daqui e gravado nem usado como padrao. E o que a base diz hoje, para
    ele decidir sabendo -- e para a tela nao mentir sobre o que o sistema sabe.
    """
    linha = conn.execute(
        "SELECT dia_vencimento, dias_distintos, situacao, vigente_desde "
        "FROM carteira_contrato WHERE cnpj = ? AND numero = ?",
        (cnpj, numero)).fetchone()
    venc, distintos, situacao, desde = linha or (None, None, None, None)

    placas = [r[0] for r in conn.execute(
        "SELECT placa_chave FROM carteira_placa "
        "WHERE cnpj = ? AND numero = ? AND situacao = 'COBRAVEL'",
        (cnpj, numero))]
    # 📏 534 das 2.815 placas cobraveis da base nao tem data de inicio: sem data
    # nao ha rateio. Dizer quantas sao DESTE contrato e o que permite a ele ver
    # se ligar o pro rata aqui faz diferenca ou nao.
    com_data = 0
    if placas:
        marcas = ",".join("?" for _ in placas)
        com_data = conn.execute(
            f"""SELECT COUNT(DISTINCT placa_chave) FROM contrato_item
                 WHERE cnpj = ? AND placa_chave IN ({marcas})
                   AND inicio IS NOT NULL AND inicio <> ''""",
            [cnpj] + placas).fetchone()[0]

    return {
        # ⚠️ `dia_vencimento` da PLANILHA, e nao o `dia_pagamento` da ficha: sao
        # duas coisas, e a tela mostra as duas lado a lado de propósito.
        "dia_vencimento": venc,
        "dias_distintos": distintos,
        "dia_vencimento_confiavel": (distintos == 1),
        "situacao": situacao,
        "vigente_desde": desde,
        "placas_cobraveis": len(placas),
        "placas_com_data_de_inicio": com_data,
        "placas_sem_data_de_inicio": len(placas) - com_data,
        "na_carteira": linha is not None,
        "aviso_previo_padrao": AVISO_PADRAO,
    }


def ler(conn, cnpj: str, numero: str) -> dict:
    """A ficha do contrato, com o medido ao lado. Nunca 404: contrato sem ficha
    devolve o PADRAO, marcado como `gravada: False`.

    ⚠️ Devolver 404 obrigaria a tela a tratar "nao existe" como erro, e a ficha
    nao existir e o estado NORMAL -- 📏 hoje sao **0** fichas gravadas em 800
    contratos. O padrao explicito e a resposta honesta.
    """
    linha = conn.execute(
        f"SELECT {', '.join(CAMPOS)}, criado_em, atualizado_em, atualizado_por "
        "FROM contrato_ficha WHERE cnpj = ? AND numero = ?",
        (cnpj, numero)).fetchone()
    if linha is None:
        ficha = dict(PADRAO)
        ficha.update({"criado_em": None, "atualizado_em": None,
                      "atualizado_por": None, "gravada": False})
    else:
        ficha = dict(zip(CAMPOS, linha[:len(CAMPOS)]))
        ficha["pro_rata"] = bool(ficha["pro_rata"])
        ficha.update({"criado_em": linha[-3], "atualizado_em": linha[-2],
                      "atualizado_por": linha[-1], "gravada": True})
    return {"cnpj": cnpj, "numero": numero, "ficha": ficha,
            "medido": medido(conn, cnpj, numero),
            "bases": BASES,
            # 🚨 A tela DIZ o que ainda nao esta ligado. `aviso_previo_dias`,
            # `forma_pagamento` e `dia_pagamento` sao gravaveis mas ninguem os
            # le ainda -- omitir isso seria a tela prometendo efeito que nao
            # tem. Tela que mente (ou omite) e defeito.
            "em_uso": {"pro_rata": True, "pro_rata_base": True,
                       "aviso_previo_dias": False, "forma_pagamento": False,
                       "dia_pagamento": False, "observacao": False},
            "nao_em_uso_explica":
                f"Gravados, mas ainda nao lidos por nenhum calculo. O aviso "
                f"previo continua usando o padrao de {AVISO_PADRAO} dias para "
                f"todos os contratos.",
            }


def gravar(conn, cnpj: str, numero: str, corpo: dict, por: str) -> dict:
    """Grava a ficha e devolve o estado RELIDO do banco.

    🚨 **Releitura, nao eco.** Devolver o que recebi provaria so que a rota foi
    chamada; a releitura prova que o banco mudou. Esta e a regra da casa e ja
    custou uma escrita perdida que passou como `ok`.
    """
    atual = ler(conn, cnpj, numero)["ficha"]
    novo = {c: atual.get(c) for c in CAMPOS}
    novo["pro_rata"] = 1 if atual.get("pro_rata") else 0
    novo.update(validar(corpo))
    agora = motor.agora_iso() if hasattr(motor, "agora_iso") else None
    if agora is None:
        from datetime import datetime, timezone
        agora = datetime.now(timezone.utc).astimezone().isoformat(
            timespec="seconds")
    conn.execute(
        f"""INSERT INTO contrato_ficha
            (cnpj, numero, {', '.join(CAMPOS)}, criado_em, atualizado_em,
             atualizado_por)
            VALUES (?,?,{','.join('?' for _ in CAMPOS)},?,?,?)
            ON CONFLICT(cnpj, numero) DO UPDATE SET
              {', '.join(f'{c} = excluded.{c}' for c in CAMPOS)},
              atualizado_em = excluded.atualizado_em,
              atualizado_por = excluded.atualizado_por""",
        [cnpj, numero] + [novo[c] for c in CAMPOS] + [agora, agora, por])
    conn.commit()
    return ler(conn, cnpj, numero)


def ligados(conn) -> dict:
    """Quantos contratos tem pro rata ligado, e quais. Para o Resumo poder
    dizer, em vez de a tela parecer que a regra vale para todos."""
    linhas = [{"cnpj": a, "numero": b} for a, b in conn.execute(
        "SELECT cnpj, numero FROM contrato_ficha WHERE pro_rata = 1 "
        "ORDER BY cnpj, numero")]
    total = conn.execute("SELECT COUNT(*) FROM carteira_contrato").fetchone()[0]
    return {"com_pro_rata": len(linhas), "contratos_na_carteira": total,
            "fichas_gravadas": conn.execute(
                "SELECT COUNT(*) FROM contrato_ficha").fetchone()[0],
            "lista": linhas[:300]}
