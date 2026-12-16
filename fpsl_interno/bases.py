"""As bases de apoio da OS, CLONADAS para dentro do FPSL interno. 14/12/2026.

🔵 Dele, 14/12: o cliente "consultará internamente mesmo"; os itens vêm "da base que
montamos dos itens, com o código, igual usamos do harmonit, por isso cloná-las foi o caminho".

De onde cada uma vem (cópia por `deploy/clonar_bases.py`, só leitura na origem):
  · cliente_cadastro  ← FPSL atual `harmonit_clientes` (código, nome, documento, endereço, telefone, e-mail)
  · tecnico           ← FPSL atual `tecnicos`
  · produto           ← MoviZap `catalogo_item` (o catálogo de 10/12, com o código P-/S-/A-)
  · vinculo_item      ← FPSL atual `painel_vinculos_itens` (item do termo → produto)
  · modelo_produto    ← FPSL atual `painel_modelos_produto` (modelo do rastreador → produto)
Recarga é idempotente (substitui a cópia). Nenhuma delas é escrita pela tela da OS.
"""
ESQUEMA = """
CREATE TABLE IF NOT EXISTS cliente_cadastro (
  codigo TEXT PRIMARY KEY, harmonit_id INTEGER, nome TEXT NOT NULL, fantasia TEXT, doc TEXT, situacao TEXT, ativo INTEGER NOT NULL DEFAULT 1,
  cep TEXT, endereco TEXT, numero TEXT, bairro TEXT, cidade TEXT, uf TEXT, email TEXT, telefone TEXT, clonado_em TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS cliente_cadastro_doc ON cliente_cadastro(doc);
CREATE TABLE IF NOT EXISTS tecnico (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, email TEXT, ativo INTEGER NOT NULL DEFAULT 1, clonado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS produto (
  codigo TEXT PRIMARY KEY, nome TEXT NOT NULL, tipo TEXT NOT NULL, cobranca TEXT, unidade TEXT NOT NULL DEFAULT 'un', preco_cent INTEGER,
  patrimonial_cent INTEGER, harmonit_id INTEGER, harmonit_tipo TEXT, ativo INTEGER NOT NULL DEFAULT 1, clonado_em TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS produto_harmonit ON produto(harmonit_tipo, harmonit_id);
CREATE TABLE IF NOT EXISTS vinculo_item (
  id INTEGER PRIMARY KEY, nome_contrato TEXT NOT NULL, harmonit_id INTEGER, harmonit_tipo TEXT, harmonit_descricao TEXT, oculto INTEGER NOT NULL DEFAULT 0,
  nas_duas INTEGER NOT NULL DEFAULT 0, clonado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS modelo_produto (
  id INTEGER PRIMARY KEY, modelo_weso TEXT NOT NULL, harmonit_produto_id INTEGER, harmonit_descricao TEXT, valor_patrimonial REAL, clonado_em TEXT NOT NULL);
"""


def preparar(con) -> None:
    con.executescript(ESQUEMA)
    # 🔵 Dele, 14/12: "a nova relação de vínculo será por código, independente do nome, a partir do catálogo".
    # Cada vínculo (item do termo) e cada modelo de rastreador guarda o CÓDIGO do catálogo; o id de origem fica só como histórico.
    for tabela in ("vinculo_item", "modelo_produto"):
        if "codigo" not in [r[1] for r in con.execute(f"PRAGMA table_info({tabela})")]: con.execute(f"ALTER TABLE {tabela} ADD COLUMN codigo TEXT")
    con.commit()
    from . import amarracao
    amarracao.preparar(con)     # 15/12: o produto ganha a classificação do estoque; equipamento e contrato, o código


def _linhas(cur) -> list:
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _digitos(s) -> str:
    return "".join(c for c in str(s or "") if c.isdigit())


def clientes(con, q: str, limite: int = 20) -> list:
    q = (q or "").strip()
    if len(q) < 2: return []
    t = "%" + q.upper() + "%"; d = _digitos(q)
    return _linhas(con.execute("""SELECT codigo, harmonit_id, nome, fantasia, doc, situacao, ativo, cep, endereco, numero, bairro, cidade, uf, email, telefone FROM cliente_cadastro
        WHERE upper(nome) LIKE ? OR upper(coalesce(fantasia,'')) LIKE ? OR codigo = ? OR (? <> '' AND doc LIKE ?) ORDER BY ativo DESC, nome LIMIT ?""", (t, t, q, d, "%" + d + "%", limite)))


def cliente_por_doc(con, doc: str):
    d = _digitos(doc)
    if not d: return None
    r = _linhas(con.execute("SELECT * FROM cliente_cadastro WHERE doc=? ORDER BY ativo DESC LIMIT 1", (d,)))
    return r[0] if r else None


def veiculos_do_cliente(con, doc: str, q: str = "", limite: int = 50) -> list:
    d = _digitos(doc)
    if not d: return []
    k = "%" + "".join(c for c in (q or "").upper() if c.isalnum()) + "%"
    return _linhas(con.execute("""SELECT v.id, v.ident, v.ident_tipo, v.descricao, e.rastreador_serie, e.rastreador_modelo FROM cliente_veiculo v
        LEFT JOIN equipamento_instalado e ON e.veiculo_id=v.id WHERE v.cliente_chave=? AND v.situacao='ATIVO' AND v.ident LIKE ? ORDER BY v.ident LIMIT ?""", (d, k, limite)))


def tecnicos(con) -> list:
    return _linhas(con.execute("SELECT id, nome, email FROM tecnico WHERE ativo=1 ORDER BY nome"))


def produtos(con, q: str = "", tipo: str = "", limite: int = 30) -> list:
    t = "%" + (q or "").strip().upper() + "%"
    return _linhas(con.execute("""SELECT codigo, nome, tipo, cobranca, unidade, preco_cent, patrimonial_cent, harmonit_id FROM produto
        WHERE ativo=1 AND (upper(nome) LIKE ? OR upper(codigo) LIKE ?) AND (?='' OR tipo=?) ORDER BY nome LIMIT ?""", (t, t, tipo, tipo, limite)))


def produto_do_harmonit(con, harmonit_id, harmonit_tipo: str | None = None):
    """O produto do catálogo que corresponde a um id do Harmonit (é como as regras da Operações falam de item)."""
    if harmonit_id is None: return None
    r = _linhas(con.execute("SELECT * FROM produto WHERE harmonit_id=? AND (? IS NULL OR harmonit_tipo=?) ORDER BY ativo DESC LIMIT 1", (harmonit_id, harmonit_tipo, harmonit_tipo)))
    return r[0] if r else None


def equipamentos(con) -> list:
    """16/12: rastreador e chip de cada veiculo ATIVO, com a placa e o codigo do inventario.
    So leitura; quem le e o Estoque do MoviZap (Resumo, Base tecnologica, Relatorios)."""
    return _linhas(con.execute("""SELECT v.id AS veiculo_id, v.ident AS placa, v.cliente_chave,
        e.rastreador_serie, e.rastreador_modelo, e.rastreador_codigo,
        e.chip_iccid, e.chip_numero, e.chip_operadora, e.chip_codigo, e.lido_em
        FROM equipamento_instalado e JOIN cliente_veiculo v ON v.id = e.veiculo_id
        WHERE v.situacao='ATIVO' ORDER BY v.ident"""))
