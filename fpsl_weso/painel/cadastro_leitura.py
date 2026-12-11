"""Leitura do modulo CADASTROS. 2026-12-03.

🚨 NENHUMA FUNCAO AQUI ESCREVE, e nenhuma fala com o Harmonit. A carga do
espelho e a escrita de volta moram no router; aqui so se le o que ja esta no
banco. Separado porque e o que deixa o teste exercitar a regra sem rede.

🚨 TODA LISTA CARREGA A ORIGEM (regra dele). Cada empresa diz de qual fonte
veio o registro -- `harmonit`, `contrato` ou `manual` --, e o Resumo conta por
fonte. Sem isso a tela afirmaria 913 cadastros como se os 913 tivessem sido
conferidos por alguem.

🚨 OMISSAO TAMBEM E TELA QUE MENTE. O Resumo mostra os clientes que o contrato
conhece e a ficha ainda nao: esconder esse numero faria "cadastro completo"
parecer verdade enquanto a base de contratos tem gente que a de cadastros nao
tem.
"""

from datetime import date as _date

from .cadastro_tabelas import documento_serve, so_digitos

# 🆕 10/12: a carga em massa das fichas (Harmonit e contratos) terminou em
# 09/12; o que tem `criado_em` a partir daqui ENTROU depois, e conta como novo.
NOVOS_DESDE = "2026-12-10"

# Quantas linhas uma lista devolve sem pedir pagina. 🚨 TETO, NAO FILTRO: a
# tela diz quantas ficaram de fora. Mudar e decisao dele.
TETO = 300


def _tem(conn, tabela: str) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabela,)
    ).fetchone())


def _conta(conn, sql: str, p=()) -> int:
    try:
        r = conn.execute(sql, p).fetchone()
    except Exception:
        return 0
    return int(r[0] or 0) if r else 0


# ─────────────────────────────── Resumo ───────────────────────────────
def resumo(conn) -> dict:
    """Os cartoes da tela `CAD_2.1`.

    ⚠️ `espelho_em` pode vir `None`, e a tela DIZ isso em vez de mostrar uma
    data em branco: espelho que nunca foi carregado e estado real, e o mesmo
    desenho do `espelho.lido` da REC_1.1.
    """
    tem_espelho = _tem(conn, "harmonit_clientes")
    espelho_em = None
    sem_doc = 0
    if tem_espelho:
        r = conn.execute("SELECT MAX(importado_em) FROM harmonit_clientes").fetchone()
        espelho_em = r[0] if r else None
        # 🚨 QUANTOS DO ERP NAO VIRAM FICHA, E POR QUE. Documento e a chave do
        # cadastro; cliente sem documento usavel nao entra, e o numero tem de
        # aparecer. 📏 Em 03/12: 40 dos 960 -- 32 com o campo vazio e 8 com
        # `00000000000000`, que e o campo vazio com outra cara. Ver
        # `cadastro_tabelas.documento_serve`.
        for (doc,) in conn.execute("SELECT cnpj_cpf FROM harmonit_clientes"):
            if not documento_serve(doc):
                sem_doc += 1

    por_fonte = {}
    for fonte, qtd in conn.execute(
            "SELECT fonte, COUNT(*) FROM cadastro_empresa GROUP BY fonte"):
        por_fonte[fonte] = qtd

    # Clientes que o contrato conhece e a ficha ainda nao tem.
    sem_ficha = 0
    if _tem(conn, "contrato_cliente"):
        sem_ficha = _conta(conn, """
            SELECT COUNT(*) FROM contrato_cliente cc
            WHERE NOT EXISTS (SELECT 1 FROM cadastro_empresa e WHERE e.cnpj = cc.cnpj)
        """)

    # 🆕 10/12, dele: *"Cadastro deve medir novos cadastros inseridos"*. 🚨 O
    # `criado_em` da ficha é a data da CARGA para tudo o que veio do Harmonit e
    # dos contratos até 09/12 (963 fichas com 12/2026) -- contar por ele diria
    # que tudo é novo. Só se conta o que entrou DEPOIS da carga (pessoa ou a
    # rotina diária), a partir de `NOVOS_DESDE`; antes disso não há como medir
    # (`None`, e a tela mostra "—").
    hoje = _date.today()
    mes = f"{hoje.year:04d}-{hoje.month:02d}"
    desde = max(NOVOS_DESDE, mes + "-01")
    novos = {"competencia": mes, "desde": desde,
             "quantos": _conta(conn, "SELECT COUNT(*) FROM cadastro_empresa "
                                     "WHERE substr(criado_em, 1, 10) >= ?", (desde,))}

    return {
        "novos": novos,
        "empresas": {
            "total": _conta(conn, "SELECT COUNT(*) FROM cadastro_empresa"),
            "ativas": _conta(conn, "SELECT COUNT(*) FROM cadastro_empresa WHERE ativo = 1"),
            "com_harmonit": _conta(
                conn, "SELECT COUNT(*) FROM cadastro_empresa WHERE harmonit_id IS NOT NULL"),
            "por_fonte": por_fonte,
            "sem_ficha": sem_ficha,
        },
        "parceiros": {
            "total": _conta(conn, "SELECT COUNT(*) FROM cadastro_parceiro"),
            "ativos": _conta(conn, "SELECT COUNT(*) FROM cadastro_parceiro WHERE ativo = 1"),
        },
        "interno": {
            "total": _conta(conn, "SELECT COUNT(*) FROM painel_usuarios"),
            "ativos": _conta(conn, "SELECT COUNT(*) FROM painel_usuarios WHERE ativo = 1"),
        },
        "espelho": {
            # 🚨 `existe=False` e `em=None` sao CAMPOS, nao texto: quem desenha
            # a tela decide o que dizer. Devolver "nunca importado" daqui seria
            # prosa na camada errada.
            "existe": tem_espelho,
            "em": espelho_em,
            "linhas": _conta(conn, "SELECT COUNT(*) FROM harmonit_clientes") if tem_espelho else 0,
            "sem_documento": sem_doc,
        },
    }


