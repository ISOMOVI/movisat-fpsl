"""Regras das Regras de Cobrança (E6) e dos Gastos (E7). 2026-12-09.

Funções PURAS sobre uma conexão (`fn(conn, ...)`); os routers as chamam por
`cobranca_gastos_tabelas.exec_`. Recusa de regra é `Recusa` (vira 422) e
alvo inexistente é `NaoAchado` (404); gasto anulado não se edita
(`Conflito`, 409).
"""
import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from . import cobranca_gastos_tabelas as t


class Recusa(ValueError):
    """Entrada fora da regra: 422 com o motivo."""


class NaoAchado(LookupError):
    """Id que não existe: 404."""


class Conflito(RuntimeError):
    """Estado que não permite a ação (gasto anulado): 409."""


# ─── regras de cobrança ──────────────────────────────────────────────────────
_CHAVE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def conferir_modelo(modelo: str) -> None:
    desconhecidas = sorted({m for m in _CHAVE.findall(modelo or "")
                            if m not in t.CHAVES_DO_MODELO})
    if desconhecidas:
        raise Recusa("chave desconhecida no modelo: "
                     + ", ".join("{{" + x + "}}" for x in desconhecidas)
                     + ". Use só " + ", ".join("{{" + x + "}}" for x in t.CHAVES_DO_MODELO) + ".")
    if not (modelo or "").strip():
        raise Recusa("o modelo da mensagem não pode ficar vazio")


def _regra(r) -> dict:
    d = dict(r)
    d["ativa"] = bool(d["ativa"])
    return d


def listar_regras(conn, incluir_removidas: bool = False) -> dict:
    sql = "SELECT * FROM cobranca_regra"
    if not incluir_removidas:
        sql += " WHERE removida_em IS NULL"
    sql += " ORDER BY dias, ordem, id"
    return {"regras": [_regra(r) for r in conn.execute(sql)],
            "canais": list(t.CANAIS), "acoes": list(t.ACOES),
            "chaves": list(t.CHAVES_DO_MODELO)}


def _validar_regra(campos: dict) -> None:
    if "canal" in campos and campos["canal"] not in t.CANAIS:
        raise Recusa(f"canal fora da lista: {campos['canal']!r} (use {', '.join(t.CANAIS)})")
    if "acao" in campos and campos["acao"] not in t.ACOES:
        raise Recusa(f"ação fora da lista: {campos['acao']!r} (use {', '.join(t.ACOES)})")
    if "modelo" in campos:
        conferir_modelo(campos["modelo"])
    if "nome" in campos and not (campos["nome"] or "").strip():
        raise Recusa("a regra precisa de nome")
    if "dias" in campos and not (-60 <= int(campos["dias"]) <= 180):
        raise Recusa("dias fora do intervalo (-60 a 180, em relação ao vencimento)")


def uma_regra(conn, regra_id: int) -> dict:
    r = conn.execute("SELECT * FROM cobranca_regra WHERE id = ?", (regra_id,)).fetchone()
    if r is None:
        raise NaoAchado(f"regra {regra_id} não existe")
    return _regra(r)


def criar_regra(conn, campos: dict, por: str) -> dict:
    _validar_regra(campos)
    agora = t.agora()
    ordem = conn.execute("SELECT COALESCE(MAX(ordem), 0) + 1 FROM cobranca_regra").fetchone()[0]
    cur = conn.execute(
        "INSERT INTO cobranca_regra (nome, dias, canal, acao, modelo, ativa, ordem, "
        "criado_em, atualizado_em, por) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (campos["nome"].strip(), int(campos["dias"]), campos["canal"], campos["acao"],
         campos["modelo"], 1 if campos.get("ativa") else 0, ordem, agora, agora, por))
    return uma_regra(conn, cur.lastrowid)


def editar_regra(conn, regra_id: int, campos: dict, por: str) -> dict:
    atual = uma_regra(conn, regra_id)
    if atual["removida_em"]:
        raise Conflito("regra removida não se edita")
    campos = {k: v for k, v in campos.items() if v is not None}
    _validar_regra(campos)
    if not campos:
        return atual
    sets, vals = [], []
    for k in ("nome", "dias", "canal", "acao", "modelo", "ativa"):
        if k in campos:
            v = campos[k]
            if k == "ativa":
                v = 1 if v else 0
            elif k == "dias":
                v = int(v)
            elif k == "nome":
                v = v.strip()
            sets.append(f"{k} = ?")
            vals.append(v)
    sets += ["atualizado_em = ?", "por = ?"]
    vals += [t.agora(), por, regra_id]
    conn.execute(f"UPDATE cobranca_regra SET {', '.join(sets)} WHERE id = ?", vals)
    return uma_regra(conn, regra_id)


