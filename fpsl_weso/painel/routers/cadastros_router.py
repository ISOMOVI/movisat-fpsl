"""Router do modulo CADASTROS (`CAD_2.1` a `CAD_2.4`). 2026-12-03.

Prefixo: /painel/api/cadastros
Plano: `Desktop\\FinCont_Estrutura_0312.md`, FASE 5.

🚨 PERMISSAO `cadastros`, E ELA NASCE AQUI. As listas de permissao do
`telas.py` sao DERIVADAS: `cadastros` so passa a existir porque as 4 telas a
pedem. Concediveis: 7 -> 8.

🚨 A ESCRITA NO HARMONIT EXISTE E NASCE DESLIGADA. 🔵 Decisao dele, 03/12:
*"a escrita de volta ja sobe, mas nasce desligada"*. E a PRIMEIRA escrita do
FPSL naquele ERP. A regra mora em `cadastro_harmonit.py` -- pura o bastante
para ser exercitada sem rede --, e aqui ficam as duas trancas: a permissao
`cadastros` para enviar, e a permissao `config` para LIGAR o interruptor.

🚨 O HTTP 200 NAO PROVA NADA. `id: 0` CRIA, `id != 0` atualiza, e em 27/07 um
`PUT` incompleto criou 88 veiculos respondendo 200. A prova e o TOTAL DA BASE
antes e depois, e ele vai gravado em `cadastro_envio` junto com o payload.

🚨 `/espelho/atualizar` SO LE o Harmonit. Ela recarrega `harmonit_clientes`, a
mesma coisa que o `import_harmonit_clientes.py` faz desde sempre, e por isso
nao precisa de decisao nova. ⚠️ `take` tem teto 100 na API deles -- pedir mais
devolve 100 calado, e o laco acharia que acabou.
"""
import asyncio
import json
import logging
import sqlite3
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from ... import storage
from ...harmonit_client import harmonit_get
from ..auth import requer_aba
from .. import abas as abas_painel
from .. import cadastro_harmonit as harm
from .. import cadastro_leitura as leitura
from .. import cadastro_tabelas as tabelas

log = logging.getLogger("fpsl.cadastros_router")

router = APIRouter(
    prefix="/painel/api/cadastros",
    tags=["cadastros"],
    dependencies=[Depends(requer_aba("cadastros"))],
)

# ⚠️ TETO DA API DELES, medido: `take` acima de 100 volta 100 sem avisar.
TAKE = 100


def _connect():
    conn = sqlite3.connect(storage.DB_PATH, timeout=30)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


async def _exec(fn, *a, **kw):
    """Roda `fn(conn, ...)` fora do laco, com as tabelas garantidas."""
    def _run():
        with _connect() as conn:
            tabelas.criar(conn)
            tabelas.migrar(conn)
            r = fn(conn, *a, **kw)
            conn.commit()
            return r
    return await asyncio.get_running_loop().run_in_executor(None, _run)


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _por(usuario: dict) -> str:
    """O autor sai do TOKEN, nunca do corpo. Mesma regua da CAR e da CTR."""
    return str(usuario.get("login") or usuario.get("email") or "?")


def _texto(v, limite=200) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s[:limite] if s else None


# ─────────────────────────────── Resumo ───────────────────────────────
@router.get("/resumo")
async def ver_resumo():
    """Os cartoes da `CAD_2.1`, contados na hora."""
    return await _exec(leitura.resumo)


# ─────────────────────── Empresas e Pessoas ───────────────────────
@router.get("/empresas")
async def listar_empresas(busca: str | None = Query(None, max_length=120),
                          fonte: str | None = Query(None, max_length=20),
                          todos: bool = Query(False)):
    return await _exec(leitura.empresas, busca, fonte, todos)