# ─────────────────────── Empresas e Pessoas ───────────────────────
def empresas(conn, busca: str | None = None, fonte: str | None = None,
             todos: bool = False) -> dict:
    """O grid da `CAD_2.2`, com teto e com a conta do que ficou fora.

    🔵 08/12: `todos=True` devolve a base inteira, sem teto -- o grid novo
    pagina, busca, filtra e ordena NO NAVEGADOR, e oferece *"10, 25, 50, 100,
    todos"* (palavras dele). Sem o parametro, o teto continua valendo para quem
    ja usa a rota. Cada linha passa a trazer `tem_contrato` e `criado_em`, que
    alimentam os filtros "Contrato" e "Cadastrado de/ate".
    """
    onde, p = ["1=1"], []
    if busca:
        alvo = f"%{busca.strip().lower()}%"
        digitos = so_digitos(busca)
        onde.append("(LOWER(razao) LIKE ? OR LOWER(COALESCE(fantasia,'')) LIKE ?"
                    + (" OR cnpj LIKE ?" if digitos else "") + ")")
        p += [alvo, alvo] + ([f"%{digitos}%"] if digitos else [])
    if fonte:
        onde.append("fonte = ?")
        p.append(fonte)
    sql_onde = " AND ".join(onde)

    total = _conta(conn, f"SELECT COUNT(*) FROM cadastro_empresa WHERE {sql_onde}", tuple(p))
    tem_contrato = ("EXISTS (SELECT 1 FROM contrato_cliente cc WHERE cc.cnpj = cadastro_empresa.cnpj)"
                    if _tem(conn, "contrato_cliente") else "0")
    linhas = conn.execute(f"""
        SELECT cnpj, tipo_pessoa, razao, fantasia, cidade, uf, email, telefone,
               fonte, harmonit_id, situacao, ativo, atualizado_em,
               criado_em, {tem_contrato}
        FROM cadastro_empresa WHERE {sql_onde}
        ORDER BY razao {"" if todos else f"LIMIT {TETO}"}
    """, tuple(p)).fetchall()

    return {
        "total": total,
        "mostrando": len(linhas),
        # 🚨 O QUE FICOU FORA SE DIZ. Lista cortada em silencio e lista que
        # mente sobre o tamanho da base.
        "fora_do_teto": max(0, total - len(linhas)),
        "teto": TETO,
        "linhas": [{
            "cnpj": r[0], "tipo_pessoa": r[1], "razao": r[2], "fantasia": r[3],
            "cidade": r[4], "uf": r[5], "email": r[6], "telefone": r[7],
            "fonte": r[8], "harmonit_id": r[9], "situacao": r[10],
            "ativo": bool(r[11]), "atualizado_em": r[12],
            "criado_em": r[13], "tem_contrato": bool(r[14]),
        } for r in linhas],
    }


