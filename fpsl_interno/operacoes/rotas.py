"""As rotas da guia "Gerar do termo": a aba Operações do FPSL atual, por dentro do FPSL interno. 14/12/2026.

🔵 Dele, 14/12: *"O Gerar termo deve ser igual é hoje no FPSL, mesma lógica de etapas, avanços de
tela, etc sem tirar nem pôr"*; o cliente *"consultará internamente mesmo"*; os itens vêm *"da base
que montamos dos itens, com o código"*; a escrita na WESO fica *"pronta, só que com interruptor
desligado"*; e há UMA etapa nova, entre Placas e OS: os itens por placa, já marcados pela
quantidade do termo, com ajuste à mão -- *"é só bater a conta certinho"*.

O que é CÓPIA do FPSL atual (regra nenhuma reescrita): a lista de perfis, a leitura do termo
(`/extrair`), a montagem das OS (`operacoes_os.montar`), a regra de retirada e a previsão da rescisão.
O que MUDA é a borda: cliente, vínculo de item, modelo e equipamento vêm da base interna; a OS nasce
interna (`ordem.criar`), não no Harmonit. O que é NOVO: `/alocacao` e o campo `alocacao` do pedido.
🚨 Nada aqui fala com o Harmonit nem com o FPSL atual.
"""
import io, json, logging, os, uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile

from .. import nucleo, ordem, bases
from ..ordem import FUSO
from . import operacoes_config as cfg, operacoes_extracao as extracao, operacoes_conferencia as conf, operacoes_os as oos, operacoes_retirada as retirada
from . import placas as regra_placa, equipamentos_internos as eqp, storage_interno as storage
from .pdf_extractor import extrair_campos

log = logging.getLogger("fpsl_interno.operacoes")
ESQUEMA = """
CREATE TABLE IF NOT EXISTS operacao_lote (
  lote TEXT PRIMARY KEY, perfil TEXT NOT NULL, termo TEXT, documento TEXT, cliente_id INTEGER, leitura_json TEXT, pedido_json TEXT,
  criado_em TEXT NOT NULL, por TEXT NOT NULL, encerrado_em TEXT);
CREATE TABLE IF NOT EXISTS operacao_passo (
  id INTEGER PRIMARY KEY, lote TEXT NOT NULL, etapa INTEGER NOT NULL, acao TEXT NOT NULL, placa TEXT, descricao TEXT, os_numero INTEGER, erro TEXT, quando TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS operacao_passo_lote ON operacao_passo(lote);
"""
ESCRITA_WESO_LIGADA = False      # o interruptor. Desligado: a placa nasce só na base interna.
_gerando: set = set()


def preparar(con, banco: str, pasta_dos_termos: str | None = None) -> None:
    global PASTA
    PASTA = pasta_dos_termos
    con.executescript(ESQUEMA); con.commit()
    storage.BANCO = banco; eqp.BANCO = banco


def _so_doc(v) -> str:
    return "".join(c for c in str(v or "") if c.isalnum())


def _linhas(cur) -> list:
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _passo(c, lote, etapa, acao, placa=None, descricao=None, os_numero=None, erro=None):
    if lote: c.execute("INSERT INTO operacao_passo (lote, etapa, acao, placa, descricao, os_numero, erro, quando) VALUES (?,?,?,?,?,?,?,?)", (lote, etapa, acao, placa, descricao, os_numero, erro, nucleo.agora()))


def _cliente_por_id(c, cliente_id):
    r = _linhas(c.execute("SELECT * FROM cliente_cadastro WHERE harmonit_id=?", (cliente_id,)))
    return r[0] if r else None


def _produto(c, harmonit_id, descricao_reserva="") -> dict:
    """Código e nome do item, pela base de itens clonada. Sem par no catálogo, o código é o id de origem (H<id>)."""
    p = bases.produto_do_harmonit(c, harmonit_id)
    if p: return {"codigo": p["codigo"], "descricao": p["nome"], "tipo": p["tipo"], "unidade": p["unidade"] or "UN"}
    v = c.execute("SELECT harmonit_descricao, harmonit_tipo FROM vinculo_item WHERE harmonit_id=? AND harmonit_descricao IS NOT NULL LIMIT 1", (harmonit_id,)).fetchone()
    nome = (v[0] if v else "") or cfg.SERVICO_NOME.get(harmonit_id) or descricao_reserva or f"item {harmonit_id}"
    return {"codigo": f"H{harmonit_id}", "descricao": nome, "tipo": (v[1] if v else None) or "produto", "unidade": "UN"}


# ───────────────────────── o termo no INVENTÁRIO do cliente ─────────────────────────
# 🔵 Dele: o termo movimenta Contratual, OP e Financeiro, e a chave é 1 veículo do cliente. Ao gerar as OS, o MESMO PDF
# é aplicado no inventário (veículo que entra, sai ou troca; item mensal, comodato ou teste por placa; cobrança única na
# variável do mês).
# 🚨 SÃO DOIS LEITORES, E É DE PROPÓSITO (medido em 14/12 nos termos de fixture, `tests/ensaio_adaptador.py`): o leitor da
# Operações foi feito para a OS e não traz o que o inventário precisa -- "Adicional mensal" sai sem regra, item devolvido
# na rescisão sai como comodato, a substituição não traz item nenhum. O leitor de contrato (`leitor.py`, provado nos 69
# termos) é quem alimenta o inventário. Os dois têm de concordar nas PLACAS; se não concordam, o inventário não muda e a
# tela diz por quê. A marcação da etapa "Itens por placa" vale para os dois lados.
PASTA = None                      # onde o PDF de cada rodada fica guardado (o serviço põe ao subir)
PREFIXOS_DE_MENSAL = ("ADICIONAL MENSAL: ", "ADICIONAL MENSAL ", "MENSALIDADE ")


