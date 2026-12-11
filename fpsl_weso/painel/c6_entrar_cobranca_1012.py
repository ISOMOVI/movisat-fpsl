"""ENTRAR NA COBRANÇA — as placas ativas que ninguém cobra (10/12/2026, F12).

🔵 Dele (10/12): *"6+187 acho que sim"* — as placas ATIVAS no contrato e na
WESO sem nenhuma linha cobrável na planilha entram na cobrança. A lista que ele
recebeu é a `Desktop\\placas_sem_cobranca_101226.md` (329 placas, 92 clientes);
ela é carregada na `car_entrada_candidata` pelo script
`scripts/c6_entrar_cobranca_1012_tabelas.py` e só ELA é oferecida.

📏 NENHUM CAMINHO DE HOJE SERVIA (medido pela F6): reaplicar os termos põe as
placas sem valor e mexe fora da lista; o pareamento só oferece placa que NÃO
está ativa; o preço por termo não cria linha. Daí esta ação.

É UMA FERRAMENTA: quem senta na tela decide, placa a placa —
  · a competência de entrada (padrão: a primeira aberta a partir do mês atual);
  · o valor (o proposto vem com a fonte; sem preço só entra com valor digitado);
  · nada grava sem a confirmação do resumo (N placas · R$ soma/mês): o servidor
    recalcula o resumo e recusa se não bater com o que a tela mostrou.

ONDE A LINHA MORA: na própria `carteira_placa` (COBRÁVEL, fonte
`entrar_cobranca`), porque é dela que a pré-fatura lê (*"a planilha é a lei"*).
📏 Ela SOBREVIVE: a carga da planilha é de uma passada só (D26, dele: *"não
haverá outro upload em larga escala"*) e não apaga nada — a segunda passada é
recusada pelo índice único da `carteira_executado`. A competência de entrada
fica no registro (`car_entrada_cobranca`); a pré-fatura não conta a linha antes
dela (`car_prefatura._fora_por_entrada`).

🚨 DINHEIRO É TEXTO, como a carteira guarda (`'81,9055'`). Soma em `Decimal`,
nunca `SUM` do SQLite (`"77,22"` vira 77).

DESFAZER: apaga a linha que criou (ou devolve a que reativou ao estado de antes)
e grava `ANULA` na ficha. Recusado se a competência de entrada já foi fechada.
"""
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from . import carteira_inventario as inv

FONTE = "entrar_cobranca"
COBRAVEL = "COBRAVEL"
LISTA = "placas_sem_cobranca_101226"

# A "fonte" do valor proposto, como a lista da F6 a escreveu.
FONTES = {
    "da_placa": "o que a planilha cobrava desta placa",
    "unico": "valor único das placas do cliente",
    "mais_comum": "valor mais comum do cliente",
    "sem_preco": "sem preço",
}


class Recusa(ValueError):
    """Entrada recusada por regra: 400 com a frase."""


