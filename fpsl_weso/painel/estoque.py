"""Estoque (09/12/2026): espelho do Harmonit, saldo, Compras, Inventário.

As telas moram no MoviZap (`EST_1.1` Resumo, `EST_1.2` Compras, `EST_1.3`
Inventário, `EST_1.4` Base tecnológica, `EST_1.5` Relatórios) e falam com
estas rotas pela ponte (`/api/fpsl/estoque/...`). Doc dono:
`docs/fpsl/36_Estoque.md`.

🔵 DECISÕES DELE (09/12):
- saldo: *"tenho planilhas que serão importadas futuramente, pode nascer
  zerados"* -- `estoque_saldo` nasce VAZIO (= zero) e só muda por Compra
  recebida ou Inventário;
- Compras: *"ambos, mas nasce desligada o do harmonit, mas deixe pronto"* --
  a ida ao Harmonit existe (`enviar_ao_harmonit`) atrás do interruptor
  `harmonit_compras_ativo`, que nasce DESLIGADO;
- correções (produto sem grupo, chip sem plano/ICCID): *"nasce zerado, depois
  conciliamos com os tipos das planilhas"* -- só contadas, nada corrigido;
- "Rotativo" e "Reutilizáveis" são ESTADOS do aparelho (`LOCAL_ESTADO`).

🚨 O ESPELHO SÓ LÊ (4-6 chamadas por passada: locais, produtos paginados,
rastreadores, chips). Roda 1×/dia quando ligado, e a qualquer hora pelo
"Atualizar agora". Nasce DESLIGADO, como o espelho do faturado.

🚨 DINHEIRO EM CENTAVOS INTEIROS (`centavos_de`, o mesmo dos Gastos) e
QUANTIDADE INTEIRA. Histórico (`estoque_movimento`) é imutável: saldo só
muda com uma linha de movimento que diz de onde veio.
"""
import asyncio
import json
import logging
import sqlite3
from datetime import date, datetime, timezone

from .. import storage
from ..harmonit_client import harmonit_get, harmonit_post  # noqa: F401 (duplo nos testes)
from .cobranca_gastos import Conflito, NaoAchado, Recusa, centavos_de

log = logging.getLogger("fpsl.estoque")

# Os locais do Harmonit que são ESTADO do aparelho (decisão dele, 09/12).
LOCAL_ESTADO = {1068: "novo", 1069: "rotativo", 107: "reutilizavel", 489: "danificado"}
ESTADOS = ("novo", "rotativo", "reutilizavel", "danificado")
ROTULO_ESTADO = {"novo": "Novo", "rotativo": "Rotativo", "reutilizavel": "Reutilizável",
                 "danificado": "Danificado"}
ITEM_TIPOS = ("produto", "modelo")   # produto do Harmonit, ou modelo de rastreador
INTERRUPTORES = {"espelho_ativo": False, "harmonit_compras_ativo": False}
INTERVALO_ESPELHO = 24 * 60 * 60
TAKE = 500


def agora() -> str:
    return datetime.now(timezone.utc).isoformat()