def aplicar_no_inventario(c, body, pre: dict, autor: str) -> dict:
    """Aplica o termo desta rodada no inventário. Nunca levanta: o que não deu vira `motivo`, e as OS não dependem disto."""
    from .. import leitor
    nao = lambda motivo: {"aplicado": False, "motivo": motivo, "pendencias": []}
    perfil = pre["perfil"]; termo = (body.termo or "").strip()
    if perfil.get("sem_termo") or perfil.get("venda") or not termo.isdigit():
        return nao("Este tipo de operação não muda o inventário do cliente.")
    n = int(termo)
    if c.execute("SELECT 1 FROM termo WHERE numero=?", (n,)).fetchone():
        return nao(f"O termo {n} já estava aplicado no inventário.")
    caminho = os.path.join(PASTA, f"{body.lote}.pdf") if PASTA and body.lote and str(body.lote).isalnum() else ""
    if not caminho or not os.path.exists(caminho):
        return nao("O PDF desta rodada não foi encontrado: o inventário não foi alterado.")
    try: T, L = leitor.extrair(caminho, n)
    except Exception as e:
        log.exception("inventario: leitura do termo %s falhou (%s)", n, type(e).__name__)
        return nao(f"Não consegui ler o termo {n} para o inventário. As OS foram geradas; o inventário não foi alterado.")
    if not T.get("classe"): return nao(f"Não reconheci o tipo do termo {n} para o inventário. O inventário não foi alterado.")
    veics = [l for l in L if l["tipo_linha"] == "VEICULO"]
    ident = lambda l: nucleo.chave_placa(l.get("placa_chave") or l.get("chassi") or "")
    do_leitor = sorted(ident(l) for l in veics if ident(l))
    da_tela = sorted({nucleo.chave_placa(p.placa) for p in body.placas if p.placa} | {nucleo.chave_placa(p.placa_entrada) for p in body.placas if p.placa_entrada})
    if do_leitor != da_tela:
        return nao(f"As placas lidas do termo para o inventário ({', '.join(do_leitor) or 'nenhuma'}) não são as mesmas desta rodada ({', '.join(da_tela) or 'nenhuma'}). O inventário não foi alterado.")
    cli = _cliente_por_id(c, body.cliente_id)
    if cli and cli.get("doc"): T["cliente_doc_digitos"] = cli["doc"]          # o cliente é o CONFERIDO na etapa 2, não o que o papel escreveu
    # a marcação da etapa "Itens por placa", passada para as linhas do termo
    por_item: dict = {}
    for idx, p in enumerate(body.placas):
        for m in (pre["alocacao"][idx] if idx < len(pre["alocacao"]) else []):
            if not m.get("nas_duas"): por_item.setdefault(oos.norm_desc(m["descricao"]), set()).add(nucleo.chave_placa(p.placa))
    seq_de = {ident(l): int(l["seq"]) for l in veics if ident(l)}
    amarracao = {}
    for l in L:
        if l["tipo_linha"] != "ITEM" or nucleo.natureza(l) not in ("MENSAL", "COMODATO", "TESTE"): continue
        nome = oos.norm_desc(l.get("item_servico") or l.get("equipamento") or "")
        base = next((nome[len(px):] for px in PREFIXOS_DE_MENSAL if nome.startswith(px)), nome)      # o adicional mensal de um acessório segue a placa do acessório
        placas = por_item.get(nome) or por_item.get(base)
        seqs = sorted(seq_de[k] for k in (placas or ()) if k in seq_de)
        q = nucleo.inteiro(l.get("quantidade"))
        if seqs and (q is None or q == len(seqs)): amarracao[str(int(l["seq"]))] = seqs
    c.execute("SAVEPOINT inventario")
    try: r = nucleo.aplicar_termo(c, T, L, autor, amarracao)
    except Exception as e:
        c.execute("ROLLBACK TO inventario"); c.execute("RELEASE inventario")
        log.exception("inventario: aplicar o termo %s falhou (%s)", n, type(e).__name__)
        return nao(f"Não consegui aplicar o termo {n} no inventário ({type(e).__name__}). As OS foram geradas; o inventário não foi alterado.")
    c.execute("RELEASE inventario")
    um = lambda sql: c.execute(sql, (n,)).fetchone()[0]
    return {"aplicado": r == "aplicado", "motivo": "", "termo": n, "tipo": T.get("classe"),
            "veiculos": um("SELECT count(DISTINCT veiculo_id) FROM movimento WHERE termo=?"), "itens": um("SELECT count(*) FROM inventario WHERE termo_entrada=?"),
            "encerrados": um("SELECT count(*) FROM cliente_veiculo WHERE fechado_por=?"), "cobrancas_do_mes": um("SELECT count(*) FROM variavel WHERE termo=?"),
            "pendencias": [r[0] for r in c.execute("SELECT motivo FROM pendencia WHERE termo=? AND resolvida_em IS NULL ORDER BY id", (n,))]}