@router.get("/empresas/conferir/{documento}")
async def conferir_documento(documento: str):
    """A "Nova entidade" confere o documento ANTES de criar -- SO LEITURA.

    🔵 08/12, dele: *"valide se o nova entidade bate com os do harmonit se
    possivel - via API"*. Responde as duas perguntas de uma vez: o FPSL ja tem
    esta ficha? e o Harmonit, ao vivo, tem este cliente? Se tem, devolve os
    dados ja no formato da ficha (`harm.ficha_do_erp`) para a tela partir deles.

    🚨 Pelo `harm.ler_por_documento`, nunca por chamada direta daqui: o router
    so fala com o ERP num lugar (trava [11e] do `teste_cadastros.py`).
    """
    chave = tabelas.so_digitos(documento)
    if not tabelas.documento_serve(chave):
        raise HTTPException(422, "documento invalido: CNPJ com 14 digitos ou CPF com 11")
    ja = await _exec(leitura.ficha_empresa, chave)
    try:
        no_erp = await harm.ler_por_documento(chave)
    except HTTPException as exc:
        raise HTTPException(502, f"o Harmonit nao respondeu: {exc.detail}")
    return {
        "documento": chave,
        "ja_cadastrado": ja is not None,
        "no_harmonit": [harm.ficha_do_erp(c) for c in no_erp if isinstance(c, dict)],
    }


@router.get("/empresas/{cnpj}")
async def ver_empresa(cnpj: str):
    ficha = await _exec(leitura.ficha_empresa, cnpj)
    if ficha is None:
        raise HTTPException(404, "empresa nao cadastrada")
    return ficha