def ficha_empresa(conn, cnpj: str) -> dict | None:
    """A gaveta de uma empresa: o registro do FPSL e o que as outras duas
    fontes dizem do MESMO documento.

    🚨 AS TRES FONTES APARECEM LADO A LADO, nao fundidas. Fundir escolheria
    por conta propria qual delas ganha, e essa escolha e a decisao que a
    escrita bicondicional (E1) ainda espera dele.
    """
    chave = so_digitos(cnpj)
    r = conn.execute("""
        SELECT cnpj, tipo_pessoa, razao, fantasia, cep, endereco, numero, bairro,
               cidade, uf, email, telefone, fonte, harmonit_id, harmonit_sync_em,
               situacao, ativo, criado_em, atualizado_em, atualizado_por
        FROM cadastro_empresa WHERE cnpj = ?
    """, (chave,)).fetchone()
    if not r:
        return None
    campos = ("cnpj tipo_pessoa razao fantasia cep endereco numero bairro cidade uf "
              "email telefone fonte harmonit_id harmonit_sync_em situacao ativo "
              "criado_em atualizado_em atualizado_por").split()
    ficha = dict(zip(campos, r))
    ficha["ativo"] = bool(ficha["ativo"])

    ficha["no_contrato"] = None
    if _tem(conn, "contrato_cliente"):
        c = conn.execute(
            "SELECT nome, nome_fonte, atualizado_em FROM contrato_cliente WHERE cnpj = ?",
            (chave,)).fetchone()
        if c:
            ficha["no_contrato"] = {"nome": c[0], "nome_fonte": c[1], "em": c[2]}

    ficha["no_harmonit"] = None
    if _tem(conn, "harmonit_clientes"):
        h = conn.execute("""
            SELECT id, nome, nome_fantasia, situacao_desc, cidade, uf, email, importado_em
            FROM harmonit_clientes
            WHERE REPLACE(REPLACE(REPLACE(REPLACE(cnpj_cpf,'.',''),'/',''),'-',''),' ','') = ?
        """, (chave,)).fetchone()
        if h:
            ficha["no_harmonit"] = {
                "id": h[0], "nome": h[1], "fantasia": h[2], "situacao": h[3],
                "cidade": h[4], "uf": h[5], "email": h[6], "em": h[7]}
    return ficha


# ───────────────────────────── Parceiros ─────────────────────────────
def parceiros(conn, busca: str | None = None) -> dict:
    """O grid da `CAD_2.3`. O FPSL e dono: nao ha espelho com que comparar."""
    onde, p = ["1=1"], []
    if busca:
        alvo = f"%{busca.strip().lower()}%"
        onde.append("(LOWER(razao) LIKE ? OR LOWER(COALESCE(fantasia,'')) LIKE ? "
                    "OR LOWER(COALESCE(contato,'')) LIKE ?)")
        p += [alvo, alvo, alvo]
    sql_onde = " AND ".join(onde)
    total = _conta(conn, f"SELECT COUNT(*) FROM cadastro_parceiro WHERE {sql_onde}", tuple(p))
    linhas = conn.execute(f"""
        SELECT id, cnpj, razao, fantasia, tipo, contato, email, telefone,
               cidade, uf, observacao, ativo, atualizado_em
        FROM cadastro_parceiro WHERE {sql_onde} ORDER BY razao LIMIT {TETO}
    """, tuple(p)).fetchall()
    return {
        "total": total, "mostrando": len(linhas),
        "fora_do_teto": max(0, total - len(linhas)), "teto": TETO,
        "linhas": [{
            "id": r[0], "cnpj": r[1], "razao": r[2], "fantasia": r[3], "tipo": r[4],
            "contato": r[5], "email": r[6], "telefone": r[7], "cidade": r[8],
            "uf": r[9], "observacao": r[10], "ativo": bool(r[11]),
            "atualizado_em": r[12],
        } for r in linhas],
    }