def remover_regra(conn, regra_id: int, por: str) -> dict:
    """Desativa e marca. 🚨 Nunca DELETE."""
    atual = uma_regra(conn, regra_id)
    if not atual["removida_em"]:
        agora = t.agora()
        conn.execute("UPDATE cobranca_regra SET ativa = 0, removida_em = ?, removida_por = ?, "
                     "atualizado_em = ? WHERE id = ?", (agora, por, agora, regra_id))
    return uma_regra(conn, regra_id)


# ─── gastos ──────────────────────────────────────────────────────────────────
def centavos_de(valor) -> int:
    """"1.234,56" / "1234,56" / "1234.56" / 1234.56 -> 123456. Recusa o resto.

    🚨 Num lugar só (a lição da conversão em dois lugares de 30/10). Regra:
    com vírgula, ela é o decimal e os pontos são milhar; sem vírgula, um
    ponto seguido de 1-2 dígitos no fim é decimal, e os demais pontos são
    milhar. Mais de 2 casas decimais é recusa, não arredondamento.
    """
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        txt = repr(valor)
    else:
        txt = str(valor or "").strip().replace("R$", "").replace(" ", "")
    if not txt:
        raise Recusa("informe o valor")
    if "," in txt:
        inteiro, _, dec = txt.rpartition(",")
        if "," in inteiro or not re.fullmatch(r"-?[\d.]*", inteiro) or not re.fullmatch(r"\d{1,2}", dec):
            raise Recusa(f"valor inválido: {valor!r}")
        if "." in inteiro and not re.fullmatch(r"-?\d{1,3}(\.\d{3})+", inteiro):
            raise Recusa(f"valor inválido: {valor!r}")
        normal = inteiro.replace(".", "") + "." + dec
    else:
        m = re.fullmatch(r"(-?[\d.]*?)\.(\d{1,2})", txt)
        if m and "." not in m.group(1):
            normal = txt
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+|-?\d+", txt):
            normal = txt.replace(".", "")
        else:
            raise Recusa(f"valor inválido: {valor!r}")
    try:
        d = Decimal(normal or "0")
    except InvalidOperation:
        raise Recusa(f"valor inválido: {valor!r}") from None
    if d.as_tuple().exponent < -2:
        raise Recusa("o valor tem mais de 2 casas decimais")
    cent = int(d * 100)
    if cent <= 0:
        raise Recusa("o valor do gasto precisa ser maior que zero")
    return cent


def reais(centavos: int) -> str:
    """123456 -> "1.234,56" (para a tela). O CSV usa `reais_csv`."""
    neg = centavos < 0
    c = abs(int(centavos))
    inteiro = f"{c // 100:,}".replace(",", ".")
    return ("-" if neg else "") + f"{inteiro},{c % 100:02d}"


def reais_csv(centavos: int) -> str:
    """123456 -> "1234,56": sem milhar, vírgula decimal (abre direto na planilha)."""
    c = int(centavos)
    return f"{'-' if c < 0 else ''}{abs(c) // 100},{abs(c) % 100:02d}"


def centros_de_custo(conn) -> list:
    usados = []
    try:
        usados = [r[0] for r in conn.execute(
            "SELECT DISTINCT centro_custo FROM car_faturado WHERE centro_custo IS NOT NULL "
            "AND TRIM(centro_custo) <> '' AND centro_custo NOT LIKE '(%' ORDER BY 1")]
    except Exception:  # noqa: BLE001 -- banco sem o espelho do faturado: só os padrão
        usados = []
    # O 'boleto' minúsculo do espelho é a mesma coisa que forma de pagamento,
    # não centro: fica de fora para a lista não oferecer dois nomes iguais.
    usados = [u for u in usados if u.lower() not in {"boleto"}]
    return usados + [c for c in t.CENTROS_PADRAO if c not in usados]


def opcoes(conn) -> dict:
    return {"categorias": list(t.CATEGORIAS), "centros_custo": centros_de_custo(conn),
            "formas_pagamento": list(t.FORMAS_DE_PAGAMENTO)}


def _gasto(r) -> dict:
    d = dict(r)
    d["valor"] = reais(d["valor_centavos"])
    d["anulado"] = bool(d["anulado_em"])
    return d


def um_gasto(conn, gasto_id: int) -> dict:
    r = conn.execute("SELECT * FROM gasto WHERE id = ?", (gasto_id,)).fetchone()
    if r is None:
        raise NaoAchado(f"gasto {gasto_id} não existe")
    return _gasto(r)


