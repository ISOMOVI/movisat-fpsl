"""C2 (10/12/2026) — o GERAR com o cliente aberto (mockup 3, aprovado por ele).

O que faturar de cada lado, ITEM A ITEM, e o lançamento novo na hora:

- **Mensalidade**: uma linha por placa da pré-fatura (o valor é o da planilha,
  `carteira_placa` -- "a planilha é a lei"; nenhum número nasce aqui).
- **Serviços**: uma linha por OS da fila variável (finalizada, em Financeiro,
  com item a cobrar).
- **Lançamentos**: o que o operador lança na hora (item, placa opcional,
  quantidade, valor unitário, única ou mensal). 🚨 NÃO EXISTIA caminho para
  isso na CAR (medido em 10/12): a `excecao` do `car_registro` só vale para
  placa/termo que já existe, num mês, com motivo -- não cria cobrança nova.

🚨 UMA RÉGUA SÓ, PARA A TELA E PARA O LOTE. A tela do cliente lê
`cliente_aberto`; o lote (`car_router._montar_lote`, que serve o `/gerar`, o
CSV e o `/gerar/fechar`) chama `aplicar` antes de `car_lote.montar`. Assim o
que o operador desmarcou NÃO entra no fechamento, e o lançamento novo ENTRA --
e os dois caminhos não podem divergir.

🚨 AS TRÊS TABELAS NASCEM POR SCRIPT (`scripts/criar_tabelas_gerar_1012.py`),
não pelo `_exec` da CAR: quem aplica é o dono da frente. Enquanto não existem,
a leitura segue (nada desmarcado, nenhum lançamento) e a escrita responde que
as tabelas não foram criadas -- nunca um 500 calado.

🚨 DINHEIRO EM CENTAVOS INTEIROS. O valor digitado ("1.234,56") vira centavos
AQUI, uma vez, e a tela só soma inteiros e formata. "100.50" é RECUSADO: no
formato da casa o ponto é milhar, e aceitar o ponto decimal faria R$ 100,50
virar R$ 10.050,00 (a régua que já custou R$ 200,53 -> R$ 20.053,00 em 30/10).
"""
import re
import sqlite3
from datetime import datetime, timezone

from . import car_lote as lote
from . import car_variavel as cv

TABELAS = ("car_gerar_selecao", "car_gerar_modo", "car_lancamento")

DDL = (
    # O que o operador DESMARCOU para a competência. Ausência de linha =
    # faturar (o padrão do mockup: tudo marcado).
    """CREATE TABLE IF NOT EXISTS car_gerar_selecao (
           competencia TEXT NOT NULL,
           cnpj        TEXT NOT NULL,
           chave       TEXT NOT NULL,
           por         TEXT NOT NULL,
           em          TEXT NOT NULL,
           PRIMARY KEY (competencia, cnpj, chave))""",
    # Faturar JUNTO (1 documento) ou SEPARADO (mensalidade e serviços).
    """CREATE TABLE IF NOT EXISTS car_gerar_modo (
           competencia TEXT NOT NULL,
           cnpj        TEXT NOT NULL,
           modo        TEXT NOT NULL CHECK (modo IN ('junto', 'separado')),
           por         TEXT NOT NULL,
           em          TEXT NOT NULL,
           PRIMARY KEY (competencia, cnpj))""",
    # O lançamento novo. `mensal` vale da competência dele em diante, até ser
    # anulado; `unica` vale só na competência dele. Anular não apaga.
    """CREATE TABLE IF NOT EXISTS car_lancamento (
           id              INTEGER PRIMARY KEY AUTOINCREMENT,
           competencia     TEXT    NOT NULL,
           cnpj            TEXT    NOT NULL,
           item            TEXT    NOT NULL,
           placa           TEXT,
           quantidade      INTEGER NOT NULL CHECK (quantidade > 0),
           valor_centavos  INTEGER NOT NULL CHECK (valor_centavos > 0),
           recorrencia     TEXT    NOT NULL CHECK (recorrencia IN ('unica', 'mensal')),
           por             TEXT    NOT NULL,
           criado_em       TEXT    NOT NULL,
           anulado_em      TEXT,
           anulado_por     TEXT)""",
    "CREATE INDEX IF NOT EXISTS ix_car_lancamento_cnpj ON car_lancamento (cnpj, competencia)",
)