class SemTabela(RuntimeError):
    """As tabelas do script ainda não estão no banco."""


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── tabelas (quem cria é o SCRIPT; a rota nunca cria) ─────────────────────────
def criar(conn) -> None:
    """As duas tabelas desta ação. Idempotente."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS car_entrada_candidata (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            lista          TEXT    NOT NULL,
            cnpj           TEXT    NOT NULL,
            cliente        TEXT,
            placa_chave    TEXT    NOT NULL,
            placa_texto    TEXT    NOT NULL,
            -- 'planilha_parou' (tem linha, nenhuma cobrável) · 'sem_linha'
            grupo          TEXT    NOT NULL,
            termo_numero   TEXT,
            termo_id       INTEGER,
            tipo_termo     TEXT,
            ativa_desde    TEXT,
            weso_cadastro  TEXT,
            weso_perfil    TEXT,
            weso_modelo    TEXT,
            -- como a lista mostrou a(s) linha(s) da planilha desta placa
            planilha       TEXT,
            -- TEXTO como a carteira guarda; NULO = sem preço (nunca 0)
            valor_proposto TEXT,
            fonte_codigo   TEXT    NOT NULL,
            fonte_texto    TEXT,
            outro_cliente  INTEGER NOT NULL DEFAULT 0,
            em_2_contratos INTEGER NOT NULL DEFAULT 0,
            carregado_em   TEXT    NOT NULL,
            UNIQUE (cnpj, placa_chave)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS car_entrada_cobranca (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            cnpj               TEXT    NOT NULL,
            placa_chave        TEXT    NOT NULL,
            placa_texto        TEXT,
            numero             TEXT    NOT NULL,
            valor              TEXT    NOT NULL,
            fonte_do_valor     TEXT,
            -- 'AAAA-MM': a pré-fatura não conta a linha antes disto
            competencia_inicio TEXT    NOT NULL,
            carteira_placa_id  INTEGER,
            -- 1 = a linha foi criada; 0 = uma linha existente foi reativada
            criou_linha        INTEGER NOT NULL,
            -- a linha reativada como estava (JSON), para o Desfazer
            anterior_json      TEXT,
            ficha_id           INTEGER,
            por                TEXT    NOT NULL,
            criado_em          TEXT    NOT NULL,
            desfeito_em        TEXT,
            desfeito_por       TEXT
        )
    """)
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_car_entrada_cobranca_ativa
                      ON car_entrada_cobranca(desfeito_em, carteira_placa_id)""")


def _tem(conn, tabela) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (tabela,)).fetchone() is not None


def _exigir_tabelas(conn) -> None:
    if not (_tem(conn, "car_entrada_candidata") and _tem(conn, "car_entrada_cobranca")):
        raise SemTabela("a lista de placas ativas sem cobrança ainda não foi carregada "
                        "no servidor")


# ── a carga da lista (o script chama) ─────────────────────────────────────────
def _codigo_da_fonte(texto: str, valor: str) -> str:
    t = (texto or "").lower()
    if not (valor or "").strip() or t.startswith("sem preço"):
        return "sem_preco"
    if "desta placa" in t:
        return "da_placa"
    if "único" in t or "unico" in t:
        return "unico"
    if "mais comum" in t:
        return "mais_comum"
    return "da_placa"


def carregar_lista(conn, linhas, lista: str = LISTA) -> dict:
    """Carrega as linhas do CSV da F6 (dicts). Idempotente pelo (cnpj, placa)."""
    criar(conn)
    n = {"lidas": 0, "novas": 0, "ja_estavam": 0}
    agora = _agora()
    for r in linhas:
        n["lidas"] += 1
        cnpj = re.sub(r"\D", "", r.get("cnpj") or "")
        k = inv.chave(r.get("chave") or r.get("placa"))
        valor = (r.get("valor_proposto") or "").strip() or None
        try:
            termo_id = int(r.get("termo_id")) if (r.get("termo_id") or "").strip() else None
        except ValueError:
            termo_id = None
        cur = conn.execute(
            """INSERT OR IGNORE INTO car_entrada_candidata
                 (lista, cnpj, cliente, placa_chave, placa_texto, grupo, termo_numero,
                  termo_id, tipo_termo, ativa_desde, weso_cadastro, weso_perfil,
                  weso_modelo, planilha, valor_proposto, fonte_codigo, fonte_texto,
                  outro_cliente, em_2_contratos, carregado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (lista, cnpj, r.get("cliente"), k, r.get("placa") or k,
             "planilha_parou" if "parou" in (r.get("grupo") or "") else "sem_linha",
             (r.get("termo") or "").strip() or None, termo_id, r.get("tipo_termo"),
             r.get("ativa_no_contrato_desde"), r.get("weso_cadastro"),
             r.get("weso_perfil"), r.get("weso_modelo"),
             None if (r.get("planilha") or "").strip() in ("", "—") else r.get("planilha"),
             valor, _codigo_da_fonte(r.get("fonte_do_valor"), valor or ""),
             r.get("fonte_do_valor"),
             1 if (r.get("linha_da_planilha_e_de_outro_cliente") or "").strip() else 0,
             1 if (r.get("placa_em_2_contratos") or "").strip() else 0, agora))
        n["novas" if cur.rowcount else "ja_estavam"] += 1
    return n


# ── competência ───────────────────────────────────────────────────────────────
def _mais_um(c: str) -> str:
    a, m = int(c[:4]), int(c[5:7])
    return f"{a + (m == 12)}-{1 if m == 12 else m + 1:02d}"