def montar_router(con, autenticado) -> APIRouter:
    router = APIRouter(prefix="/api/operacoes")

    @router.get("/perfis")
    def listar_perfis(_=Depends(autenticado)):
        return {"perfis": [{"id": nome, "label": p["label"], "sem_termo": bool(p.get("sem_termo")), "etapa_placas": p["etapa_placas"],
                            "recipiente": p.get("placa_teste_sufixo"), "sem_financeira": bool(p.get("sem_financeira")), "os_por_placa": p.get("os_por_placa"),
                            "agregada": bool(p.get("agregada")), "hibrida": bool(p.get("hibrida")), "venda": bool(p.get("venda")),
                            "ressarcimento": bool(p.get("hibrida")), "pede_relacionado": p.get("titularidade") in ("novo", "antigo"),
                            "servicos": cfg.servicos_do_perfil(nome)}
                           for nome, p in cfg.PERFIS.items() if nome in cfg.ativos()],
                "escrita_weso": ESCRITA_WESO_LIGADA}

    # ── etapa 1: o documento ─────────────────────────────────────────────────
    @router.post("/extrair")
    async def extrair(perfil: str = Query(...), arquivo: UploadFile = File(...), c=Depends(con), autor=Depends(autenticado)):
        """Lê o termo. NÃO ESCREVE NADA no inventário e NÃO cruza cliente. (Cópia do `/extrair` do FPSL atual.)"""
        if perfil not in cfg.PERFIS: raise HTTPException(400, f"Tipo de operação desconhecido: {perfil}")
        p = cfg.PERFIS[perfil]
        if p.get("sem_termo"): raise HTTPException(400, f"{p['label']} não nasce de documento — use a entrada digitada.")
        conteudo = await arquivo.read()
        try:
            eh_venda = extracao.eh_termo_venda(io.BytesIO(conteudo))
            if p.get("venda") and not eh_venda:
                raise HTTPException(400, "Este documento não é um termo de venda (não achei o cabeçalho de itens com CÓDIGO, DESCRIÇÃO e QTDE). Escolha o tipo de operação do documento.")
            if eh_venda and not p.get("venda"):
                certo = next((q["label"] for q in cfg.PERFIS.values() if q.get("venda")), "Venda")
                raise HTTPException(400, f"Este documento é um termo de VENDA. Escolha {certo!r} no tipo de operação.")
            eh_novo = extracao.eh_termo_transf_novo(io.BytesIO(conteudo))
            if p.get("leitor_proprio") and not eh_novo:
                raise HTTPException(400, "Este documento não é o termo novo de transferência (\"TERMO DE TRANSF. DE TIT.\"). Escolha o tipo de operação do documento.")
            if eh_novo and not p.get("leitor_proprio"):
                certo = next((q["label"] for q in cfg.PERFIS.values() if q.get("leitor_proprio")), "")
                raise HTTPException(400, f"Este documento é o termo NOVO de transferência. Escolha \"{certo}\" no tipo de operação.")
            if p.get("venda"): campos = extracao.ler_termo_venda(io.BytesIO(conteudo))
            elif eh_novo: campos = extracao.ler_termo_transf_novo(io.BytesIO(conteudo))
            else: campos = extrair_campos(io.BytesIO(conteudo), perfil)
        except HTTPException: raise
        except Exception as exc:
            log.exception("operacoes: falha ao ler o PDF arquivo=%r perfil=%s bytes=%d erro=%s", arquivo.filename, perfil, len(conteudo), type(exc).__name__)
            raise HTTPException(422, f"Não foi possível ler o PDF: {exc}")

        lote = uuid.uuid4().hex[:16]
        if PASTA:                                       # o PDF da rodada fica guardado: é ele que o inventário lê ao gerar as OS
            with open(os.path.join(PASTA, lote + ".pdf"), "wb") as f: f.write(conteudo)
        if p.get("venda"):
            saida = _extrair_venda(c, campos)
        else:
            extras, avisos_extras = extracao.itens_extras(io.BytesIO(conteudo), perfil)
            avisos_extras = list(avisos_extras) + list(campos.get("avisos_extracao") or [])
            termo_relacionado = campos.get("termo_relacionado")
            if not termo_relacionado and p.get("titularidade") == "novo":
                termo_relacionado = extracao.relacionado_novo_titular(io.BytesIO(conteudo))
            linhas = campos.get("placas") or []
            if not linhas and campos.get("pares"):
                linhas = [{"veiculo": par.get("veiculo_saida"), "placa": par.get("placa_saida"), "veiculo_entrada": par.get("veiculo_entrada"),
                           "placa_entrada": par.get("placa_entrada"), "acessorios_entrada": par.get("acessorios_entrada")} for par in campos["pares"]]
            itens = []
            for linha in linhas:
                bruta = str(linha.get("placa") or "").strip(); entrada = str(linha.get("placa_entrada") or "").strip()
                item = {"veiculo": (linha.get("veiculo") or "").strip(), "placa": bruta, "placa_gravada": regra_placa.formatar(bruta) or bruta,
                        "convencional": regra_placa.eh_convencional(bruta), "sem_descricao": not (linha.get("veiculo") or "").strip()}
                if "novo_contrato" in linha: item["novo_contrato"] = linha.get("novo_contrato")
                if entrada:
                    item.update({"veiculo_entrada": (linha.get("veiculo_entrada") or "").strip(), "placa_entrada": entrada,
                                 "placa_entrada_gravada": regra_placa.formatar(entrada) or entrada})
                itens.append(item)
            conferencia = conf.conferir(io.BytesIO(conteudo), campos)
            sem_placa = campos.get("veiculos_sem_placa") or []
            doc = _so_doc(campos.get("cnpj") or campos.get("cpf"))
            saida = {"perfil": perfil, "termo": campos.get("termo"), "documento": doc, "documento_no_termo": bool(doc),
                     "nome_no_termo": campos.get("cliente_nome_sugerido"), "itens": itens, "conferencia": conferencia,
                     "itens_contrato": (campos.get("itens") or []) + extras, "avisos_extracao": avisos_extras, "sem_placa": sem_placa,
                     "recipiente_sufixo": (p.get("placa_teste_sufixo") or "").upper() or None,
                     "taxa_local_diferente": campos.get("taxa_local_diferente"), "taxa_mesmo_local": campos.get("taxa_mesmo_local"),
                     "termo_relacionado": termo_relacionado, "novo_titular": campos.get("novo_titular"),
                     "resumo": {"veiculos": len(itens), "nao_convencionais": sum(1 for i in itens if not i["convencional"]),
                                "sem_descricao": sum(1 for i in itens if i["sem_descricao"]), "nao_lidos": len(sem_placa),
                                "com_entrada": sum(1 for i in itens if i.get("placa_entrada"))}}
        saida["lote"] = lote
        c.execute("INSERT INTO operacao_lote (lote, perfil, termo, documento, leitura_json, criado_em, por) VALUES (?,?,?,?,?,?,?)",
                  (lote, perfil, str(saida.get("termo") or ""), saida.get("documento") or saida.get("cliente_documento") or "", json.dumps(saida, ensure_ascii=False, default=str), nucleo.agora(), autor))
        _passo(c, lote, 1, "lido", descricao=arquivo.filename)
        c.commit()
        return saida

    def _extrair_venda(c, campos: dict) -> dict:
        itens = list(campos.get("itens") or []); avisos = []
        if not itens: raise HTTPException(422, "Li o termo de venda e não achei nenhum item na tabela de CÓDIGO / DESCRIÇÃO / QTDE. Confira o documento.")
        if len(itens) > 1:
            quais = ", ".join(f"{i.get('codigo')} {i.get('descricao')}" for i in itens[:4])
            raise HTTPException(400, f"Este termo tem {len(itens)} itens ({quais}). A OS de entrega leva UM produto e uma quantidade — não escolho qual. Gere uma venda por item, ou diga qual deve ir.")
        item = itens[0]; produto = None
        alvo = str(item.get("codigo") or "").strip().lstrip("0").upper()
        r = c.execute("SELECT harmonit_id, codigo, nome FROM produto WHERE ativo=1 AND (upper(ltrim(codigo,'0'))=? OR cast(harmonit_id AS TEXT)=?)", (alvo, alvo)).fetchone() if alvo else None
        if r: produto = {"id": r[0], "codigo": r[1], "descricao": r[2]}
        else: avisos.append(f"Não achei na base de itens nenhum produto com o código {item.get('codigo')!r} que está no termo ({item.get('descricao')!r}). Escolha o produto na tela.")
        return {"perfil": "venda", "termo": campos.get("numero"), "data": campos.get("data"), "cliente_documento": campos.get("cliente_documento"),
                "item": item, "produto": produto, "itens": [], "sem_placas": True, "avisos_extracao": avisos}

    # ── etapa 2: o cliente (na base interna, pelo documento; nunca pelo nome) ──
    @router.get("/cliente")
    def conferir_cliente(documento: str = Query(...), c=Depends(con), _=Depends(autenticado)):
        doc = _so_doc(documento)
        if not doc: raise HTTPException(400, "Documento vazio.")
        interno = bases.cliente_por_doc(c, doc)
        weso = c.execute("SELECT razao, fantasia, (SELECT count(*) FROM cliente_veiculo v WHERE v.cliente_chave=cliente.chave AND v.situacao='ATIVO') FROM cliente WHERE chave=?", (doc,)).fetchone()
        if interno: situacao, recado = "ok", ""
        else: situacao, recado = "sem_cadastro", "Este documento não está no cadastro de clientes da base interna. Confira o documento, ou busque o cliente pelo nome."
        return {"documento": doc, "situacao": situacao, "recado": recado,
                "interno": None if not interno else {"id": interno["harmonit_id"], "codigo": interno["codigo"], "nome": interno["nome"], "ativo": interno["ativo"]},
                "weso": None if not weso else {"nome": weso[0] or weso[1], "veiculos_ativos": weso[2]}}

    @router.get("/clientes/buscar")
    def buscar_cliente(q: str = Query(..., min_length=3), c=Depends(con), _=Depends(autenticado)):
        return {"clientes": [{"id": x["harmonit_id"], "codigo": x["codigo"], "nome": x["nome"], "documento": x["doc"], "ativo": x["ativo"]} for x in bases.clientes(c, q)]}

    @router.get("/placas/do-cliente")
    def placas_do_cliente(documento: str = Query(...), c=Depends(con), _=Depends(autenticado)):
        return {"placas": [{"placa": v["ident"], "veiculo": v["descricao"] or ""} for v in bases.veiculos_do_cliente(c, _so_doc(documento), limite=500)]}

    @router.get("/servicos/buscar")
    def buscar_servico(q: str = "", c=Depends(con), _=Depends(autenticado)):
        t = "%" + q.strip().upper() + "%"
        return {"servicos": [{"id": r[0], "codigo": r[1], "descricao": r[2]} for r in c.execute(
            "SELECT harmonit_id, codigo, nome FROM produto WHERE ativo=1 AND harmonit_id IS NOT NULL AND tipo<>'produto' AND (upper(nome) LIKE ? OR upper(codigo) LIKE ?) ORDER BY nome LIMIT 40", (t, t))]}

    @router.get("/prioridades")
    def prioridades(c=Depends(con), _=Depends(autenticado)):
        return {"prioridades": [{"id": r[0], "descricao": r[1]} for r in c.execute("SELECT id, descricao FROM prioridade WHERE ativo=1 ORDER BY sla_min DESC")], "padrao": cfg.PRIORIDADE_NORMAL_ID}

    @router.get("/problemas")
    def problemas(c=Depends(con), _=Depends(autenticado)):
        return {"problemas": [{"id": r[0], "descricao": r[1]} for r in c.execute("SELECT id, descricao FROM problema WHERE ativo=1 ORDER BY descricao")]}

    @router.get("/modelos")
    def modelos(_=Depends(autenticado)):
        return {"modelos": storage.listar_modelos_produto()}

    # ── etapa 3: as placas ───────────────────────────────────────────────────
    @router.post("/placas/uma")
    def uma_placa(corpo: dict, c=Depends(con), autor=Depends(autenticado)):
        """Cria (perfis que criam) ou confere (os outros) UMA placa na base interna.

        🚨 ESCRITA NA WESO: interruptor `ESCRITA_WESO_LIGADA`, desligado. Com ele desligado a placa
        nasce só aqui; a resposta diz isso em `weso`.
        """
        perfil = cfg.PERFIS.get(str(corpo.get("perfil") or ""))
        if not perfil: raise HTTPException(400, "Tipo de operação desconhecido.")
        doc = _so_doc(corpo.get("documento")); bruta = str(corpo.get("placa") or "").strip(); lote = corpo.get("lote")
        if not doc: raise HTTPException(400, "Falta o cliente (documento).")
        if not bruta: raise HTTPException(400, "Placa vazia.")
        gravada = regra_placa.formatar(bruta) or bruta
        k = nucleo.chave_placa(gravada)
        existe = c.execute("SELECT id FROM cliente_veiculo WHERE cliente_chave=? AND ident=? AND situacao='ATIVO'", (doc, k)).fetchone()
        noutro = c.execute("SELECT cliente_chave FROM cliente_veiculo WHERE ident=? AND situacao='ATIVO' AND cliente_chave<>? LIMIT 1", (k, doc)).fetchone()
        cria = perfil["etapa_placas"] == "cria" or bool(corpo.get("entrada"))      # na substituição, o veículo que ENTRA nasce aqui
        if existe: situacao, vid = "ja_existia", existe[0]
        elif cria:
            termo = corpo.get("termo"); termo = int(termo) if str(termo or "").isdigit() else None
            desc = str(corpo.get("veiculo") or "").strip()[:cfg.LIMITE_DESCRICAO_VEICULO]
            vid = c.execute("INSERT INTO cliente_veiculo (cliente_chave, ident_tipo, ident, descricao, aberto_por) VALUES (?,?,?,?,?)",
                            (doc, "placa" if regra_placa.eh_convencional(bruta) else "chassi", k, desc, termo)).lastrowid
            nucleo.registrar(c, autor, "VEICULO_CRIADO", termo=termo, veiculo_id=vid, para=k, texto="Gerar do termo, etapa Placas")
            situacao = "criado"
        else: situacao, vid = "nao_encontrada", None
        _passo(c, lote, 3, situacao, placa=gravada, descricao=str(corpo.get("veiculo") or "")[:120])
        c.commit()
        return {"placa": bruta, "placa_gravada": gravada, "situacao": situacao, "veiculo_id": vid, "em_outro_cliente": bool(noutro),
                "weso": "escrita" if ESCRITA_WESO_LIGADA else "desligada"}

    # ── etapas 4 e 5: itens por placa, prévia e geração ──────────────────────
    def _pedido(corpo: dict):
        corpo = dict(corpo or {})
        manual = corpo.pop("alocacao", None)
        try: body = oos.MontarInput(**corpo)
        except Exception as e: raise HTTPException(422, f"Pedido inválido: {str(e)[:200]}")
        return body, manual

    def _resolver_cabecalho(c, perfil: dict) -> dict:
        """Tipo e Problema pelo NOME, contra o cadastro interno (no FPSL atual, contra a lista viva do Harmonit)."""
        resolvido = {}
        for chave_nome, chave_id, tabela, rotulo in (("tipo_nome", "tipo_id", "tipo_os", "Tipo"), ("problema_nome", "problema_id", "problema", "Problema")):
            nome = perfil.get(chave_nome)
            if not nome: continue
            alvo = oos.norm_desc(nome)
            achado = next((r[0] for r in c.execute(f"SELECT id, descricao FROM {tabela}") if oos.norm_desc(r[1]) == alvo), None)
            if achado is None:
                raise HTTPException(400, f"{rotulo} {nome!r} não existe no cadastro. Alguém renomeou ou removeu — escolha o novo antes de gerar.")
            resolvido[chave_id] = achado
        return resolvido

    def _nascidas(c, lote) -> set:
        if not lote: return set()
        return {eqp.chave(r[0]) for r in c.execute("SELECT placa FROM operacao_passo WHERE lote=? AND acao='criado' AND placa IS NOT NULL", (lote,))}

    def _esperado(item: dict, placas: list) -> tuple:
        """(elegíveis, quantas placas o item ocupa) -- a mesma conta de `alocar_itens_por_placa`."""
        eleg = [i for i, p in enumerate(placas) if not p.sem_bloqueio] if "BLOQUEIO" in item["descricao"].upper() else list(range(len(placas)))
        return eleg, min(item["quantidade"], len(eleg))

    def _aplicar_manual(itens_operacional: list, placas: list, alocacao: list, manual) -> list:
        """A etapa "Itens por placa": o que o operador marcou vale no lugar da distribuição padrão. A conta tem de bater."""
        if not manual: return alocacao
        nova = [[] for _ in placas]
        for idx, item in enumerate(itens_operacional):
            if item.get("nas_duas"):
                for i in range(len(placas)): nova[i].append({**item, "quantidade": 1})
                continue
            eleg, n = _esperado(item, placas)
            if str(idx) in manual:
                try: marcadas = sorted({int(x) for x in manual[str(idx)]})
                except (TypeError, ValueError): raise HTTPException(422, "Marcação de itens por placa inválida.")
                if any(i < 0 or i >= len(placas) for i in marcadas): raise HTTPException(422, "Marcação de itens por placa aponta para placa que não existe.")
                if len(marcadas) != n:
                    raise HTTPException(422, f"{item['descricao']}: o termo dá {n} e há {len(marcadas)} placa(s) marcada(s). Ajuste os itens por placa até a conta bater.")
            else: marcadas = eleg[:n]
            for i in marcadas: nova[i].append({**item, "quantidade": 1})
        return nova

    async def _preparar(c, body, manual=None):
        """Tudo que a montagem precisa. Não escreve. (Cópia do `_preparar` do FPSL atual; a leitura da WESO virou leitura da base interna.)"""
        if body.perfil not in cfg.PERFIS: raise HTTPException(400, f"Tipo de operação desconhecido: {body.perfil}")
        perfil = cfg.PERFIS[body.perfil]
        if perfil.get("venda"):
            cli = _cliente_por_id(c, body.cliente_id)
            return {"perfil": perfil, "alocacao": [], "itens_financeiro": [], "itens_operacional": [], "resolvidos": [], "ctx": {"seriais": {}, "recipientes": {}, "dados": {}, "falhas": []},
                    "avisos": [], "pendentes": [], "descartados": [], "ocultados": [], "cabecalho": _resolver_cabecalho(c, perfil), "cliente_nome": (cli or {}).get("nome") or ""}
        if not body.placas: raise HTTPException(400, "Nenhuma placa foi informada.")
        _globais = lambda textos: [oos.aviso(t) for t in textos]
        body.placas, _dedup = oos.dedup_placas(body.placas)
        avisos = _globais(_dedup)
        resolvidos, pendentes, descartados, ocultados = await oos.resolver_vinculos(body.itens, perfil_chave=body.perfil)
        itens_operacional, itens_financeiro = oos.separar_itens(perfil, resolvidos)
        alocacao, avisos_aloc = oos.alocar_itens_por_placa(itens_operacional, body.placas)
        if manual: alocacao = _aplicar_manual(itens_operacional, body.placas, alocacao, manual)
        else: avisos.extend(_globais(avisos_aloc))
        if descartados: avisos.append(oos.aviso("Itens marcados NÃO CONTRATADO ou NÃO POSSUI no termo, fora da OS: " + "; ".join(descartados)))
        do_cliente = [i["descricao"] for i in resolvidos if i.get("aquisicao_do_cliente")]
        if do_cliente: avisos.append(oos.aviso("Aquisição do cliente (já é dele, não devolve e não é cobrado): " + "; ".join(do_cliente) + ". Vai na financeira com valor zero."))
        if ocultados:
            avisos.append(oos.aviso("Itens com vínculo marcado OCULTO, fora das DUAS OS: " + "; ".join(ocultados) + " — se algum deles tem valor no termo, a cobrança não vai sair."))
        # a leitura de equipamento: base interna (no FPSL atual, WESO pelo cache ou ao vivo)
        falhas: list = []; sufixo = perfil.get("placa_teste_sufixo")
        todas = [p.placa for p in body.placas] + [p.placa_entrada for p in body.placas if p.placa_entrada]
        if sufixo and not perfil.get("sem_termo"): todas += [eqp.placa_teste(p.placa, sufixo) for p in body.placas]
        seriais = await eqp.buscar_seriais(todas, falhas)
        dados, recipientes = {}, {}
        if perfil.get("sem_termo"):
            alvos = [p.placa for p in body.placas] + ([eqp.placa_teste(p.placa, sufixo) for p in body.placas] if sufixo else [])
            lidos = await eqp.dados_das_placas(alvos, falhas)
            for p in body.placas:
                ch = eqp.chave(p.placa)
                if lidos.get(ch): dados[ch] = lidos[ch]
                if sufixo and lidos.get(eqp.chave_recipiente(p.placa, sufixo)): recipientes[ch] = lidos[eqp.chave_recipiente(p.placa, sufixo)]
        elif sufixo:
            for p in body.placas:
                pt = eqp.placa_teste(p.placa, sufixo); serie = eqp.serie_de(seriais, pt)
                recipientes[eqp.chave(p.placa)] = {"descricao": eqp.descricao_da_placa(pt), "modelo": eqp.modelo_da_placa(pt), "serie": None if serie == eqp.MARCADOR_NAO_LOCALIZADO else serie}
        dados = await eqp.completar_do_vivo(todas, dados, falhas)
        ctx = {"seriais": seriais, "dados": dados, "recipientes": recipientes, "falhas": falhas}
        ctx["recipientes"], avisos_rec = oos.conferir_recipientes(body, perfil, ctx["recipientes"])
        avisos.extend(avisos_rec)
        avisos.extend(_globais(oos.aviso_cobranca_sem_motivo(body, perfil, resolvidos)))
        cabecalho = _resolver_cabecalho(c, perfil) if (perfil.get("tipo_nome") or perfil.get("problema_nome")) else {}
        if any(oos._sem_acento(i.get("descricao") or "") in cfg.ITENS_COM_ID_FIXO for i in resolvidos):
            vivos = [{"id": r[0]} for r in c.execute("SELECT harmonit_id FROM produto WHERE harmonit_id IS NOT NULL AND upper(nome) LIKE '%MIGRA%'")]
            recado = cfg.conferir_taxa_de_migracao(vivos)
            if recado: avisos.append(oos.aviso(recado.replace("catálogo do Harmonit", "catálogo de itens")))
        return {"perfil": perfil, "alocacao": alocacao, "itens_financeiro": itens_financeiro, "itens_operacional": itens_operacional, "resolvidos": resolvidos,
                "ctx": ctx, "avisos": avisos, "pendentes": pendentes, "descartados": descartados, "ocultados": ocultados, "cabecalho": cabecalho}

    def _montar_tudo(body, pre) -> list:
        """A montagem, idêntica na prévia e na gravação. (Cópia do `_montar_tudo` do FPSL atual.)"""
        operacoes = oos.montar(body, pre["perfil"], pre["alocacao"], pre["itens_financeiro"], pre["resolvidos"], pre["ctx"]["seriais"], pre["ctx"]["recipientes"],
                               pre["ctx"]["dados"], pre.get("cliente_nome", ""))
        for op in operacoes:
            if op.get("eh_financeira"): continue
            if pre["cabecalho"].get("tipo_id"): op["tipo_id"] = pre["cabecalho"]["tipo_id"]
            if pre["cabecalho"].get("problema_id"): op["problema_id"] = pre["cabecalho"]["problema_id"]
            if body.problema_id and pre["perfil"].get("sem_termo"): op["problema_id"] = body.problema_id
        operacoes = retirada.aplicar(operacoes)
        return oos.aplicar_previsao_da_rescisao(operacoes, pre["resolvidos"])

    def _estado_das_placas(c, body, ctx) -> list:
        nascidas = _nascidas(c, body.lote); saida = []
        for p in body.placas:
            d = ctx["dados"].get(eqp.chave(p.placa)) or {}
            modelo = d.get("modelo") or eqp.modelo_da_placa(p.placa)
            linha = {"placa": p.placa, "veiculo": p.veiculo, "modelo_na_weso": modelo, "modelo_escolhido": p.modelo_escolhido, "precisa_escolher": False, "motivo": None, "recado": None}
            if not modelo:
                motivo = oos.motivo_sem_equipamento(p.placa, nascidas, bool(ctx["falhas"]))
                linha.update(motivo=motivo, recado=oos.RECADO_SEM_EQUIPAMENTO[motivo], precisa_escolher=not p.modelo_escolhido)
            saida.append(linha)
        return saida

    def _ja_gerado(c, body, perfil):
        """As OS que ESTE termo já gerou noutra rodada e que ainda existem (não excluídas)."""
        termo = (body.termo or "").strip()
        if perfil.get("sem_termo") or not termo.isdigit(): return None
        ex = _linhas(c.execute("""SELECT o.numero, o.solicitado_em AS quando, o.solicitado_por AS usuario, o.placa, tp.descricao AS perfil FROM os o LEFT JOIN tipo_os tp ON tp.id=o.tipo_id
                                  WHERE o.termo=? AND o.status_codigo<>18 AND coalesce(o.lote,'')<>coalesce(?,'') ORDER BY o.numero""", (int(termo), body.lote)))
        if not ex: return None
        return {"termo": termo, "existentes": [dict(e, os_id=e["numero"], conferida=True) for e in ex], "apagadas": 0, "nao_conferidas": 0, "trava": True}

    def _nomear(c, operacoes: list) -> list:
        """Para a tela: cada material e cada cabeçalho com o código e o nome da base de itens."""
        for op in operacoes:
            for m in op.get("materiais") or []:
                pr = _produto(c, m.get("harmonit_id"), m.get("descricao") or "")
                m["codigo"] = pr["codigo"]; m["descricao"] = m.get("descricao") or pr["descricao"]
            op["tipo"] = ordem._nome(c, "tipo_os", op.get("tipo_id")); op["problema"] = ordem._nome(c, "problema", op.get("problema_id"))
            op["situacao"] = ordem._nome(c, "situacao_os", op.get("situacao_id"))
        return operacoes

    @router.post("/alocacao")
    async def alocacao(corpo: dict, c=Depends(con), _=Depends(autenticado)):
        """A etapa "Itens por placa": a distribuição que a quantidade do termo dá, para o operador conferir e ajustar. Não escreve."""
        body, manual = _pedido(corpo)
        pre = await _preparar(c, body)
        if pre["perfil"].get("venda"): return {"placas": [], "itens": [], "fora": [], "pendentes": []}
        itens = []
        for idx, item in enumerate(pre["itens_operacional"]):
            eleg, n = _esperado(item, body.placas)
            itens.append({"indice": idx, "descricao": item["descricao"], "quantidade_do_termo": item["quantidade"], "esperado": len(body.placas) if item.get("nas_duas") else n,
                          "todas": bool(item.get("nas_duas")), "comodato": bool(item.get("comodato")), "valor_unitario": item.get("valor_unitario") or 0,
                          "elegiveis": eleg, "marcadas": list(range(len(body.placas))) if item.get("nas_duas") else eleg[:n]})
        fora = [{"descricao": i["descricao"], "quantidade": i["quantidade"], "valor_unitario": i.get("valor_unitario") or 0, "destino": "financeira"} for i in pre["itens_financeiro"]]
        fora += [{"descricao": d, "quantidade": None, "valor_unitario": None, "destino": "nao_contratado"} for d in pre["descartados"]]
        fora += [{"descricao": d, "quantidade": None, "valor_unitario": None, "destino": "oculto"} for d in pre["ocultados"]]
        return {"placas": [{"placa": p.placa, "veiculo": p.veiculo, "sem_bloqueio": p.sem_bloqueio} for p in body.placas], "itens": itens, "fora": fora, "pendentes": pre["pendentes"]}

    @router.post("/os/previa")
    async def previa_os(corpo: dict, c=Depends(con), _=Depends(autenticado)):
        """O que SERÁ gravado. Não escreve nada."""
        body, manual = _pedido(corpo)
        pre = await _preparar(c, body, manual)
        estado = [] if pre["perfil"].get("venda") else _estado_das_placas(c, body, pre["ctx"])
        operacoes = _nomear(c, _montar_tudo(body, pre))
        recusa = cfg.recusa_de_servico(body.perfil, body.produto_servico_id)
        if recusa: recusa = recusa.replace("o Harmonit recusa a OS operacional", "a OS operacional não nasce")
        return {"perfil": body.perfil, "label": pre["perfil"]["label"], "operacoes": operacoes, "placas": estado,
                "avisos": ([recusa] if recusa else []) + pre["avisos"], "pendentes": pre["pendentes"], "descartados": pre["descartados"], "ocultados": pre["ocultados"],
                "falhas_de_leitura": pre["ctx"]["falhas"],
                "solucao_tecnica_preview": oos.formatar_solucao_tecnica(oos.contexto_da_os(body.solucao_tecnica, pre["resolvidos"]), body.observacao, ""),
                "pode_gerar": not pre["pendentes"] and not recusa, "ja_gerado": _ja_gerado(c, body, pre["perfil"])}

    def _criar_uma(c, op: dict, solucao: str, body, autor: str, numero_na_descricao: bool) -> dict:
        """Cria UMA OS interna a partir da operação montada: cabeçalho, materiais e técnico. Erro vira campo do resultado."""
        cli = _cliente_por_id(c, op["cliente_id"])
        if not cli: return {"placa": op.get("placa"), "rotulo": op.get("rotulo"), "ok": False, "erro": f"Cliente {op['cliente_id']} não está no cadastro interno."}
        cab = _produto(c, op["produto_servico_id"])
        k = nucleo.chave_placa(op.get("placa"))
        v = c.execute("SELECT id FROM cliente_veiculo WHERE cliente_chave=? AND ident=? AND situacao='ATIVO'", (cli["doc"], k)).fetchone() if k else None
        termo = int(body.termo) if (body.termo or "").strip().isdigit() else None
        dados = {"tipo_id": op.get("tipo_id"), "problema_id": op["problema_id"], "prioridade_id": op["prioridade_id"], "situacao_id": op["situacao_id"],
                 "produto_codigo": cab["codigo"], "produto_descricao": cab["descricao"], "descricao": op["descricao"], "solucao": solucao,
                 "cliente_chave": cli["doc"], "cliente_codigo": cli["codigo"], "cliente_nome": cli["nome"], "cliente_telefone": cli["telefone"],
                 "cep": cli["cep"], "cidade": cli["cidade"], "uf": cli["uf"], "endereco": cli["endereco"], "numero_end": cli["numero"], "bairro": cli["bairro"],
                 "contato_celular": cli["telefone"], "contato_email": cli["email"], "veiculo_id": v[0] if v else None,
                 "placa": None if op.get("eh_financeira") else op.get("placa"), "veiculo": None if op.get("eh_financeira") else op.get("veiculo")}
        c.execute("SAVEPOINT uma_os")
        try:
            n = ordem.criar(c, dados, autor, origem="termo" if termo else "operacao", termo=termo, lote=body.lote)
            if numero_na_descricao:
                op["descricao"] = f"{op['descricao']} | O.S: {n}"
                c.execute("UPDATE os SET descricao=? WHERE numero=?", (op["descricao"], n))
            if op.get("data_previsao"):
                try:
                    t = datetime.fromisoformat(str(op["data_previsao"]))
                    if t.tzinfo is None: t = t.replace(tzinfo=FUSO)
                    c.execute("UPDATE os SET previsao_entrega=? WHERE numero=?", (t.isoformat(timespec="seconds"), n))
                except ValueError: pass
            for mat in op["materiais"]:
                pr = _produto(c, mat["harmonit_id"], mat.get("descricao") or "")
                ordem.por_item(c, n, {"codigo": pr["codigo"], "descricao": pr["descricao"], "tipo": pr["tipo"], "unidade": pr["unidade"], "quantidade": mat.get("quantidade", 1),
                                      "valor_cent": round(float(mat["valor_unitario"] or 0) * 100), "cobrar": mat["cobrar"], "comodato": mat["comodato"]}, autor, origem="termo", termo=termo)
            tecnico = None
            if op.get("tecnico_id"):
                t = c.execute("SELECT nome FROM tecnico WHERE id=?", (op["tecnico_id"],)).fetchone()
                ordem.agendar_tecnico(c, n, {"tecnico_id": op["tecnico_id"], "nome": t[0] if t else f"técnico {op['tecnico_id']}"}, autor)
                tecnico = op["tecnico_id"]
            c.execute("RELEASE uma_os")
        except ValueError as e:
            c.execute("ROLLBACK TO uma_os"); c.execute("RELEASE uma_os")
            return {"placa": op.get("placa"), "rotulo": op.get("rotulo"), "ok": False, "erro": str(e)}
        return {"placa": op.get("placa"), "rotulo": op.get("rotulo"), "os_id": n, "numero_ordem": n, "ok": True, "materiais_ok": [m.get("descricao") for m in op["materiais"]],
                "materiais_erro": [], "tecnico": tecnico}

    @router.post("/os/gerar")
    async def gerar_os(corpo: dict, c=Depends(con), autor=Depends(autenticado)):
        """Grava as OS na base interna. ESCREVE. (As travas são as do `/os/gerar` do FPSL atual.)"""
        body, manual = _pedido(corpo)
        if not body.confirmar: raise HTTPException(400, "A geração exige confirmação explícita. Use a prévia para conferir e mande `confirmar` quando for gravar.")
        if body.lote:
            if body.lote in _gerando: raise HTTPException(409, "Esta rodada já está gerando as OS. Aguarde o resultado — enviar de novo duplicaria.")
            ja = c.execute("SELECT count(*) FROM os WHERE lote=?", (body.lote,)).fetchone()[0]
            if ja: raise HTTPException(409, f"Esta rodada já gerou {ja} OS — gerar de novo duplicaria. Para gerar outra vez, comece uma rodada nova.")
        pre = await _preparar(c, body, manual)
        recusa = cfg.recusa_de_servico(body.perfil, body.produto_servico_id)
        if recusa: raise HTTPException(422, recusa.replace("o Harmonit recusa a OS operacional", "a OS operacional não nasce"))
        if pre["pendentes"]: raise HTTPException(422, "Há itens do termo sem vínculo no catálogo de itens — a OS sairia sem eles, e ninguém veria: " + "; ".join(pre["pendentes"]))
        dup = _ja_gerado(c, body, pre["perfil"])
        if dup and dup["trava"] and not body.confirmar_duplicado:
            raise HTTPException(409, f"O termo {dup['termo']} já gerou {len(dup['existentes'])} OS que ainda existem ({', '.join(str(e['numero']) for e in dup['existentes'])}). Para gerar de novo, confirme na prévia.")
        if body.so_operacionais and not (dup and dup["trava"]):
            raise HTTPException(422, "\"Gerar só as operacionais\" vale apenas para termo que já gerou OS antes -- num termo novo a financeira ficaria de fora.")
        if body.lote: _gerando.add(body.lote)
        try:
            operacoes = _montar_tudo(body, pre)
            contexto_base = oos.contexto_da_os(body.solucao_tecnica, pre["resolvidos"])
            numero_na_desc = bool(pre["perfil"].get("numero_na_descricao"))
            operacionais = [o for o in operacoes if not o.get("eh_financeira")]
            financeiras = [] if body.so_operacionais else [o for o in operacoes if o.get("eh_financeira")]
            criadas, numeros = [], []
            for op in operacionais:
                r = _criar_uma(c, op, oos.formatar_solucao_tecnica(contexto_base, body.observacao, ""), body, autor, numero_na_desc)
                criadas.append(r)
                if r.get("ok"): numeros.append(str(r["numero_ordem"]))
            for fin in financeiras:
                nums = ", ".join(f"nº {n}" for n in numeros) or "(nenhuma)"
                agora = datetime.now(FUSO).strftime("%d/%m/%Y %H:%M")
                criadas.append(_criar_uma(c, fin, f"[{agora}] {len(numeros)} OS de instalação/serviço geradas neste termo: {nums}", body, autor, False))
            for r in criadas:
                r["semaforo"] = "vermelho" if not r.get("ok") else "verde"
                _passo(c, body.lote, 5, "criado" if r.get("ok") else "falhou", placa=r.get("placa"), descricao=r.get("rotulo"), os_numero=r.get("os_id"), erro=r.get("erro"))
            # o termo entra no inventário do cliente junto com as OS (nunca derruba a geração: o que não deu volta em `motivo`)
            inv = aplicar_no_inventario(c, body, pre, autor) if any(r.get("ok") for r in criadas) else {"aplicado": False, "motivo": "Nenhuma OS foi gravada: o inventário não foi alterado.", "pendencias": []}
            _passo(c, body.lote, 5, "inventario_aplicado" if inv["aplicado"] else "inventario_nao_alterado", descricao=(inv.get("motivo") or f"termo {inv.get('termo')}")[:200])
            if body.lote:
                c.execute("UPDATE operacao_lote SET encerrado_em=?, cliente_id=?, pedido_json=? WHERE lote=?", (nucleo.agora(), body.cliente_id, json.dumps(corpo, ensure_ascii=False, default=str), body.lote))
            c.commit()
            return {"criadas": criadas, "avisos": pre["avisos"], "pendencias": [], "falhas_de_leitura": pre["ctx"]["falhas"], "total": len(criadas),
                    "com_erro": sum(1 for r in criadas if not r.get("ok")), "com_incompleto": 0, "tipos_com_falha": [], "inventario": inv}
        finally:
            _gerando.discard(body.lote)

    return router