MODOS = ("junto", "separado")
RECORRENCIAS = ("unica", "mensal")
TETO_QUANTIDADE = 9999

# "1234,56" · "1.234,56" · "R$ 1.234,56" · "100" -- nunca "100.50".
_RX_VALOR = re.compile(r"^(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?$")


class TabelasAusentes(Exception):
    """As tabelas do Gerar (10/12) ainda não foram criadas pelo script."""


class DadoInvalido(ValueError):
    """Entrada recusada; a mensagem é a que a tela mostra."""


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def criar_tabelas(conn) -> list:
    """Cria as três tabelas, idempotente. Só o SCRIPT e os testes chamam."""
    antes = tabelas_existentes(conn)
    for sql in DDL:
        conn.execute(sql)
    return [t for t in TABELAS if t not in antes]


def tabelas_existentes(conn) -> set:
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?,?,?)", TABELAS)}


def _exigir_tabelas(conn):
    if tabelas_existentes(conn) != set(TABELAS):
        raise TabelasAusentes(
            "as tabelas do Gerar com o cliente aberto ainda não foram criadas "
            "(scripts/criar_tabelas_gerar_1012.py)")


# ── as chaves de cada item ──────────────────────────────────────────────────
def chave_mensalidade(contrato: dict, linha: dict) -> str:
    """Contrato (termo, ou o número da planilha) + placa (ou a linha da planilha).

    🚨 O TERMO, não o número: na Eletrodata o mesmo número existe em dois termos
    (o par MOVISAT/INSTITUTO), e desmarcar um não pode desmarcar o outro.
    """
    ct = contrato.get("termo_id") or ("n" + str(contrato.get("numero") or ""))
    pl = linha.get("placa_chave") or ("c" + str(linha.get("carteira_id") or ""))
    return f"m:{ct}:{pl}"


def chave_os(numero_os) -> str:
    return f"os:{numero_os}"


def chave_lancamento(lid) -> str:
    return f"l:{lid}"


# ── leitura ──────────────────────────────────────────────────────────────────
def desmarcados(conn, competencia: str, cnpj: str | None = None) -> dict:
    """`{cnpj: {chaves desmarcadas}}`. Sem tabela: nada desmarcado."""
    if "car_gerar_selecao" not in tabelas_existentes(conn):
        return {}
    sql = "SELECT cnpj, chave FROM car_gerar_selecao WHERE competencia = ?"
    p = [competencia]
    if cnpj:
        sql += " AND cnpj = ?"
        p.append(cnpj)
    saida: dict = {}
    for c, k in conn.execute(sql, p):
        saida.setdefault(c, set()).add(k)
    return saida


def modos(conn, competencia: str) -> dict:
    """`{cnpj: 'junto'|'separado'}`. Sem linha (ou sem tabela) = junto."""
    if "car_gerar_modo" not in tabelas_existentes(conn):
        return {}
    return dict(conn.execute(
        "SELECT cnpj, modo FROM car_gerar_modo WHERE competencia = ?", (competencia,)))


def _centavos_em_texto(c: int) -> str:
    return f"{c // 100},{c % 100:02d}"