@router.post("/empresas")
async def gravar_empresa(corpo: dict,
                         usuario: dict = Depends(requer_aba("cadastros"))):
    """Cria ou atualiza a ficha NO FPSL. Nao fala com o Harmonit.

    🚨 A GRAVACAO AQUI NAO VAI PARA O ERP, e a tela diz isso. Quando a E1
    subir, e este o ponto em que o POST do Harmonit entra -- e ele vai exigir
    o `harmonit_id` desta linha, porque sem id o ERP CRIA em vez de atualizar.
    """
    chave = tabelas.so_digitos(corpo.get("cnpj"))
    if not chave:
        raise HTTPException(400, "informe o CNPJ ou CPF")
    # 🚨 `00000000000000` NAO E DOCUMENTO, e o Harmonit tem 8 clientes com ele.
    # Aceitar aqui daria o mesmo estrago que a semeadura quase fez: a proxima
    # empresa com zero por documento sobrescreveria esta ficha, calada.
    if not tabelas.documento_serve(chave):
        raise HTTPException(
            400, f"{chave} nao serve como documento: precisa de 11 (CPF) ou "
                 f"14 digitos (CNPJ), e nao pode ser tudo igual")
    razao = _texto(corpo.get("razao"))
    if not razao:
        raise HTTPException(400, "informe a razao social ou o nome")
    por, agora = _por(usuario), _agora()

    # 🔵 08/12: a "Nova entidade" que partiu do Harmonit nasce VINCULADA a ele.
    # 🚨 O ID VEM DO ERP, NUNCA DA TELA: o servidor rele o documento e so
    # vincula se houver EXATAMENTE um cliente com ele. Aceitar o id do corpo
    # deixaria qualquer um apontar a ficha para o cliente errado do ERP, e a
    # escrita de volta (E1) atualizaria a empresa errada.
    vinculo = None
    if corpo.get("vincular_harmonit"):
        try:
            achados = [c for c in await harm.ler_por_documento(chave) if isinstance(c, dict)]
        except HTTPException as exc:
            raise HTTPException(502, f"o Harmonit nao respondeu: {exc.detail}")
        if len(achados) == 1 and achados[0].get("id"):
            vinculo = int(achados[0]["id"])

    def _grava(conn):
        existe = conn.execute(
            "SELECT 1 FROM cadastro_empresa WHERE cnpj = ?", (chave,)).fetchone()
        dados = (
            corpo.get("tipo_pessoa"), razao, _texto(corpo.get("fantasia")),
            _texto(corpo.get("cep"), 20), _texto(corpo.get("endereco")),
            _texto(corpo.get("numero"), 20), _texto(corpo.get("bairro")),
            _texto(corpo.get("cidade")), _texto(corpo.get("uf"), 2),
            _texto(corpo.get("email")), _texto(corpo.get("telefone"), 40),
            1 if corpo.get("ativo", True) else 0, agora, por,
        )
        if existe:
            # ⚠️ `fonte` NAO SE MEXE NUM UPDATE vindo da tela: quem foi
            # editado a mao vira `manual` (abaixo), e quem veio do ERP e nao
            # mudou continua dizendo que veio do ERP.
            conn.execute("""
                UPDATE cadastro_empresa SET tipo_pessoa=?, razao=?, fantasia=?,
                       cep=?, endereco=?, numero=?, bairro=?, cidade=?, uf=?,
                       email=?, telefone=?, ativo=?, atualizado_em=?,
                       atualizado_por=?, fonte='manual'
                WHERE cnpj=?""", dados + (chave,))
        else:
            conn.execute("""
                INSERT INTO cadastro_empresa
                    (cnpj, tipo_pessoa, razao, fantasia, cep, endereco, numero,
                     bairro, cidade, uf, email, telefone, ativo, atualizado_em,
                     atualizado_por, fonte, criado_em, harmonit_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (chave,) + dados + ("harmonit" if vinculo else "manual", agora, vinculo))
        return leitura.ficha_empresa(conn, chave)

    log.info("CADASTROS: ficha de empresa %s gravada por %s", chave, por)
    return await _exec(_grava)


@router.post("/empresas/semear")
async def semear_empresas(usuario: dict = Depends(requer_aba("cadastros"))):
    """Preenche `cadastro_empresa` com o que o FPSL JA SABE. Nao usa a rede.

    Duas fontes, nesta ordem: o espelho `harmonit_clientes` (razao, fantasia,
    endereco, contato e o `harmonit_id`) e o `contrato_cliente` (so o nome --
    e a unica tabela do FPSL que tem nome de cliente).

    🚨 NAO SOBRESCREVE FICHA QUE ALGUEM EDITOU. Linha com `fonte='manual'`
    fica como esta; semear por cima apagaria a correcao de quem corrigiu, que
    e o jeito mais barato de ensinar a nao usar a tela.

    ⚠️ IDEMPOTENTE: rodar de novo so acrescenta o que falta.
    """
    por, agora = _por(usuario), _agora()

    def _semeia(conn):
        criadas = {"harmonit": 0, "contrato": 0}
        atualizadas = 0
        preservadas = 0
        # 🚨 QUEM FICOU DE FORA SE CONTA, e foi um achado caro: ver
        # `cadastro_tabelas.documento_serve`. Devolver so "criadas" faria a
        # semeadura parecer completa enquanto deixava gente para tras.
        sem_documento = {"harmonit": 0, "contrato": 0}

        if leitura._tem(conn, "harmonit_clientes"):
            # 🆕 08/12: o telefone vem quando o espelho já o tem (espelho antigo, NULL)
            tel = ("telefone" if "telefone" in {r[1] for r in conn.execute(
                "PRAGMA table_info(harmonit_clientes)")} else "NULL")
            for h in conn.execute(f"""
                    SELECT id, nome, nome_fantasia, cnpj_cpf, tipo_pessoa, cep,
                           endereco, numero, bairro, cidade, uf, email,
                           situacao_desc, ativo, {tel}
                    FROM harmonit_clientes"""):
                chave = tabelas.so_digitos(h[3])
                if not tabelas.documento_serve(chave):
                    # cliente do ERP sem documento usavel: nao ha chave, e
                    # inventar uma juntaria empresas diferentes numa ficha so
                    sem_documento["harmonit"] += 1
                    continue
                atual = conn.execute(
                    "SELECT fonte FROM cadastro_empresa WHERE cnpj = ?",
                    (chave,)).fetchone()
                if atual and atual[0] == "manual":
                    preservadas += 1
                    continue
                # 🆕 09/12: o documento igual ao da ficha sai do nome (decisão dele).
                campos = (h[4], tabelas.nome_sem_documento(h[1], chave) or "(sem nome)",
                          h[2], h[5], h[6], h[7],
                          h[8], h[9], h[10], h[11], h[12],
                          1 if h[13] else 0, h[0], agora, agora, por)
                if atual:
                    conn.execute("""
                        UPDATE cadastro_empresa SET tipo_pessoa=?, razao=?,
                               fantasia=?, cep=?, endereco=?, numero=?, bairro=?,
                               cidade=?, uf=?, email=?, situacao=?, ativo=?,
                               harmonit_id=?, harmonit_sync_em=?,
                               atualizado_em=?, atualizado_por=?,
                               fonte='harmonit',
                               telefone=COALESCE(?, telefone)
                        WHERE cnpj=?""", campos + (h[14], chave))
                    atualizadas += 1
                else:
                    conn.execute("""
                        INSERT INTO cadastro_empresa
                            (cnpj, tipo_pessoa, razao, fantasia, cep, endereco,
                             numero, bairro, cidade, uf, email, situacao, ativo,
                             harmonit_id, harmonit_sync_em, atualizado_em,
                             atualizado_por, fonte, criado_em, telefone)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'harmonit',?,?)""",
                        (chave,) + campos + (agora, h[14]))
                    criadas["harmonit"] += 1

        if leitura._tem(conn, "contrato_cliente"):
            for cc in conn.execute("SELECT cnpj, nome FROM contrato_cliente"):
                chave = tabelas.so_digitos(cc[0])
                if not tabelas.documento_serve(chave):
                    sem_documento["contrato"] += 1
                    continue
                if conn.execute("SELECT 1 FROM cadastro_empresa WHERE cnpj=?",
                                (chave,)).fetchone():
                    continue
                conn.execute("""
                    INSERT INTO cadastro_empresa
                        (cnpj, razao, ativo, atualizado_em, atualizado_por,
                         fonte, criado_em)
                    VALUES (?,?,1,?,?, 'contrato', ?)""",
                    (chave, tabelas.nome_sem_documento(cc[1], chave) or "(sem nome)",
                     agora, por, agora))
                criadas["contrato"] += 1

        return {"criadas": criadas, "atualizadas": atualizadas,
                "preservadas_manuais": preservadas,
                "sem_documento": sem_documento,
                "resumo": leitura.resumo(conn)}

    r = await _exec(_semeia)
    log.info("CADASTROS: semeadura por %s -> %s", por, r["criadas"])
    return r


@router.post("/espelho/atualizar")
async def atualizar_espelho(usuario: dict = Depends(requer_aba("cadastros"))):
    """Recarrega `harmonit_clientes` lendo o ERP. 🚨 SO LEITURA.

    E o mesmo trabalho do `import_harmonit_clientes.py`, que existe desde
    sempre: `GET /ObterClientes` paginado. ⚠️ O espelho e recarregado INTEIRO
    dentro de uma transacao -- apagar antes e falhar no meio deixaria a tela
    sem base nenhuma, e ninguem saberia por que.
    """
    por = _por(usuario)
    colhidos: list[dict] = []
    skip, total_erp = 0, 0
    while True:
        r = await harmonit_get("/ObterClientes",
                               {"skip": skip, "take": TAKE, "somenteAtivos": "true"})
        lista = (r or {}).get("lista") or []
        if not lista:
            break
        colhidos.extend(lista)
        total_erp = ((r or {}).get("sumario") or {}).get("contador", 0)
        skip += TAKE
        if skip >= total_erp or len(lista) < TAKE:
            break

    agora = _agora()

    def _grava(conn):
        conn.execute("""
            CREATE TABLE IF NOT EXISTS harmonit_clientes (
                id INTEGER PRIMARY KEY, nome TEXT, nome_fantasia TEXT,
                codigo_cliente TEXT, situacao_desc TEXT, situacao_id INTEGER,
                cnpj_cpf TEXT, tipo_pessoa INTEGER, ativo INTEGER,
                bloqueado INTEGER, cep TEXT, endereco TEXT, numero TEXT,
                bairro TEXT, cidade TEXT, uf TEXT, email TEXT,
                importado_em TEXT NOT NULL, telefone TEXT)""")
        # 🆕 08/12: o espelho que já existia nasceu sem `telefone` (0 de 961
        # fichas tinham telefone, e 7 de 8 clientes do ERP trazem).
        if "telefone" not in {r[1] for r in conn.execute("PRAGMA table_info(harmonit_clientes)")}:
            conn.execute("ALTER TABLE harmonit_clientes ADD COLUMN telefone TEXT")
        antes = leitura._conta(conn, "SELECT COUNT(*) FROM harmonit_clientes")
        conn.execute("DELETE FROM harmonit_clientes")
        for c in colhidos:
            end = c.get("enderecoPrincipal") or {}
            ct = c.get("contatoPrincipal") or {}
            conn.execute("""
                INSERT OR REPLACE INTO harmonit_clientes
                (id, nome, nome_fantasia, codigo_cliente, situacao_desc,
                 situacao_id, cnpj_cpf, tipo_pessoa, ativo, bloqueado, cep,
                 endereco, numero, bairro, cidade, uf, email, importado_em,
                 telefone)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (c.get("id"), c.get("nome"), c.get("nomeFantasia"),
                 c.get("codigoCliente"), c.get("situacaoClienteDesc"),
                 c.get("situacaoClienteId"), c.get("cnpJ_CPF"),
                 c.get("tipoPessoa"), 1 if c.get("ativo") else 0,
                 1 if c.get("bloqueado") else 0, end.get("cep"),
                 end.get("endereco"), end.get("numero"), end.get("bairro"),
                 end.get("cidade"), end.get("uf"), ct.get("email"), agora,
                 harm.telefone_do_contato(ct)))
        return {"antes": antes,
                "depois": leitura._conta(conn, "SELECT COUNT(*) FROM harmonit_clientes"),
                "contador_do_erp": total_erp, "em": agora}

    r = await _exec(_grava)
    log.info("CADASTROS: espelho recarregado por %s -> %s linhas", por, r["depois"])
    return r