# ────────────────────────────── Interno ──────────────────────────────
def interno(conn, catalogo: list[dict]) -> dict:
    """Quem trabalha aqui e o que cada um alcanca no FPSL (`CAD_2.4`).

    🚨 SO LEITURA, E A ESCRITA CONTINUA NA `CFG_2.1`. Criar conta e conceder
    permissao sao guardados por `get_owner_painel`, e trazer esses botoes para
    ca daria a quem tem `cadastros` o poder de conceder permissao a si mesmo.
    Esta tela MOSTRA; a outra MEXE.

    🆕 03/12: CRUZA COM O MOVIZAP. A ponte de leitura (E2) existe, e e por ela
    que vem time, jornada, estado e ramal. Pelo E-MAIL -- 📏 casa 9 de 9,
    enquanto login casa 7 de 9.

    ⚠️ Ate 03/12 esta funcao devolvia `jornada: None, chat: None` com o motivo
    *"ponte nao implantada"*. Era honesto enquanto nada existia; manter o campo
    vazio depois da ponte subir seria a tela mentindo sobre o que o sistema
    sabe.
    """
    import json
    nomes = {c["id"]: c.get("nome", c["id"]) for c in catalogo}
    pessoas = []
    for r in conn.execute("""
            SELECT id, login, email, ativo, owner, abas, criado_em
            FROM painel_usuarios ORDER BY owner DESC, login
    """):
        try:
            tem = json.loads(r[5] or "[]")
        except (TypeError, ValueError):
            tem = []
        if not isinstance(tem, list):
            tem = []
        pessoas.append({
            "id": r[0], "login": r[1], "email": r[2],
            "ativo": bool(r[3]), "owner": bool(r[4]),
            "permissoes": [{"id": p, "nome": nomes.get(p, p),
                            # 🚨 id gravado que nao existe mais no registro: a
                            # tela ACUSA em vez de descartar calada, que e o
                            # que `normalizar` faz por bom motivo noutro lugar.
                            "conhecida": p in nomes} for p in tem],
            "criado_em": r[6],
        })
    # 🆕 03/12, dele: *"a tela de interno deve ser baseada no Movizap --
    # ajuste e cruze os dados"*. O MoviZap e a fonte de quem trabalha aqui; o
    # FPSL tem a conta de PAINEL. A tela mostra os dois lados da mesma pessoa.
    #
    # 🚨 A CHAVE E O E-MAIL, e foi MEDIDO: 📏 nas 9 contas do painel contra os
    # 11 atendentes, e-mail casa **9 de 9** e login casa **7 de 9** (`admin` e
    # `owner` la, `Karla` e `financeiro`).
    #
    # ⚠️ Ponte caida nao estoura e nao mente: `ligada: False` com motivo, e a
    # tela mostra a lista do FPSL dizendo que o cruzamento nao foi feito.
    from . import movizap_ponte
    mz = movizap_ponte.atendentes()
    cruz = movizap_ponte.cruzar(pessoas, mz)
    return {
        "pessoas": cruz["pessoas"],
        "total": len(pessoas),
        "ativos": sum(1 for p in pessoas if p["ativo"]),
        "movizap": {
            "ligada": mz["ligada"],
            "motivo": mz.get("motivo"),
            "total": mz["total"],
            "ativos": mz["ativos"],
            "cruzar_por": "email",
        },
        "so_no_movizap": cruz["so_no_movizap"],
        # 🚨 Os desencontros sao o VALOR da tela, nao o defeito dela: conta sem
        # atendente, atendente sem conta, e-mail repetido em duas contas, e
        # ativo de um lado e inativo do outro. Os quatro passavam calados
        # enquanto as duas listas viviam em telas separadas.
        "achados": cruz["achados"],
        # 🆕 08/12: o setor de cada ficha interna (`cadastro_interno`), por
        # e-mail em minúscula -- a coluna e o filtro "Setor" do grid.
        "setores": {r[0]: r[1] for r in conn.execute(
            "SELECT email, setor FROM cadastro_interno WHERE setor IS NOT NULL")},
    }