def lancamentos_do_mes(conn, competencia: str, cnpj: str | None = None) -> list:
    """Os lançamentos que valem na competência: os únicos DELA e os mensais
    lançados nela ou antes, não anulados."""
    if "car_lancamento" not in tabelas_existentes(conn):
        return []
    sql = ["""SELECT id, competencia, cnpj, item, placa, quantidade, valor_centavos,
                     recorrencia, por, criado_em
                FROM car_lancamento
               WHERE anulado_em IS NULL
                 AND ((recorrencia = 'unica' AND competencia = ?)
                      OR (recorrencia = 'mensal' AND competencia <= ?))"""]
    p = [competencia, competencia]
    if cnpj:
        sql.append("AND cnpj = ?")
        p.append(cnpj)
    sql.append("ORDER BY id")
    saida = []
    for (lid, comp, c, item, placa, q, unit, rec, por, em) in conn.execute(" ".join(sql), p):
        total = q * unit
        saida.append({
            "id": lid, "chave": chave_lancamento(lid), "competencia": comp, "cnpj": c,
            "item": item, "placa": placa, "quantidade": q,
            "valor_unitario": _centavos_em_texto(unit), "valor": _centavos_em_texto(total),
            "valor_centavos": total, "recorrencia": rec, "por": por, "criado_em": em,
        })
    return saida


def _descricao_do_lancamento(l: dict) -> str:
    partes = [l["item"]]
    if l.get("placa"):
        partes.append("placa " + l["placa"])
    if l["quantidade"] > 1:
        partes.append(f"{l['quantidade']} × {l['valor_unitario']}")
    return " · ".join(partes)


def cliente_aberto(cliente_pre: dict | None, bloco_var: dict | None, lancamentos: list,
                   desmarcadas: set, modo: str | None, competencia: str,
                   nome: str | None = None, cnpj: str | None = None) -> dict:
    """A página do cliente no Gerar. PURA: recebe o que o router leu.

    🚨 Contrato CANCELADO não aparece (não gera linha no lote: `car_lote`
    pula). Placa SEM VALOR aparece, sem caixa: não há o que faturar, e
    escondê-la esconderia a placa que precisa de preço.
    """
    cli = cliente_pre or {}
    desm = desmarcadas or set()
    mens = []
    for ct in cli.get("contratos") or []:
        if ct.get("cancelado"):
            continue
        for l in ct.get("linhas") or []:
            k = chave_mensalidade(ct, l)
            c = cv._centavos(l.get("valor"))
            mens.append({
                "chave": k, "placa": l.get("placa"), "termo_id": ct.get("termo_id"),
                "contrato": ct.get("numero"), "item": "Mensalidade",
                "periodo": competencia, "valor": l.get("valor"), "valor_centavos": c,
                "faturavel": c is not None, "faturar": c is not None and k not in desm,
                "so_na_planilha": bool(l.get("so_na_planilha")),
            })
    serv = []
    for o in (bloco_var or {}).get("os") or []:
        if o.get("avulso"):
            continue
        k = chave_os(o.get("numero_os"))
        c = cv._centavos(o.get("total"))
        serv.append({
            "chave": k, "numero_os": o.get("numero_os"),
            "item": " · ".join(i.get("descricao") or "" for i in o.get("itens") or []) or None,
            "valor": o.get("total"), "valor_centavos": c,
            "faturavel": c is not None, "faturar": c is not None and k not in desm,
        })
    lancs = [{**l, "descricao": _descricao_do_lancamento(l),
              "faturavel": True, "faturar": l["chave"] not in desm} for l in lancamentos]
    todos = mens + serv + lancs
    marcados = [x for x in todos if x["faturar"]]
    return {
        "competencia": competencia,
        "cnpj": cnpj or cli.get("cnpj"),
        "nome": nome or cli.get("nome") or (bloco_var or {}).get("cliente"),
        "modo": modo if modo in MODOS else "junto",
        "mensalidade": mens,
        "servicos": serv,
        "lancamentos": lancs,
        "totais": {
            "itens": sum(1 for x in todos if x["faturavel"]),
            "selecionados": len(marcados),
            "selecionados_centavos": sum(x["valor_centavos"] or 0 for x in marcados),
        },
    }