# ──────────────── A escrita de volta no Harmonit (E1) ────────────────
# 🔵 DECISAO DELE, 03/12: *"a escrita de volta ja sobe, mas nasce desligada"*.
# A regra mora em `cadastro_harmonit.py`, que e exercitavel sem rede; aqui
# ficam as duas trancas -- a permissao e o interruptor.
@router.get("/interruptor")
async def ver_interruptor():
    """O estado da escrita no Harmonit, e quem pode mexer nele."""
    return {"ligada": harm.ligada(await storage.get_config(harm.FLAG)),
            "muda_quem_tem": "config"}


@router.put("/interruptor")
async def mudar_interruptor(corpo: dict, _=Depends(requer_aba("config"))):
    """Liga/desliga a escrita. 🚨 MUDAR EXIGE `config`, nao `cadastros`.

    A mesma regua do interruptor do espelho do faturado e da auditoria da CTR:
    quem opera o cadastro nao precisa ligar escrita em ERP de terceiro, e
    escrita ligada por engano fala com a base de outra empresa.
    """
    if not isinstance(corpo, dict) or "ligada" not in corpo:
        raise HTTPException(400, "informe `ligada` (true/false)")
    ligar = bool(corpo.get("ligada"))
    await storage.set_config(harm.FLAG, "true" if ligar else "false")
    log.info("CADASTROS: escrita no Harmonit %s", "LIGADA" if ligar else "DESLIGADA")
    return {"ligada": ligar, "muda_quem_tem": "config"}