def _fechadas(conn, cnpj: str | None = None) -> set:
    """Competências com lote fechado. Sem `cnpj`: só os lotes da carteira
    inteira; com `cnpj`: também os lotes só daquele cliente."""
    if not _tem(conn, "car_leitura"):
        return set()
    if cnpj is None:
        return {c for (c,) in conn.execute(
            "SELECT DISTINCT competencia FROM car_leitura WHERE escopo = 'lote' "
            "AND cnpj IS NULL")}
    return {c for (c,) in conn.execute(
        "SELECT DISTINCT competencia FROM car_leitura WHERE escopo = 'lote' "
        "AND (cnpj IS NULL OR cnpj = ?)", (cnpj,))}


def competencia_padrao(conn, hoje: date | None = None) -> str:
    """A primeira competência ABERTA a partir do mês de hoje (sem lote fechado)."""
    c = (hoje or date.today()).strftime("%Y-%m")
    fechadas = _fechadas(conn)
    while c in fechadas:
        c = _mais_um(c)
    return c


def _validar_competencia(conn, c, cnpj, hoje=None) -> str:
    c = str(c or "").strip()
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", c):
        raise Recusa(f"competência inválida: {c or '(vazia)'} (use AAAA-MM)")
    if c in _fechadas(conn, cnpj):
        raise Recusa(f"a competência {c[5:]}/{c[:4]} já foi fechada")
    padrao = competencia_padrao(conn, hoje)
    if c < padrao:
        raise Recusa(f"a entrada começa em {padrao[5:]}/{padrao[:4]} ou depois")
    return c


# ── valor ─────────────────────────────────────────────────────────────────────
def _decimal(texto) -> Decimal | None:
    s = str(texto if texto is not None else "").strip().replace("R$", "").replace(" ", "")
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _valor_texto(bruto) -> str:
    """O valor como a carteira guarda: vírgula decimal, nunca 0, até 4 casas."""
    d = _decimal(bruto)
    if d is None:
        raise Recusa(f"valor inválido: {bruto!r}")
    if d <= 0:
        raise Recusa("o valor tem de ser maior que zero")
    if -d.as_tuple().exponent > 4:
        raise Recusa(f"valor com casas demais: {bruto}")
    s = str(bruto).strip().replace("R$", "").replace(" ", "")
    if "," in s:
        return s.replace(".", "")          # "1.234,56" -> "1234,56"
    return s.replace(".", ",")             # "89.90" -> "89,90"


def _brl(d: Decimal) -> str:
    q = d.quantize(Decimal("0.01"))
    inteiro, dec = f"{q:.2f}".split(".")
    sinal = "-" if inteiro.startswith("-") else ""
    inteiro = inteiro.lstrip("-")
    grupos = []
    while len(inteiro) > 3:
        grupos.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    grupos.insert(0, inteiro)
    return f"{sinal}{'.'.join(grupos)},{dec}"


# ── a lista para a tela ───────────────────────────────────────────────────────
def _situacao_no_contrato(conn, cnpj, k):
    r = conn.execute("SELECT situacao FROM contrato_placa WHERE cnpj=? AND placa_chave=?",
                     (cnpj, k)).fetchone()
    return r[0] if r else None


def _cobrada_por(conn, k):
    """A linha COBRÁVEL COM VALOR desta placa, em qualquer cliente, ou None."""
    return conn.execute(
        "SELECT id, cnpj, fonte FROM carteira_placa WHERE placa_chave=? AND situacao=? "
        "AND valor_vigente IS NOT NULL AND trim(valor_vigente) <> '' ORDER BY id DESC LIMIT 1",
        (k, COBRAVEL)).fetchone()


def _nome(conn, cnpj):
    r = conn.execute("SELECT nome FROM contrato_cliente WHERE cnpj=?", (cnpj,)).fetchone()
    return r[0] if r else None


def _outro_cliente(conn, cnpj, k):
    r = conn.execute("SELECT cnpj FROM carteira_placa WHERE placa_chave=? AND cnpj<>? "
                     "ORDER BY id DESC LIMIT 1", (k, cnpj)).fetchone()
    return (_nome(conn, r[0]) or r[0]) if r else None