# ── o lote: a seleção e os lançamentos entram ANTES do `car_lote.montar` ────
def aplicar(conn, pre: dict, var: dict, competencia: str, nomes: dict | None = None) -> dict:
    """Ajusta a pré-fatura e a fila variável À SELEÇÃO, no lugar.

    - placa desmarcada sai do contrato (contrato que fica sem placa sai);
    - OS desmarcada sai da fila do cliente;
    - lançamento (não desmarcado) entra na fila do cliente como linha AVULSA,
      que o `car_lote.lancamentos_do_documento` escreve com a descrição dele.

    🚨 Só mexe na pré-fatura e na fila DESTA chamada: as duas são montadas de
    novo a cada leitura (não há cache), e é isso que permite mutar no lugar.
    Devolve `{"desmarcados": n, "lancamentos": n}` para quem quiser conferir.
    """
    desm = desmarcados(conn, competencia)
    lancs = lancamentos_do_mes(conn, competencia)
    tirados = 0
    for cli in pre.get("clientes") or []:
        d = desm.get(cli.get("cnpj"))
        if not d:
            continue
        novos = []
        for ct in cli.get("contratos") or []:
            antes = len(ct.get("linhas") or [])
            ct["linhas"] = [l for l in ct.get("linhas") or []
                            if chave_mensalidade(ct, l) not in d]
            tirados += antes - len(ct["linhas"])
            if ct["linhas"] or not antes:
                novos.append(ct)
        cli["contratos"] = novos
    por_cliente = var.setdefault("por_cliente", {})
    for cnpj, bloco in por_cliente.items():
        d = desm.get(cnpj)
        if not d:
            continue
        antes = len(bloco.get("os") or [])
        bloco["os"] = [o for o in bloco.get("os") or []
                       if chave_os(o.get("numero_os")) not in d]
        tirados += antes - len(bloco["os"])
        bloco["total"] = cv.somar_textos([o.get("total") for o in bloco["os"]])
    nomes = nomes or {}
    nomes_pre = {c.get("cnpj"): c.get("nome") for c in pre.get("clientes") or []}
    entraram = 0
    for l in lancs:
        if l["chave"] in desm.get(l["cnpj"], set()):
            continue
        bloco = por_cliente.setdefault(l["cnpj"], {
            "cnpj": l["cnpj"],
            "cliente": nomes_pre.get(l["cnpj"]) or nomes.get(l["cnpj"]),
            "os": [], "total": None})
        mensal = l["recorrencia"] == "mensal"
        bloco["os"].append({
            "avulso": True, "numero_os": None, "lancamento_id": l["id"],
            "descricao": _descricao_do_lancamento(l),
            "recorrencia": l["recorrencia"],
            "centro_custo": lote.CENTRO_MENSALIDADE if mensal else lote.CENTRO_SERVICO,
            "categoria": lote.CATEGORIA_MENSALIDADE if mensal else lote.CATEGORIA_SERVICO,
            "itens": [{"descricao": l["item"], "valor_total": l["valor"]}],
            "total": l["valor"],
        })
        bloco["total"] = cv.somar_textos([o.get("total") for o in bloco["os"]])
        entraram += 1
    return {"desmarcados": tirados, "lancamentos": entraram}


def marcar_documentos(conn, saida: dict, competencia: str) -> None:
    """JUNTO ou SEPARADO em cada documento e em cada linha do lote.

    `documento` da linha: `unico` (junto) ou `mensalidade`/`servicos`
    (separado). O fechamento guarda as linhas em JSON, com o campo.
    """
    m = modos(conn, competencia)
    for d in saida.get("documentos") or []:
        d["modo"] = m.get(d.get("cnpj"), "junto")
    for l in saida.get("lancamentos") or []:
        if m.get(l.get("cnpj"), "junto") == "junto":
            l["documento"] = "unico"
        elif l.get("tipo") == "mensalidade" or l.get("centro_custo") == lote.CENTRO_MENSALIDADE:
            l["documento"] = "mensalidade"
        else:
            l["documento"] = "servicos"