# ─────────────────────────────────────────────────────────────────────────────
# Tabelas
# ─────────────────────────────────────────────────────────────────────────────
def criar(conn) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS estoque_config (
            chave TEXT PRIMARY KEY, valor TEXT NOT NULL, atualizado_em TEXT, por TEXT);
        CREATE TABLE IF NOT EXISTS estoque_local (
            harmonit_id INTEGER PRIMARY KEY, descricao TEXT NOT NULL, tipo TEXT,
            principal INTEGER NOT NULL DEFAULT 0, inativo INTEGER NOT NULL DEFAULT 0,
            lido_em TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS estoque_produto (
            harmonit_id INTEGER PRIMARY KEY, codigo TEXT, descricao TEXT NOT NULL,
            descricao_resumida TEXT, tipo TEXT, situacao TEXT, grupo TEXT,
            grupo_n1_id INTEGER, grupo_n2_id INTEGER, grupo_n3_id INTEGER,
            unidade TEXT, centro TEXT, lido_em TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS estoque_rastreador (
            harmonit_id INTEGER PRIMARY KEY, equipamento TEXT, modelo TEXT, modelo_id INTEGER,
            instalado INTEGER NOT NULL DEFAULT 0, placa TEXT, veiculo_id INTEGER,
            sim_card_id INTEGER, numero_chip TEXT, numero_linha TEXT, lido_em TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS estoque_chip (
            harmonit_id INTEGER PRIMARY KEY, numero_chip TEXT, numero_linha TEXT,
            operadora_id INTEGER, lido_em TEXT NOT NULL);
        -- O SALDO. Nasce VAZIO = zero (decisão dele). Chave: o item, o local
        -- (opcional) e o ESTADO do aparelho.
        CREATE TABLE IF NOT EXISTS estoque_saldo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_tipo TEXT NOT NULL, item_ref TEXT NOT NULL, descricao TEXT,
            local_id INTEGER NOT NULL DEFAULT 0, estado TEXT NOT NULL,
            quantidade INTEGER NOT NULL DEFAULT 0, atualizado_em TEXT NOT NULL, por TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS ux_estoque_saldo
            ON estoque_saldo (item_tipo, item_ref, local_id, estado);
        -- O HISTÓRICO, imutável: todo saldo muda por uma linha daqui.
        CREATE TABLE IF NOT EXISTS estoque_movimento (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_tipo TEXT NOT NULL, item_ref TEXT NOT NULL, local_id INTEGER NOT NULL DEFAULT 0,
            estado TEXT NOT NULL, delta INTEGER NOT NULL, saldo_depois INTEGER NOT NULL,
            origem TEXT NOT NULL, ref_id INTEGER, motivo TEXT, por TEXT, criado_em TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_estoque_mov_item ON estoque_movimento (item_tipo, item_ref);
        CREATE TABLE IF NOT EXISTS estoque_compra (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL, fornecedor TEXT NOT NULL,
            item_tipo TEXT NOT NULL, item_ref TEXT NOT NULL, descricao TEXT NOT NULL,
            quantidade INTEGER NOT NULL,
            valor_unitario_centavos INTEGER NOT NULL, valor_total_centavos INTEGER NOT NULL,
            local_id INTEGER NOT NULL DEFAULT 0, estado TEXT NOT NULL,
            nota TEXT, observacao TEXT, por TEXT, criado_em TEXT NOT NULL,
            recebida_em TEXT, recebida_por TEXT, series TEXT,
            harmonit_enviado_em TEXT, harmonit_resultado TEXT,
            anulado_em TEXT, anulado_por TEXT, motivo_anulacao TEXT);
        CREATE TABLE IF NOT EXISTS estoque_inventario (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            local_id INTEGER NOT NULL DEFAULT 0, estado TEXT NOT NULL,
            motivo TEXT NOT NULL, itens INTEGER NOT NULL, por TEXT, criado_em TEXT NOT NULL);
    """)


def _connect():
    conn = sqlite3.connect(storage.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


async def exec_(fn, *a, **kw):
    def _run():
        with _connect() as conn:
            criar(conn)
            r = fn(conn, *a, **kw)
            conn.commit()
            return r
    return await asyncio.get_running_loop().run_in_executor(None, _run)


# ─────────────────────────────────────────────────────────────────────────────
# Interruptores (nascem DESLIGADOS)
# ─────────────────────────────────────────────────────────────────────────────
def interruptores(conn) -> dict:
    lidos = dict(conn.execute("SELECT chave, valor FROM estoque_config").fetchall())
    return {k: (lidos.get(k, "true" if v else "false") == "true") for k, v in INTERRUPTORES.items()}


def definir_interruptores(conn, campos: dict, por: str) -> dict:
    for k, v in campos.items():
        if k not in INTERRUPTORES or v is None:
            continue
        conn.execute("INSERT INTO estoque_config (chave, valor, atualizado_em, por) VALUES (?,?,?,?) "
                     "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor, "
                     "atualizado_em=excluded.atualizado_em, por=excluded.por",
                     (k, "true" if v else "false", agora(), por))
    return interruptores(conn)


def _cfg(conn, chave):
    r = conn.execute("SELECT valor FROM estoque_config WHERE chave=?", (chave,)).fetchone()
    return r[0] if r else None


# ─────────────────────────────────────────────────────────────────────────────
# Espelho do Harmonit (SÓ LEITURA)
# ─────────────────────────────────────────────────────────────────────────────
def _lista(r):
    d = r.get("data", r) if isinstance(r, dict) else r
    if isinstance(d, dict) and isinstance(d.get("data"), list):
        return d["data"], d.get("totalRegistros")
    return (d if isinstance(d, list) else []), None


async def ler_harmonit() -> dict:
    locais, _ = _lista(await harmonit_get("/EstoqueLocal/ObterEstoqueLocais",
                                          {"somenteAtivos": "false", "skip": 0, "take": 100}))
    produtos, skip = [], 0
    while True:
        pagina, total = _lista(await harmonit_get("/Produto/ObterProdutos", {"skip": skip, "take": TAKE}))
        produtos += pagina
        skip += TAKE
        if not pagina or len(pagina) < TAKE or (total is not None and skip >= total) or skip >= 5000:
            break
    rastreadores, _ = _lista(await harmonit_post("/Rastreador/ObterRastreadores", {}))
    chips, _ = _lista(await harmonit_post("/SIMCard/ObterSIMCards", {}))
    return {"locais": locais, "produtos": produtos, "rastreadores": rastreadores, "chips": chips}


def gravar_espelho(conn, d: dict) -> dict:
    t = agora()
    for tabela in ("estoque_local", "estoque_produto", "estoque_rastreador", "estoque_chip"):
        conn.execute(f"DELETE FROM {tabela}")
    conn.executemany(
        "INSERT INTO estoque_local VALUES (?,?,?,?,?,?)",
        [(x.get("id"), x.get("descricao") or "", x.get("tipo"), 1 if x.get("principal") else 0,
          1 if x.get("inativo") else 0, t) for x in d["locais"] if x.get("id") is not None])
    conn.executemany(
        "INSERT INTO estoque_produto VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(x.get("id"), x.get("codigo"), x.get("descricao") or "", x.get("descricaoResumida"),
          x.get("tipoStr"), x.get("situacaoStr"), x.get("grupo"), x.get("grupoN1Id") or 0,
          x.get("grupoN2Id") or 0, x.get("grupoN3Id") or 0, x.get("unidadeMedida"),
          x.get("centro"), t) for x in d["produtos"] if x.get("id") is not None])
    conn.executemany(
        "INSERT INTO estoque_rastreador VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [(x.get("id"), x.get("equipamento"), x.get("modeloEquipamento"), x.get("modeloEquipamentoId"),
          1 if x.get("instalado") else 0, x.get("placa") or None, x.get("veiculoId") or None,
          x.get("simCardId") or None, x.get("numeroChip"), x.get("numeroLinha"), t)
         for x in d["rastreadores"] if x.get("id") is not None])
    conn.executemany(
        "INSERT INTO estoque_chip VALUES (?,?,?,?,?)",
        [(x.get("id"), x.get("numeroChip"), x.get("numeroLinha"), x.get("operadoraId"), t)
         for x in d["chips"] if x.get("id") is not None])
    r = {k: len(v) for k, v in d.items()}
    conn.execute("INSERT INTO estoque_config (chave, valor, atualizado_em, por) VALUES "
                 "('espelho_lido_em', ?, ?, 'espelho') ON CONFLICT(chave) DO UPDATE SET "
                 "valor=excluded.valor, atualizado_em=excluded.atualizado_em", (t, t))
    conn.execute("INSERT INTO estoque_config (chave, valor, atualizado_em, por) VALUES "
                 "('espelho_resultado', ?, ?, 'espelho') ON CONFLICT(chave) DO UPDATE SET "
                 "valor=excluded.valor, atualizado_em=excluded.atualizado_em",
                 (json.dumps(r), t))
    return r


async def rodar_espelho() -> dict:
    d = await ler_harmonit()
    return await exec_(gravar_espelho, d)


async def loop_espelho():
    """1×/dia. Relê o interruptor a cada volta; desligado, não chama o Harmonit."""
    from .. import rotinas
    while True:
        resultado = "desligada"
        try:
            if (await exec_(interruptores))["espelho_ativo"]:
                r = await rodar_espelho()
                resultado = (f"{r['produtos']} produtos, {r['rastreadores']} rastreadores, "
                             f"{r['chips']} chips, {r['locais']} locais")
        except Exception as exc:  # noqa: BLE001
            log.exception("estoque: falha no espelho")
            resultado = f"ERRO: {exc}"
        await rotinas.marcar("estoque_espelho", resultado)
        await asyncio.sleep(INTERVALO_ESPELHO)


# ─────────────────────────────────────────────────────────────────────────────
# Leituras
# ─────────────────────────────────────────────────────────────────────────────
def _um(conn, sql, *a):
    return conn.execute(sql, a).fetchone()[0]


def resumo(conn) -> dict:
    locais = [{"harmonit_id": r["harmonit_id"], "descricao": r["descricao"], "inativo": bool(r["inativo"]),
               "estado": LOCAL_ESTADO.get(r["harmonit_id"])}
              for r in conn.execute("SELECT * FROM estoque_local ORDER BY inativo, descricao")]
    total_r = _um(conn, "SELECT count(*) FROM estoque_rastreador")
    inst = _um(conn, "SELECT count(*) FROM estoque_rastreador WHERE instalado = 1")
    total_c = _um(conn, "SELECT count(*) FROM estoque_chip")
    em_r = _um(conn, "SELECT count(*) FROM estoque_chip c WHERE EXISTS (SELECT 1 FROM estoque_rastreador r "
                     "WHERE r.sim_card_id = c.harmonit_id)")
    return {
        "espelho": {"lido_em": _cfg(conn, "espelho_lido_em"),
                    "resultado": json.loads(_cfg(conn, "espelho_resultado") or "null")},
        "interruptores": interruptores(conn),
        "produtos": {"total": _um(conn, "SELECT count(*) FROM estoque_produto"),
                     "ativos": _um(conn, "SELECT count(*) FROM estoque_produto WHERE situacao = 'Ativo'"),
                     "sem_grupo": _um(conn, "SELECT count(*) FROM estoque_produto WHERE "
                                            "coalesce(grupo_n1_id, 0) = 0")},
        "rastreadores": {"total": total_r, "instalados": inst, "fora_de_veiculo": total_r - inst},
        "chips": {"total": total_c, "em_rastreador": em_r, "soltos": total_c - em_r},
        "locais": locais,
        "saldo_total": _um(conn, "SELECT coalesce(sum(quantidade), 0) FROM estoque_saldo"),
        "estados": [{"estado": e, "rotulo": ROTULO_ESTADO[e]} for e in ESTADOS],
    }


def arvore(conn) -> dict:
    nos: dict = {}
    sem = 0
    for r in conn.execute("SELECT grupo, grupo_n1_id, grupo_n2_id, grupo_n3_id FROM estoque_produto"):
        n1, n2, n3 = r["grupo_n1_id"] or 0, r["grupo_n2_id"] or 0, r["grupo_n3_id"] or 0
        if not n1:
            sem += 1
            continue
        a = nos.setdefault(n1, {"id": n1, "nome": None, "quantidade": 0, "filhos": {}})
        a["quantidade"] += 1
        alvo = a
        if n2:
            b = a["filhos"].setdefault(n2, {"id": n2, "nome": None, "quantidade": 0, "filhos": {}})
            b["quantidade"] += 1
            alvo = b
            if n3:
                c = b["filhos"].setdefault(n3, {"id": n3, "nome": None, "quantidade": 0, "filhos": {}})
                c["quantidade"] += 1
                alvo = c
        alvo["nome"] = alvo["nome"] or r["grupo"]

    def fechar(no):
        filhos = sorted((fechar(f) for f in no["filhos"].values()), key=lambda x: -x["quantidade"])
        return {"id": no["id"], "nome": no["nome"] or f"grupo {no['id']}", "quantidade": no["quantidade"],
                "filhos": filhos}
    return {"grupos": sorted((fechar(n) for n in nos.values()), key=lambda x: -x["quantidade"]),
            "sem_grupo": sem}


def base(conn, tipo: str = "rastreador", busca: str = "", situacao: str = "") -> dict:
    busca = (busca or "").strip()
    q = f"%{busca}%"
    if tipo == "chip":
        sql = ("SELECT c.*, (SELECT r.equipamento FROM estoque_rastreador r WHERE r.sim_card_id = c.harmonit_id "
               "LIMIT 1) AS rastreador FROM estoque_chip c WHERE 1=1")
        a = []
        if busca:
            sql += " AND (c.numero_chip LIKE ? OR c.numero_linha LIKE ?)"
            a += [q, q]
        itens = [dict(r) for r in conn.execute(sql + " ORDER BY c.harmonit_id", a)]
        if situacao == "solto":
            itens = [x for x in itens if not x["rastreador"]]
        elif situacao == "em_rastreador":
            itens = [x for x in itens if x["rastreador"]]
        return {"tipo": "chip", "itens": itens}
    if tipo != "rastreador":
        raise Recusa("tipo deve ser rastreador ou chip")
    sql = "SELECT * FROM estoque_rastreador WHERE 1=1"
    a = []
    if busca:
        sql += " AND (equipamento LIKE ? OR placa LIKE ? OR numero_chip LIKE ?)"
        a += [q, q, q]
    if situacao == "instalado":
        sql += " AND instalado = 1"
    elif situacao == "fora":
        sql += " AND instalado = 0"
    return {"tipo": "rastreador", "itens": [{**dict(r), "instalado": bool(r["instalado"])}
                                            for r in conn.execute(sql + " ORDER BY modelo, equipamento", a)]}


def opcoes(conn) -> dict:
    modelos = [{"item_tipo": "modelo", "item_ref": str(r["modelo_id"]), "descricao": r["modelo"]}
               for r in conn.execute("SELECT DISTINCT modelo_id, modelo FROM estoque_rastreador "
                                     "WHERE modelo_id IS NOT NULL ORDER BY modelo")]
    produtos = [{"item_tipo": "produto", "item_ref": str(r["harmonit_id"]), "descricao": r["descricao"]}
                for r in conn.execute("SELECT harmonit_id, descricao FROM estoque_produto "
                                      "WHERE situacao = 'Ativo' ORDER BY descricao")]
    return {"estados": [{"estado": e, "rotulo": ROTULO_ESTADO[e]} for e in ESTADOS],
            "locais": [dict(r) for r in conn.execute(
                "SELECT harmonit_id, descricao, inativo FROM estoque_local ORDER BY descricao")],
            "itens": modelos + produtos,
            "fornecedores": [r[0] for r in conn.execute(
                "SELECT DISTINCT fornecedor FROM estoque_compra ORDER BY 1")]}


def saldos(conn, estado: str | None = None, local_id: int | None = None) -> dict:
    sql, a = "SELECT * FROM estoque_saldo WHERE 1=1", []
    if estado:
        sql += " AND estado = ?"
        a.append(estado)
    if local_id is not None:
        sql += " AND local_id = ?"
        a.append(local_id)
    linhas = [dict(r) for r in conn.execute(sql + " ORDER BY estado, descricao", a)]
    return {"saldos": linhas, "total": sum(x["quantidade"] for x in linhas)}


def movimentos(conn, item_ref: str | None = None, limite: int = 500) -> dict:
    sql, a = "SELECT * FROM estoque_movimento WHERE 1=1", []
    if item_ref:
        sql += " AND item_ref = ?"
        a.append(item_ref)
    return {"movimentos": [dict(r) for r in conn.execute(sql + " ORDER BY id DESC LIMIT ?", a + [limite])]}


def relatorios(conn) -> dict:
    fora = [{"modelo": r[0] or "(sem modelo)", "quantidade": r[1]} for r in conn.execute(
        "SELECT modelo, count(*) FROM estoque_rastreador WHERE instalado = 0 GROUP BY modelo "
        "ORDER BY 2 DESC, 1")]
    instalados = [{"modelo": r[0] or "(sem modelo)", "quantidade": r[1]} for r in conn.execute(
        "SELECT modelo, count(*) FROM estoque_rastreador WHERE instalado = 1 GROUP BY modelo "
        "ORDER BY 2 DESC, 1")]
    total_c = _um(conn, "SELECT count(*) FROM estoque_chip")
    em_r = _um(conn, "SELECT count(*) FROM estoque_chip c WHERE EXISTS (SELECT 1 FROM estoque_rastreador r "
                     "WHERE r.sim_card_id = c.harmonit_id)")
    por_estado = [{"estado": e, "rotulo": ROTULO_ESTADO[e],
                   "quantidade": _um(conn, "SELECT coalesce(sum(quantidade),0) FROM estoque_saldo "
                                           "WHERE estado = ?", e)} for e in ESTADOS]
    danificados = [dict(r) for r in conn.execute(
        "SELECT item_tipo, item_ref, descricao, quantidade FROM estoque_saldo WHERE estado = 'danificado' "
        "AND quantidade <> 0 ORDER BY quantidade DESC")]
    return {"fora_de_veiculo_por_modelo": fora, "instalados_por_modelo": instalados,
            "chips_soltos": total_c - em_r, "chips_em_rastreador": em_r,
            "saldo_por_estado": por_estado, "danificados": danificados}


# ─────────────────────────────────────────────────────────────────────────────
# Saldo: só muda com movimento
# ─────────────────────────────────────────────────────────────────────────────
def _mover(conn, item_tipo, item_ref, descricao, local_id, estado, delta=None, para=None,
           origem="", ref_id=None, motivo=None, por=None) -> dict:
    local_id = int(local_id or 0)
    atual = conn.execute("SELECT quantidade FROM estoque_saldo WHERE item_tipo=? AND item_ref=? "
                         "AND local_id=? AND estado=?", (item_tipo, item_ref, local_id, estado)).fetchone()
    antes = atual[0] if atual else 0
    depois = para if para is not None else antes + delta
    delta = depois - antes
    t = agora()
    conn.execute(
        "INSERT INTO estoque_saldo (item_tipo, item_ref, descricao, local_id, estado, quantidade, "
        "atualizado_em, por) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(item_tipo, item_ref, local_id, estado) "
        "DO UPDATE SET quantidade=excluded.quantidade, atualizado_em=excluded.atualizado_em, "
        "por=excluded.por, descricao=coalesce(excluded.descricao, estoque_saldo.descricao)",
        (item_tipo, item_ref, descricao, local_id, estado, depois, t, por))
    conn.execute("INSERT INTO estoque_movimento (item_tipo, item_ref, local_id, estado, delta, saldo_depois, "
                 "origem, ref_id, motivo, por, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (item_tipo, item_ref, local_id, estado, delta, depois, origem, ref_id, motivo, por, t))
    return {"antes": antes, "depois": depois, "delta": delta}


def _validar_item(item_tipo, item_ref, estado):
    if item_tipo not in ITEM_TIPOS:
        raise Recusa("item_tipo deve ser produto ou modelo")
    if not str(item_ref or "").strip():
        raise Recusa("informe o item")
    if estado not in ESTADOS:
        raise Recusa(f"estado inválido; use um destes: {', '.join(ESTADOS)}")


# ─────────────────────────────────────────────────────────────────────────────
# Compras
# ─────────────────────────────────────────────────────────────────────────────
def _compra(r) -> dict:
    d = dict(r)
    d["series"] = json.loads(d["series"]) if d.get("series") else []
    d["harmonit_resultado"] = json.loads(d["harmonit_resultado"]) if d.get("harmonit_resultado") else None
    return d


def uma_compra(conn, compra_id: int) -> dict:
    r = conn.execute("SELECT * FROM estoque_compra WHERE id = ?", (compra_id,)).fetchone()
    if not r:
        raise NaoAchado(f"compra {compra_id} não existe")
    return _compra(r)


def listar_compras(conn, incluir_anulados: bool = False) -> dict:
    sql = "SELECT * FROM estoque_compra" + ("" if incluir_anulados else " WHERE anulado_em IS NULL")
    compras = [_compra(r) for r in conn.execute(sql + " ORDER BY data DESC, id DESC")]
    return {"compras": compras,
            "total_centavos": sum(c["valor_total_centavos"] for c in compras if not c["anulado_em"])}


def criar_compra(conn, campos: dict, por: str) -> dict:
    _validar_item(campos.get("item_tipo"), campos.get("item_ref"), campos.get("estado"))
    try:
        qtd = int(campos.get("quantidade") or 0)
    except (TypeError, ValueError):
        raise Recusa("quantidade inválida") from None
    if qtd <= 0:
        raise Recusa("a quantidade precisa ser maior que zero")
    unit = centavos_de(campos.get("valor_unitario"))
    try:
        data = date.fromisoformat(str(campos.get("data") or ""))
    except ValueError:
        raise Recusa("data inválida (AAAA-MM-DD)") from None
    if not (campos.get("fornecedor") or "").strip():
        raise Recusa("informe o fornecedor")
    if not (campos.get("descricao") or "").strip():
        raise Recusa("informe a descrição do item")
    cur = conn.execute(
        "INSERT INTO estoque_compra (data, fornecedor, item_tipo, item_ref, descricao, quantidade, "
        "valor_unitario_centavos, valor_total_centavos, local_id, estado, nota, observacao, por, criado_em) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (data.isoformat(), campos["fornecedor"].strip(), campos["item_tipo"], str(campos["item_ref"]).strip(),
         campos["descricao"].strip(), qtd, unit, unit * qtd, int(campos.get("local_id") or 0),
         campos["estado"], campos.get("nota"), campos.get("observacao"), por, agora()))
    return uma_compra(conn, cur.lastrowid)


def anular_compra(conn, compra_id: int, motivo: str, por: str) -> dict:
    c = uma_compra(conn, compra_id)
    if not (motivo or "").strip():
        raise Recusa("informe o motivo da anulação")
    if c["anulado_em"]:
        raise Conflito("esta compra já foi anulada")
    if c["recebida_em"]:
        raise Conflito("compra recebida não se anula: o saldo já entrou -- ajuste pelo Inventário")
    conn.execute("UPDATE estoque_compra SET anulado_em=?, anulado_por=?, motivo_anulacao=? WHERE id=?",
                 (agora(), por, motivo.strip(), compra_id))
    return uma_compra(conn, compra_id)


def marcar_recebida(conn, compra_id: int, series: list, por: str) -> dict:
    c = uma_compra(conn, compra_id)
    if c["anulado_em"]:
        raise Conflito("compra anulada não se recebe")
    if c["recebida_em"]:
        raise Conflito("esta compra já foi recebida")
    conn.execute("UPDATE estoque_compra SET recebida_em=?, recebida_por=?, series=? WHERE id=?",
                 (agora(), por, json.dumps(series or [], ensure_ascii=False), compra_id))
    _mover(conn, c["item_tipo"], c["item_ref"], c["descricao"], c["local_id"], c["estado"],
           delta=c["quantidade"], origem="compra", ref_id=compra_id,
           motivo=f"compra {compra_id} de {c['fornecedor']}", por=por)
    return uma_compra(conn, compra_id)


async def enviar_ao_harmonit(series: list) -> dict:
    """🚨 PRONTA E DESLIGADA (decisão dele). Só é chamada com o interruptor
    `harmonit_compras_ativo` ligado. Rastreador -> `/Rastreador/Incluir`;
    chip -> `/SIMCard/CadastrarOuAtualizar`. Uma falha não derruba as outras."""
    feitos, falhas = [], []
    for s in series or []:
        try:
            if s.get("equipamento"):
                r = await harmonit_post("/Rastreador/Incluir", {
                    "id": 0, "modeloEquipamentoId": s.get("modelo_id"), "equipamento": s["equipamento"],
                    "simCardId": s.get("sim_card_id") or 0, "numeroChip": s.get("numero_chip") or "",
                    "numeroLinha": s.get("numero_linha") or ""})
            elif s.get("numero_chip"):
                r = await harmonit_post("/SIMCard/CadastrarOuAtualizar", {
                    "id": 0, "numeroChip": s["numero_chip"], "numeroLinha": s.get("numero_linha") or "",
                    "operadoraId": s.get("operadora_id") or 0})
            else:
                falhas.append({"serie": s, "erro": "sem equipamento nem chip"})
                continue
            feitos.append({"serie": s, "resposta": r})
        except Exception as exc:  # noqa: BLE001
            falhas.append({"serie": s, "erro": str(exc)[:300]})
    return {"enviado": True, "feitos": len(feitos), "falhas": falhas}


async def receber_compra(compra_id: int, series: list, por: str) -> dict:
    compra = await exec_(marcar_recebida, compra_id, series, por)
    ligado = (await exec_(interruptores))["harmonit_compras_ativo"]
    if not ligado or not series:
        resultado = {"enviado": False,
                     "motivo": "envio ao Harmonit desligado" if not ligado else "sem séries"}
    else:
        resultado = await enviar_ao_harmonit(series)

    def _grava(conn):
        conn.execute("UPDATE estoque_compra SET harmonit_enviado_em=?, harmonit_resultado=? WHERE id=?",
                     (agora() if resultado.get("enviado") else None,
                      json.dumps(resultado, ensure_ascii=False, default=str), compra_id))
        return uma_compra(conn, compra_id)
    compra = await exec_(_grava)
    return {**compra, "harmonit": resultado}


# ─────────────────────────────────────────────────────────────────────────────
# Inventário: a contagem física grava o saldo
# ─────────────────────────────────────────────────────────────────────────────
def lancar_inventario(conn, campos: dict, por: str) -> dict:
    estado = campos.get("estado")
    if estado not in ESTADOS:
        raise Recusa(f"estado inválido; use um destes: {', '.join(ESTADOS)}")
    motivo = (campos.get("motivo") or "").strip()
    if not motivo:
        raise Recusa("informe o motivo da contagem")
    itens = campos.get("itens") or []
    if not itens:
        raise Recusa("a contagem não tem itens")
    local_id = int(campos.get("local_id") or 0)
    for it in itens:
        _validar_item(it.get("item_tipo"), it.get("item_ref"), estado)
        if not isinstance(it.get("contado"), int) or it["contado"] < 0:
            raise Recusa("a quantidade contada precisa ser um inteiro >= 0")
    cur = conn.execute("INSERT INTO estoque_inventario (local_id, estado, motivo, itens, por, criado_em) "
                       "VALUES (?,?,?,?,?,?)", (local_id, estado, motivo, len(itens), por, agora()))
    inv_id = cur.lastrowid
    feitos = [_mover(conn, it["item_tipo"], str(it["item_ref"]), it.get("descricao"), local_id, estado,
                     para=it["contado"], origem="inventario", ref_id=inv_id, motivo=motivo, por=por)
              for it in itens]
    return {"id": inv_id, "itens": len(itens), "ajustes": feitos}


def listar_inventarios(conn) -> dict:
    return {"inventarios": [dict(r) for r in conn.execute(
        "SELECT * FROM estoque_inventario ORDER BY id DESC LIMIT 200")]}