def _separada(conn, c: dict):
    """Por que a placa vem num grupo à parte, DESMARCADA. None = não vem."""
    motivos = []
    if (c["tipo_termo"] or "").upper().startswith("EMPRESTIMO"):
        motivos.append("termo de empréstimo/teste")
    if c["outro_cliente"]:
        outro = _outro_cliente(conn, c["cnpj"], c["placa_chave"])
        motivos.append("a última linha da planilha é de outro cliente"
                       + (f" ({outro})" if outro else ""))
    return "; ".join(motivos) or None


def lista(conn, hoje: date | None = None) -> dict:
    """As placas da lista que ainda podem entrar, as à parte e as que entraram."""
    _exigir_tabelas(conn)
    cols = [d[1] for d in conn.execute("PRAGMA table_info(car_entrada_candidata)")]
    ativas = {(r[0], r[1]): r for r in conn.execute(
        "SELECT cnpj, placa_chave, id, valor, competencia_inicio, por, criado_em, "
        "fonte_do_valor FROM car_entrada_cobranca WHERE desfeito_em IS NULL")}
    placas, separadas, saiu = [], [], {"fora_do_contrato": 0, "ja_cobrada": 0}
    for row in conn.execute("SELECT * FROM car_entrada_candidata ORDER BY cliente, placa_texto"):
        c = dict(zip(cols, row))
        if (c["cnpj"], c["placa_chave"]) in ativas:
            continue
        if _situacao_no_contrato(conn, c["cnpj"], c["placa_chave"]) not in inv.SUSTENTADA:
            saiu["fora_do_contrato"] += 1
            continue
        if _cobrada_por(conn, c["placa_chave"]):
            saiu["ja_cobrada"] += 1
            continue
        item = {
            "cnpj": c["cnpj"], "cliente": c["cliente"] or _nome(conn, c["cnpj"]),
            "placa_chave": c["placa_chave"], "placa": c["placa_texto"],
            "grupo": c["grupo"], "termo": c["termo_numero"], "tipo_termo": c["tipo_termo"],
            "ativa_desde": c["ativa_desde"], "weso_cadastro": c["weso_cadastro"],
            "weso_perfil": c["weso_perfil"], "planilha": c["planilha"],
            "valor_proposto": c["valor_proposto"], "fonte": c["fonte_codigo"],
            "fonte_texto": c["fonte_texto"] or FONTES.get(c["fonte_codigo"]),
            "em_2_contratos": bool(c["em_2_contratos"]),
        }
        motivo = _separada(conn, c)
        if motivo:
            item["motivo_separada"] = motivo
            separadas.append(item)
        else:
            placas.append(item)
    entraram = [{"id": r[2], "cnpj": r[0], "placa_chave": r[1],
                 "placa": (conn.execute("SELECT placa_texto FROM car_entrada_candidata WHERE "
                                        "cnpj=? AND placa_chave=?", r[:2]).fetchone() or [r[1]])[0],
                 "cliente": _nome(conn, r[0]), "valor": r[3], "competencia_inicio": r[4],
                 "por": r[5], "criado_em": r[6], "fonte_do_valor": r[7]}
                for r in sorted(ativas.values(), key=lambda x: -x[2])]
    return {"competencia_padrao": competencia_padrao(conn, hoje),
            "placas": placas, "separadas": separadas, "entraram": entraram,
            "fora_da_lista": saiu}


# ── conferir e entrar ─────────────────────────────────────────────────────────
def _candidata(conn, cnpj, k):
    cols = [d[1] for d in conn.execute("PRAGMA table_info(car_entrada_candidata)")]
    r = conn.execute("SELECT * FROM car_entrada_candidata WHERE cnpj=? AND placa_chave=?",
                     (cnpj, k)).fetchone()
    return dict(zip(cols, r)) if r else None