# ── escrita ──────────────────────────────────────────────────────────────────
def salvar_selecao(conn, competencia: str, cnpj: str, desmarcar: list,
                   modo: str | None, por: str) -> dict:
    """Troca a seleção do cliente na competência pela enviada (o que veio em
    `desmarcar` é o que NÃO fatura) e grava o modo."""
    _exigir_tabelas(conn)
    if modo is not None and modo not in MODOS:
        raise DadoInvalido("modo deve ser 'junto' ou 'separado'")
    chaves = sorted({str(k).strip() for k in desmarcar or [] if str(k).strip()})
    for k in chaves:
        if not re.match(r"^(m|os|l):", k):
            raise DadoInvalido(f"item desconhecido: {k!r}")
    agora = _agora()
    conn.execute("DELETE FROM car_gerar_selecao WHERE competencia = ? AND cnpj = ?",
                 (competencia, cnpj))
    conn.executemany(
        "INSERT INTO car_gerar_selecao (competencia, cnpj, chave, por, em) VALUES (?,?,?,?,?)",
        [(competencia, cnpj, k, por, agora) for k in chaves])
    if modo is not None:
        conn.execute(
            """INSERT INTO car_gerar_modo (competencia, cnpj, modo, por, em) VALUES (?,?,?,?,?)
               ON CONFLICT (competencia, cnpj) DO UPDATE SET modo = excluded.modo,
                   por = excluded.por, em = excluded.em""",
            (competencia, cnpj, modo, por, agora))
    return {"desmarcados": len(chaves), "modo": modo}


def valor_em_centavos(bruto) -> int:
    t = str(bruto or "").replace("R$", "").replace(" ", "").strip()
    if not _RX_VALOR.match(t):
        raise DadoInvalido("valor inválido: use o formato 1.234,56")
    c = cv._centavos(t)
    if not c or c <= 0:
        raise DadoInvalido("o valor tem de ser maior que zero")
    return c


def lancar(conn, competencia: str, cnpj: str, item, placa, quantidade, valor,
           recorrencia, por: str) -> int:
    _exigir_tabelas(conn)
    item = re.sub(r"\s+", " ", str(item or "")).strip()
    if not (2 <= len(item) <= 120):
        raise DadoInvalido("informe o item (2 a 120 caracteres)")
    placa = re.sub(r"[^A-Za-z0-9]", "", str(placa or "")).upper() or None
    if placa and len(placa) > 12:
        raise DadoInvalido("placa inválida")
    try:
        q = int(str(quantidade).strip())
    except (TypeError, ValueError):
        raise DadoInvalido("quantidade inválida")
    if not (1 <= q <= TETO_QUANTIDADE):
        raise DadoInvalido(f"a quantidade vai de 1 a {TETO_QUANTIDADE}")
    if recorrencia not in RECORRENCIAS:
        raise DadoInvalido("recorrência deve ser 'unica' ou 'mensal'")
    unit = valor_em_centavos(valor)
    cur = conn.execute(
        """INSERT INTO car_lancamento (competencia, cnpj, item, placa, quantidade,
                                       valor_centavos, recorrencia, por, criado_em)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (competencia, cnpj, item, placa, q, unit, recorrencia, por, _agora()))
    return cur.lastrowid


def anular(conn, lancamento_id: int, por: str) -> dict:
    """Anula (não apaga). Devolve o cnpj, para a tela se redesenhar."""
    _exigir_tabelas(conn)
    linha = conn.execute("SELECT cnpj, anulado_em FROM car_lancamento WHERE id = ?",
                         (lancamento_id,)).fetchone()
    if linha is None:
        raise LookupError("lançamento não encontrado")
    if linha[1] is None:
        conn.execute("UPDATE car_lancamento SET anulado_em = ?, anulado_por = ? WHERE id = ?",
                     (_agora(), por, lancamento_id))
    return {"cnpj": linha[0]}


def itens_ja_lancados(conn, limite: int = 50) -> list:
    """Os nomes de item já usados, para a lista de sugestões do campo."""
    if "car_lancamento" not in tabelas_existentes(conn):
        return []
    return [r[0] for r in conn.execute(
        """SELECT item FROM car_lancamento GROUP BY item
            ORDER BY MAX(id) DESC LIMIT ?""", (limite,))]