@router.get("/empresas/{cnpj}/envios")
async def ver_envios(cnpj: str):
    """O historico de envios desta ficha ao ERP, do mais novo para o mais velho."""
    chave = tabelas.so_digitos(cnpj)

    def _le(conn):
        return {"envios": [{
            "id": r[0], "gesto": r[1], "harmonit_id": r[2],
            "total_antes": r[3], "total_depois": r[4], "veredito": r[5],
            "explica": r[6], "por": r[7], "em": r[8],
        } for r in conn.execute("""
            SELECT id, gesto, harmonit_id, total_antes, total_depois,
                   veredito, explica, por, em
            FROM cadastro_envio WHERE cnpj = ? ORDER BY em DESC LIMIT 50""",
            (chave,))]}
    return await _exec(_le)


@router.post("/empresas/{cnpj}/enviar")
async def enviar_ao_harmonit(cnpj: str, corpo: dict | None = None,
                             usuario: dict = Depends(requer_aba("cadastros"))):
    """Manda a ficha ao Harmonit. 🚨 A PROVA E O TOTAL DA BASE, nao o HTTP.

    ⚠️ CRIAR E OUTRO GESTO e pede `criar: true` no corpo. 📏 51 das 961 fichas
    nao tem `harmonit_id` (vieram so do contrato): um botao que "sincroniza"
    sem distinguir criaria 51 clientes num clique, que e a forma de 03/12 do
    acidente de 27/07.
    """
    chave = tabelas.so_digitos(cnpj)
    criar = bool((corpo or {}).get("criar"))
    por, agora = _por(usuario), _agora()

    if not harm.ligada(await storage.get_config(harm.FLAG)):
        raise HTTPException(
            409, "a escrita no Harmonit esta desligada; liga-se no interruptor "
                 "desta tela, e isso exige a permissao `config`")

    ficha = await _exec(leitura.ficha_empresa, chave)
    if ficha is None:
        raise HTTPException(404, "empresa nao cadastrada")
    if criar and ficha.get("harmonit_id") is not None:
        raise HTTPException(
            409, f"esta ficha ja tem o id {ficha['harmonit_id']} no Harmonit: "
                 f"criar faria um segundo cliente com o mesmo documento")
    if not criar and ficha.get("harmonit_id") is None:
        raise HTTPException(
            409, "esta ficha nao tem id no Harmonit: enviar como atualizacao "
                 "CRIARIA um cliente. Para criar de propósito, `criar: true`")

    r = await harm.enviar(ficha, criar=criar)

    def _registra(conn):
        conn.execute("""
            INSERT INTO cadastro_envio
                (cnpj, harmonit_id, gesto, total_antes, total_depois,
                 veredito, explica, enviado, resposta, por, em)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (chave, ficha.get("harmonit_id"), "criar" if criar else "atualizar",
             r.get("antes"), r.get("depois"), r.get("veredito"),
             r.get("explica"), json.dumps(r.get("enviado"), ensure_ascii=False),
             json.dumps(r.get("resposta"), ensure_ascii=False)[:4000], por, agora))
        # ⚠️ `harmonit_sync_em` so se marca quando a PROVA disse que deu certo.
        # Marcar no 200 faria a ficha afirmar que esta em dia com o ERP depois
        # de um envio que duplicou.
        if r.get("ok"):
            conn.execute("UPDATE cadastro_empresa SET harmonit_sync_em = ? "
                         "WHERE cnpj = ?", (agora, chave))
        return leitura.ficha_empresa(conn, chave)

    r["ficha"] = await _exec(_registra)
    return r


# ───────────────────────────── Parceiros ─────────────────────────────
@router.get("/parceiros")
async def listar_parceiros(busca: str | None = Query(None, max_length=120)):
    return await _exec(leitura.parceiros, busca)


@router.post("/parceiros")
async def gravar_parceiro(corpo: dict,
                          usuario: dict = Depends(requer_aba("cadastros"))):
    """Cria ou atualiza um parceiro. 🚨 O FPSL E DONO: nao ha ERP com que
    sincronizar -- as 90 rotas do Harmonit nao tem `/Fornecedor`."""
    razao = _texto(corpo.get("razao"))
    if not razao:
        raise HTTPException(400, "informe a razao social ou o nome")
    ident = corpo.get("id")
    cnpj = tabelas.so_digitos(corpo.get("cnpj")) or None
    por, agora = _por(usuario), _agora()
    dados = (cnpj, razao, _texto(corpo.get("fantasia")),
             _texto(corpo.get("tipo"), 20) or "fornecedor",
             _texto(corpo.get("contato")), _texto(corpo.get("email")),
             _texto(corpo.get("telefone"), 40), _texto(corpo.get("cidade")),
             _texto(corpo.get("uf"), 2), _texto(corpo.get("observacao"), 800),
             1 if corpo.get("ativo", True) else 0, agora, por)

    def _grava(conn):
        if ident:
            n = conn.execute("""
                UPDATE cadastro_parceiro SET cnpj=?, razao=?, fantasia=?, tipo=?,
                       contato=?, email=?, telefone=?, cidade=?, uf=?,
                       observacao=?, ativo=?, atualizado_em=?, atualizado_por=?
                WHERE id=?""", dados + (int(ident),)).rowcount
            if not n:
                raise HTTPException(404, "parceiro nao encontrado")
            novo = int(ident)
        else:
            cur = conn.execute("""
                INSERT INTO cadastro_parceiro
                    (cnpj, razao, fantasia, tipo, contato, email, telefone,
                     cidade, uf, observacao, ativo, atualizado_em,
                     atualizado_por, criado_em, criado_por)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", dados + (agora, por))
            novo = cur.lastrowid
        return {"id": novo, "lista": leitura.parceiros(conn)}

    try:
        return await _exec(_grava)
    except sqlite3.IntegrityError:
        # 🚨 O INDICE UNICO E PARCIAL (so vale com documento preenchido), e
        # dizer QUAL documento repetiu e o que evita a segunda tentativa cega.
        raise HTTPException(409, f"ja existe parceiro com o documento {cnpj}")


# ────────────────────────────── Interno ──────────────────────────────
@router.get("/interno")
async def ver_interno():
    """Quem trabalha aqui e o que alcanca. 🚨 SO LEITURA -- a escrita continua
    na `CFG_2.1`, guardada por `get_owner_painel`."""
    return await _exec(leitura.interno, abas_painel.para_frontend())


# 🆕 08/12/2026 — A FICHA INTERNA DO COLABORADOR. 🔵 Dele: *"aqui manteremos os
# cadastros dos colaboradores, então é uma Ficha, só que interna"* e *"la
# ficarão controle de logs ocultos por botões com caixa de dialogo de hora de
# login e logout por dia e se possivel dados de MicroSIP e IP e nome maquina"*.
#
# 🚨 AS PERMISSÕES CONTINUAM SÓ DE LEITURA AQUI (a `CFG_2.1` concede). O que se
# grava é a `cadastro_interno`: setor, sistemas, e-mails e observação --
# registro de controle, que não dá acesso a ninguém.
def _email_chave(v) -> str:
    e = str(v or "").strip().lower()
    if "@" not in e or len(e) > 200:
        raise HTTPException(422, "informe o e-mail da pessoa")
    return e


@router.get("/interno/ficha")
async def ver_ficha_interna(email: str = Query(...)):
    chave = _email_chave(email)

    def _le(conn):
        r = conn.execute("""SELECT email, nome, setor, sistemas, emails, observacao,
                                   atualizado_em, atualizado_por
                              FROM cadastro_interno WHERE email = ?""", (chave,)).fetchone()
        campos = ("email", "nome", "setor", "sistemas", "emails", "observacao",
                  "atualizado_em", "atualizado_por")
        return dict(zip(campos, r)) if r else {"email": chave}
    return await _exec(_le)


@router.post("/interno/ficha")
async def gravar_ficha_interna(corpo: dict,
                               usuario: dict = Depends(requer_aba("cadastros"))):
    chave = _email_chave(corpo.get("email"))
    por, agora = _por(usuario), _agora()
    dados = (_texto(corpo.get("nome")), _texto(corpo.get("setor"), 80),
             _texto(corpo.get("sistemas"), 2000), _texto(corpo.get("emails"), 2000),
             _texto(corpo.get("observacao"), 2000))

    def _grava(conn):
        conn.execute("""
            INSERT INTO cadastro_interno
                (email, nome, setor, sistemas, emails, observacao,
                 criado_em, atualizado_em, atualizado_por)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(email) DO UPDATE SET
                nome=excluded.nome, setor=excluded.setor, sistemas=excluded.sistemas,
                emails=excluded.emails, observacao=excluded.observacao,
                atualizado_em=excluded.atualizado_em,
                atualizado_por=excluded.atualizado_por""",
            (chave,) + dados + (agora, agora, por))
        return {"email": chave, "atualizado_em": agora, "atualizado_por": por}
    return await _exec(_grava)


@router.get("/interno/acessos/{atendente_id}")
async def ver_acessos(atendente_id: int, dias: int = Query(30, ge=1, le=90)):
    """Entrada e última atividade por dia + MicroSIP, lidos do MoviZap pela
    ponte (só leitura). O histórico existe a partir de 08/12/2026."""
    from .. import movizap_ponte
    return await asyncio.get_running_loop().run_in_executor(
        None, movizap_ponte.acessos, atendente_id, dias)