def _preparar(conn, itens, hoje=None) -> list:
    """Valida o lote INTEIRO antes de qualquer escrita. Devolve as entradas."""
    if not isinstance(itens, list) or not itens:
        raise Recusa("nenhuma placa escolhida")
    vistas, saida = set(), []
    for it in itens:
        cnpj = re.sub(r"\D", "", str((it or {}).get("cnpj") or ""))
        k = inv.chave((it or {}).get("placa_chave") or (it or {}).get("placa") or "")
        if not cnpj or not k:
            raise Recusa("cada placa precisa de cnpj e placa")
        if k in vistas:
            raise Recusa(f"a placa {k} veio duas vezes no lote")
        vistas.add(k)
        c = _candidata(conn, cnpj, k)
        if not c:
            raise Recusa(f"{k} não está na lista de placas ativas sem cobrança deste cliente")
        if conn.execute("SELECT 1 FROM car_entrada_cobranca WHERE cnpj=? AND placa_chave=? "
                        "AND desfeito_em IS NULL", (cnpj, k)).fetchone():
            raise Recusa(f"{c['placa_texto']} já entrou na cobrança")
        if _situacao_no_contrato(conn, cnpj, k) not in inv.SUSTENTADA:
            raise Recusa(f"{c['placa_texto']} não está mais ativa no contrato deste cliente")
        if _cobrada_por(conn, k):
            raise Recusa(f"{c['placa_texto']} já tem linha cobrável na carteira")
        bruto = it.get("valor")
        if bruto in (None, ""):
            raise Recusa(f"{c['placa_texto']}: sem valor — digite o valor mensal")
        valor = _valor_texto(bruto)
        comp = _validar_competencia(conn, it.get("competencia_inicio"), cnpj, hoje)
        proposto = (c["valor_proposto"] or "").strip()
        fonte = (c["fonte_texto"] or FONTES.get(c["fonte_codigo"])
                 if proposto and _decimal(proposto) == _decimal(valor)
                 else "digitado na tela")
        saida.append({"cnpj": cnpj, "k": k, "texto": c["placa_texto"], "valor": valor,
                      "comp": comp, "fonte": fonte, "cand": c})
    return saida


def _resumo(entradas) -> dict:
    soma = sum((_decimal(e["valor"]) for e in entradas), Decimal(0))
    return {"placas": len(entradas), "soma": _brl(soma),
            "clientes": len({e["cnpj"] for e in entradas})}


def conferir(conn, itens, hoje=None) -> dict:
    """O resumo que a tela mostra para confirmar. NÃO grava."""
    _exigir_tabelas(conn)
    entradas = _preparar(conn, itens, hoje)
    return {"resumo": _resumo(entradas),
            "placas": [{"cnpj": e["cnpj"], "placa_chave": e["k"], "placa": e["texto"],
                        "valor": e["valor"], "competencia_inicio": e["comp"],
                        "fonte_do_valor": e["fonte"]} for e in entradas]}


def _numero(conn, cnpj, k, cand) -> str:
    """O número de contrato da linha: o da última linha da planilha desta placa
    neste cliente; senão o do termo vigente; senão o único do cliente."""
    r = conn.execute("SELECT numero FROM carteira_placa WHERE cnpj=? AND placa_chave=? "
                     "ORDER BY id DESC LIMIT 1", (cnpj, k)).fetchone()
    if r and r[0]:
        return str(r[0])
    if cand.get("termo_numero"):
        return str(cand["termo_numero"])
    nums = [n for (n,) in conn.execute("SELECT numero FROM carteira_contrato WHERE cnpj=?",
                                       (cnpj,))] if _tem(conn, "carteira_contrato") else []
    return str(nums[0]) if len(nums) == 1 else cnpj


_CAMPOS_REATIVAR = ("situacao", "valor_vigente", "valor_motivo", "vigente_desde",
                    "encerra_em", "fonte", "por")