def _competencia(c: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", c or ""):
        raise Recusa(f"competência inválida: {c!r} (use AAAA-MM)")
    return c


def _data(d: str) -> str:
    try:
        return date.fromisoformat(d).isoformat()
    except (TypeError, ValueError):
        raise Recusa(f"data inválida: {d!r} (use AAAA-MM-DD)") from None


def _validar_gasto(conn, campos: dict) -> dict:
    v = {}
    if "data" in campos:
        v["data"] = _data(campos["data"])
    if campos.get("competencia"):
        v["competencia"] = _competencia(campos["competencia"])
    if "descricao" in campos:
        if not (campos["descricao"] or "").strip():
            raise Recusa("a descrição não pode ficar vazia")
        v["descricao"] = campos["descricao"].strip()
    if "valor" in campos:
        v["valor_centavos"] = centavos_de(campos["valor"])
    if "categoria" in campos:
        if campos["categoria"] not in t.CATEGORIAS:
            raise Recusa(f"categoria fora da lista: {campos['categoria']!r}")
        v["categoria"] = campos["categoria"]
    if "centro_custo" in campos:
        if campos["centro_custo"] not in centros_de_custo(conn):
            raise Recusa(f"centro de custo fora da lista: {campos['centro_custo']!r}")
        v["centro_custo"] = campos["centro_custo"]
    if "forma_pagamento" in campos and campos["forma_pagamento"]:
        if campos["forma_pagamento"] not in t.FORMAS_DE_PAGAMENTO:
            raise Recusa(f"forma de pagamento fora da lista: {campos['forma_pagamento']!r}")
        v["forma_pagamento"] = campos["forma_pagamento"]
    for k in ("fornecedor", "observacao"):
        if k in campos:
            v[k] = (campos[k] or "").strip() or None
    return v


def criar_gasto(conn, campos: dict, por: str) -> dict:
    for obrig in ("data", "descricao", "valor", "categoria", "centro_custo"):
        if campos.get(obrig) in (None, ""):
            raise Recusa(f"campo obrigatório: {obrig}")
    v = _validar_gasto(conn, campos)
    v.setdefault("competencia", v["data"][:7])
    cols = list(v) + ["por", "criado_em"]
    vals = list(v.values()) + [por, t.agora()]
    cur = conn.execute(f"INSERT INTO gasto ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)
    return um_gasto(conn, cur.lastrowid)


def editar_gasto(conn, gasto_id: int, campos: dict, por: str) -> dict:
    atual = um_gasto(conn, gasto_id)
    if atual["anulado"]:
        raise Conflito("gasto anulado não se edita -- lance outro")
    v = _validar_gasto(conn, {k: x for k, x in campos.items() if x is not None})
    if not v:
        return atual
    v["atualizado_em"] = t.agora()
    v["por"] = por
    conn.execute(f"UPDATE gasto SET {', '.join(k + ' = ?' for k in v)} WHERE id = ?",
                 list(v.values()) + [gasto_id])
    return um_gasto(conn, gasto_id)


def anular_gasto(conn, gasto_id: int, motivo: str, por: str) -> dict:
    atual = um_gasto(conn, gasto_id)
    if atual["anulado"]:
        return atual
    if not (motivo or "").strip():
        raise Recusa("anular pede o motivo")
    conn.execute("UPDATE gasto SET anulado_em = ?, anulado_por = ?, motivo_anulacao = ? WHERE id = ?",
                 (t.agora(), por, motivo.strip(), gasto_id))
    return um_gasto(conn, gasto_id)


def listar_gastos(conn, competencia=None, categoria=None, centro_custo=None,
                  incluir_anulados: bool = False) -> dict:
    onde, vals = [], []
    if competencia:
        onde.append("competencia = ?")
        vals.append(_competencia(competencia))
    if categoria:
        onde.append("categoria = ?")
        vals.append(categoria)
    if centro_custo:
        onde.append("centro_custo = ?")
        vals.append(centro_custo)
    if not incluir_anulados:
        onde.append("anulado_em IS NULL")
    where = (" WHERE " + " AND ".join(onde)) if onde else ""
    linhas = [_gasto(r) for r in conn.execute(
        f"SELECT * FROM gasto{where} ORDER BY data DESC, id DESC", vals)]
    validos = [g for g in linhas if not g["anulado"]]
    total = sum(g["valor_centavos"] for g in validos)
    por_cat: dict[str, int] = {}
    for g in validos:
        por_cat[g["categoria"]] = por_cat.get(g["categoria"], 0) + g["valor_centavos"]
    return {
        "gastos": linhas,
        "total_centavos": total,
        "total": reais(total),
        "por_categoria": [{"categoria": k, "total_centavos": v, "total": reais(v)}
                          for k, v in sorted(por_cat.items(), key=lambda kv: -kv[1])],
    }


def csv_gastos(conn, competencia=None) -> bytes:
    d = listar_gastos(conn, competencia=competencia)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["Data", "Competência", "Descrição", "Valor", "Categoria",
                "Centro de custo", "Fornecedor", "Forma de pagamento", "Observação", "Lançado por"])
    for g in d["gastos"]:
        w.writerow([g["data"], g["competencia"], g["descricao"], reais_csv(g["valor_centavos"]),
                    g["categoria"], g["centro_custo"], g["fornecedor"] or "",
                    g["forma_pagamento"] or "", g["observacao"] or "", g["por"] or ""])
    return ("﻿" + buf.getvalue()).encode("utf-8")