def entrar(conn, itens, resumo: dict | None, por: str, hoje=None) -> dict:
    """Grava o lote INTEIRO (tudo ou nada). `resumo` é o que a tela mostrou ao
    confirmar: se não bater com o recalculado, nada grava."""
    _exigir_tabelas(conn)
    entradas = _preparar(conn, itens, hoje)
    agora_resumo = _resumo(entradas)
    if not resumo or int(resumo.get("placas") or -1) != agora_resumo["placas"] \
            or str(resumo.get("soma") or "") != agora_resumo["soma"]:
        raise Recusa("o resumo confirmado não bate com o lote "
                     f"({agora_resumo['placas']} placas · R$ {agora_resumo['soma']}/mês): "
                     "confira de novo")
    feitas = []
    for e in entradas:
        cnpj, k, valor, comp = e["cnpj"], e["k"], e["valor"], e["comp"]
        numero = _numero(conn, cnpj, k, e["cand"])
        motivo = f"entrou na cobrança pela tela (placa ativa sem cobrança); valor: {e['fonte']}"
        existente = conn.execute(
            "SELECT id, " + ", ".join(_CAMPOS_REATIVAR) + " FROM carteira_placa "
            "WHERE cnpj=? AND placa_chave=? AND ((situacao=? AND (valor_vigente IS NULL OR "
            "trim(valor_vigente)='')) OR (numero=? AND item='')) ORDER BY id LIMIT 1",
            (cnpj, k, COBRAVEL, numero)).fetchone()
        if existente:
            lid = existente[0]
            anterior = json.dumps(dict(zip(_CAMPOS_REATIVAR, existente[1:])), ensure_ascii=False)
            conn.execute(
                "UPDATE carteira_placa SET situacao=?, valor_vigente=?, valor_motivo=?, "
                "vigente_desde=?, encerra_em=NULL, fonte=?, por=? WHERE id=?",
                (COBRAVEL, valor, motivo, comp, FONTE, por, lid))
            criou = 0
        else:
            cur = conn.execute(
                """INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto, placa_tipo,
                       item, valor_vigente, valor_motivo, vigente_desde, situacao, fonte, por,
                       criado_em)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cnpj, numero, k, e["texto"], inv._tipo_da_placa(e["texto"], k), "", valor,
                 motivo, comp, COBRAVEL, FONTE, por, _agora()))
            lid, anterior, criou = cur.lastrowid, None, 1
        fid = conn.execute(
            """INSERT INTO carteira_ficha (cnpj, numero, placa_chave, item, acao, valor_de,
                   valor_para, competencia, fonte, motivo, por, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cnpj, numero, k, "", "ENTRA", None, valor, comp, FONTE, motivo, por,
             _agora())).lastrowid
        rid = conn.execute(
            """INSERT INTO car_entrada_cobranca (cnpj, placa_chave, placa_texto, numero, valor,
                   fonte_do_valor, competencia_inicio, carteira_placa_id, criou_linha,
                   anterior_json, ficha_id, por, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cnpj, k, e["texto"], numero, valor, e["fonte"], comp, lid, criou, anterior, fid,
             por, _agora())).lastrowid
        feitas.append({"id": rid, "cnpj": cnpj, "placa_chave": k, "placa": e["texto"],
                       "valor": valor, "competencia_inicio": comp, "carteira_placa_id": lid})
    return {"resumo": agora_resumo, "entraram": feitas}


def desfazer(conn, registro_id, por: str) -> dict:
    _exigir_tabelas(conn)
    try:
        rid = int(registro_id)
    except (TypeError, ValueError):
        raise Recusa("registro inválido")
    r = conn.execute(
        "SELECT cnpj, placa_chave, numero, valor, competencia_inicio, carteira_placa_id, "
        "criou_linha, anterior_json, ficha_id, desfeito_em FROM car_entrada_cobranca WHERE id=?",
        (rid,)).fetchone()
    if not r:
        raise Recusa("esta entrada não existe")
    cnpj, k, numero, valor, comp, lid, criou, anterior, fid, desfeito = r
    if desfeito:
        raise Recusa("esta entrada já foi desfeita")
    fechadas = sorted(c for c in _fechadas(conn, cnpj) if c >= comp)
    if fechadas:
        raise Recusa(f"a competência {fechadas[0][5:]}/{fechadas[0][:4]} já foi fechada com "
                     "esta placa: para tirar, use a saída da placa")
    if criou:
        conn.execute("DELETE FROM carteira_placa WHERE id=? AND fonte=?", (lid, FONTE))
    else:
        antes = json.loads(anterior or "{}")
        conn.execute("UPDATE carteira_placa SET " + ", ".join(f"{c}=?" for c in _CAMPOS_REATIVAR)
                     + " WHERE id=?", tuple(antes.get(c) for c in _CAMPOS_REATIVAR) + (lid,))
    conn.execute(
        """INSERT INTO carteira_ficha (cnpj, numero, placa_chave, item, acao, valor_de,
               valor_para, competencia, fonte, motivo, por, criado_em, anula_id)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (cnpj, numero, k, "", "ANULA", valor, None, comp, FONTE,
         "entrada na cobrança desfeita", por, _agora(), fid))
    conn.execute("UPDATE car_entrada_cobranca SET desfeito_em=?, desfeito_por=? WHERE id=?",
                 (_agora(), por, rid))
    return {"id": rid, "cnpj": cnpj, "placa_chave": k, "desfeito": True}
