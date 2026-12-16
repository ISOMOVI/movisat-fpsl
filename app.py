"""Serviço do FPSL interno (novo). Só escuta em 127.0.0.1; quem fala com ele é o MoviZap, pela ponte.

Toda rota (menos /api/saude) exige a chave em `X-Interno-Key`. Quem age vem em `X-Ponte-Usuario`.
🚨 Não importa nem escreve em nada do FPSL atual.
"""
import hashlib, hmac, json, os, tempfile
from urllib.parse import unquote
from fastapi import FastAPI, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from fpsl_interno import nucleo, checklist, ordem, dominios, bases
from fpsl_interno import base_cliente as regra_da_base   # o nome `base_cliente` já é de uma rota deste arquivo
from fpsl_interno.operacoes import rotas as rotas_operacoes

RAIZ = os.path.dirname(os.path.abspath(__file__))
DADOS = os.environ.get("FPSL_INTERNO_DADOS", os.path.join(RAIZ, "dados"))
BANCO = os.path.join(DADOS, "fpsl_interno.db")
PASTA_TERMOS = os.path.join(DADOS, "termos")
PASTA_CHECKLIST = os.path.join(DADOS, "checklist")
PASTA_ANEXOS = os.path.join(DADOS, "anexos_os")
OS_CURTA = "select o.numero as id, o.numero, o.termo, tp.descricao as tipo, st.descricao as status, o.placa as ident from os o left join tipo_os tp on tp.id=o.tipo_id left join status_os st on st.codigo=o.status_codigo"
ARQ_CHAVE = os.environ.get("FPSL_INTERNO_CHAVE_ARQ", os.path.join(RAIZ, ".chave"))
for _p in (DADOS, PASTA_TERMOS, PASTA_CHECKLIST, PASTA_ANEXOS): os.makedirs(_p, mode=0o700, exist_ok=True)


def _chave() -> str:
    with open(ARQ_CHAVE, encoding="utf-8") as f: return f.read().strip()


def con():
    c = nucleo.abrir(BANCO)
    try: yield c
    finally: c.close()


def autenticado(x_interno_key: str = Header(default=""), x_ponte_usuario: str = Header(default="")) -> str:
    if not x_interno_key or not hmac.compare_digest(x_interno_key, _chave()):
        raise HTTPException(401, "Chave ausente ou inválida.")
    return "movizap:" + (unquote(x_ponte_usuario)[:80] or "?")


app = FastAPI(title="FPSL interno", docs_url=None, redoc_url=None, openapi_url=None)
_c = nucleo.abrir(BANCO); checklist.preparar(_c); dominios.preparar(_c); ordem.preparar(_c); bases.preparar(_c); rotas_operacoes.preparar(_c, BANCO, PASTA_TERMOS); _c.close()
app.include_router(rotas_operacoes.montar_router(con, autenticado))


def linhas(cur) -> list:
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


@app.get("/api/saude")
def saude():
    c = nucleo.abrir(BANCO)
    try: return {"ok": True, "termos": c.execute("select count(*) from termo").fetchone()[0], "veiculos": c.execute("select count(*) from cliente_veiculo").fetchone()[0]}
    finally: c.close()


@app.get("/api/resumo")
def resumo(c=Depends(con), _=Depends(autenticado)):
    um = lambda s: c.execute(s).fetchone()[0]
    return {"clientes": um("select count(*) from cliente"), "clientes_sem_documento": um("select count(*) from cliente where doc is null"),
            "veiculos_ativos": um("select count(*) from cliente_veiculo where situacao='ATIVO'"),
            "veiculos_provisorios": um("select count(*) from cliente_veiculo where situacao='ATIVO' and ident_tipo='provisorio'"),
            "com_rastreador": um("select count(*) from equipamento_instalado e join cliente_veiculo v on v.id=e.veiculo_id where v.situacao='ATIVO' and e.rastreador_serie is not null"),
            "com_chip": um("select count(*) from equipamento_instalado e join cliente_veiculo v on v.id=e.veiculo_id where v.situacao='ATIVO' and e.chip_iccid is not null"),
            "com_inventario": um("select count(distinct veiculo_id) from inventario where situacao='VIGENTE'"),
            "termos": um("select count(*) from termo"), "pendencias": um("select count(*) from pendencia where resolvida_em is null"),
            "checklists": um("select count(*) from checklist_resposta")}


@app.get("/api/veiculos")
def veiculos(q: str = "", situacao: str = "ATIVO", limite: int = Query(100, le=500), c=Depends(con), _=Depends(autenticado)):
    filtro, args = ["1=1"], []
    if situacao in ("ATIVO", "ENCERRADO"): filtro.append("v.situacao=?"); args.append(situacao)
    if q.strip():
        t = "%" + q.strip().upper() + "%"; k = "%" + nucleo.chave_placa(q) + "%"
        filtro.append("(v.ident like ? or upper(coalesce(c.razao,'')) like ? or upper(coalesce(c.fantasia,'')) like ? or v.cliente_chave like ? or coalesce(e.rastreador_serie,'') like ? or coalesce(e.chip_iccid,'') like ? or coalesce(e.chip_numero,'') like ?)")
        args += [k if k != "%%" else t, t, t, t, t, t, t]
    base = f"from cliente_veiculo v left join cliente c on c.chave=v.cliente_chave left join equipamento_instalado e on e.veiculo_id=v.id where {' and '.join(filtro)}"
    total = c.execute("select count(*) " + base, args).fetchone()[0]
    itens = linhas(c.execute("select v.id, v.ident, v.ident_tipo, v.descricao, v.situacao, v.pre_existente, v.cliente_chave, c.razao, c.fantasia, e.rastreador_serie, e.rastreador_modelo, e.chip_numero, e.chip_operadora, e.chip_iccid, "
                             "(select count(*) from inventario i where i.veiculo_id=v.id and i.situacao='VIGENTE') as itens " + base + " order by c.razao, v.ident limit ?", args + [limite]))
    return {"total": total, "mostrando": len(itens), "itens": itens}


@app.get("/api/veiculo/{vid}")
def veiculo(vid: int, c=Depends(con), _=Depends(autenticado)):
    v = linhas(c.execute("select v.*, c.razao, c.fantasia, c.doc from cliente_veiculo v left join cliente c on c.chave=v.cliente_chave where v.id=?", (vid,)))
    if not v: raise HTTPException(404, "Veículo não existe.")
    return {"veiculo": v[0],
            "equipamento": (linhas(c.execute("select * from equipamento_instalado where veiculo_id=?", (vid,))) or [None])[0],
            "inventario": linhas(c.execute("select id, item, natureza, valor_mensal_cent, valor_anterior_cent, termo_entrada, termo_saida, situacao from inventario where veiculo_id=? order by situacao desc, natureza, item", (vid,))),
            "movimentos": linhas(c.execute("select m.termo, m.acao, t.tipo from movimento m join termo t on t.numero=m.termo where m.veiculo_id=? order by m.termo", (vid,))),
            "os": linhas(c.execute(OS_CURTA + " where o.veiculo_id=? order by o.numero", (vid,))),
            "checklists": linhas(c.execute("select id, numero_os, tecnico, enviado_em, estado from checklist_resposta where veiculo_id=? order by id desc", (vid,))),
            "eventos": linhas(c.execute("select quando, autor, tipo, termo, de, para, texto from evento where veiculo_id=? order by id desc limit 50", (vid,)))}


class Placa(BaseModel):
    placa: str


@app.post("/api/veiculo/{vid}/placa")
def definir_placa(vid: int, corpo: Placa, c=Depends(con), autor=Depends(autenticado)):
    try: nucleo.definir_placa(c, vid, corpo.placa, autor)
    except ValueError as e: raise HTTPException(422, str(e))
    c.commit(); return {"ok": True}


class Reajuste(BaseModel):
    item: str
    valor_cent: int
    motivo: str


@app.post("/api/veiculo/{vid}/reajuste")
def reajuste(vid: int, corpo: Reajuste, c=Depends(con), autor=Depends(autenticado)):
    try: nucleo.reajustar(c, vid, corpo.item, corpo.valor_cent, autor, corpo.motivo)
    except ValueError as e: raise HTTPException(422, str(e))
    c.commit(); return {"ok": True}


@app.get("/api/termos")
def termos(limite: int = Query(100, le=500), c=Depends(con), _=Depends(autenticado)):
    return {"itens": linhas(c.execute("select t.numero, t.tipo, t.cliente_chave, t.cliente_nome, (select count(*) from movimento m where m.termo=t.numero) as veiculos, "
                                      "(select count(*) from pendencia p where p.termo=t.numero and p.resolvida_em is null) as pendencias, (select max(quando) from evento e where e.termo=t.numero) as aplicado_em, "
                                      "(select autor from evento e where e.termo=t.numero and e.tipo='TERMO_APLICADO' limit 1) as por from termo t order by t.numero desc limit ?", (limite,)))}


@app.post("/api/termo/ler")
def ler_termo(arquivo: UploadFile = File(...), numero: str = Form(default=""), c=Depends(con), _=Depends(autenticado)):
    """Lê o PDF e devolve a PRÉVIA da amarração. Não aplica nada."""
    from fpsl_interno import leitor
    dados = arquivo.file.read()
    if not dados.startswith(b"%PDF"): raise HTTPException(422, "O arquivo não é um PDF.")
    if len(dados) > 30 * 1024 * 1024: raise HTTPException(422, "PDF acima de 30 MB.")
    sha = hashlib.sha256(dados).hexdigest()
    caminho = os.path.join(PASTA_TERMOS, sha + ".pdf")
    with open(caminho, "wb") as f: f.write(dados)
    try:
        n = int(numero) if numero.strip() else leitor.numero_no_pdf(caminho)
        if not n: raise HTTPException(422, "Não achei o número do termo no documento. Informe o número.")
        T, L = leitor.extrair(caminho, n)
    except HTTPException: raise
    except Exception as e:
        raise HTTPException(422, f"Não consegui ler este termo ({type(e).__name__}). O layout pode ser antigo.")
    if not T.get("classe"): raise HTTPException(422, "Não reconheci o tipo deste termo.")
    with open(os.path.join(PASTA_TERMOS, sha + ".json"), "w", encoding="utf-8") as f:
        json.dump({"termo": T, "linhas": L, "arquivo": arquivo.filename}, f, ensure_ascii=False)
    p = nucleo.previa(T, L)
    p["token"] = sha
    p["ja_aplicado"] = bool(c.execute("select 1 from termo where numero=?", (n,)).fetchone())
    return p


class Aplicar(BaseModel):
    token: str
    amarracao: dict = {}


@app.post("/api/termo/aplicar")
def aplicar_termo(corpo: Aplicar, c=Depends(con), autor=Depends(autenticado)):
    if not corpo.token.isalnum(): raise HTTPException(422, "Token inválido.")
    arq = os.path.join(PASTA_TERMOS, corpo.token + ".json")
    if not os.path.exists(arq): raise HTTPException(404, "Leia o termo de novo: a leitura não foi encontrada.")
    d = json.load(open(arq, encoding="utf-8"))
    p = nucleo.previa(d["termo"], d["linhas"])
    faltam = [i["item"] for i in p["itens"] if i["precisa_escolher"] and not corpo.amarracao.get(str(i["seq"]))]
    if faltam: raise HTTPException(422, "Falta dizer em qual veículo vai: " + "; ".join(faltam))
    r = nucleo.aplicar_termo(c, d["termo"], d["linhas"], autor, corpo.amarracao)
    n = int(d["termo"]["termo"])
    criadas = []                                        # as OS nascem na guia "Gerar do termo" (a Operações), não aqui
    c.commit()
    return {"resultado": r, "termo": n, "veiculos": c.execute("select count(*) from movimento where termo=?", (n,)).fetchone()[0],
            "inventario": c.execute("select count(*) from inventario where termo_entrada=?", (n,)).fetchone()[0],
            "variavel": c.execute("select count(*) from variavel where termo=?", (n,)).fetchone()[0],
            "os": c.execute("select count(*) from os where termo=?", (n,)).fetchone()[0], "os_numeros": criadas,
            "pendencias": c.execute("select count(*) from pendencia where termo=? and resolvida_em is null", (n,)).fetchone()[0]}


@app.get("/api/termo/{numero}")
def termo(numero: int, c=Depends(con), _=Depends(autenticado)):
    t = linhas(c.execute("select numero, tipo, cliente_chave, cliente_nome, como_achou_cliente from termo where numero=?", (numero,)))
    if not t: raise HTTPException(404, "Termo não aplicado.")
    return {"termo": t[0],
            "linhas": [dict(json.loads(b), destino=d, natureza=nat) for b, d, nat in c.execute("select bruto_json, destino, natureza from termo_linha where termo=? order by seq", (numero,))],
            "movimentos": linhas(c.execute("select m.acao, v.id as veiculo_id, v.ident, v.situacao from movimento m join cliente_veiculo v on v.id=m.veiculo_id where m.termo=? order by m.seq", (numero,))),
            "variavel": linhas(c.execute("select item, quantidade, valor_total_cent, isento from variavel where termo=?", (numero,))),
            "os": linhas(c.execute(OS_CURTA + " where o.termo=? order by o.numero", (numero,)))}


@app.get("/api/pendencias")
def pendencias(tipo: str | None = None, c=Depends(con), _=Depends(autenticado)):
    """As pendências em aberto. 15/12: cada uma tem TIPO (`divergencia` × `limite_do_cruzamento`); `?tipo=` filtra e
    `por_tipo` conta as duas, para a tela separar sem esconder nenhuma."""
    if tipo is not None and tipo not in regra_da_base.TIPOS:
        raise HTTPException(422, "Tipo de pendência desconhecido.")
    filtro, args = ((" and p.tipo=?", (tipo,)) if tipo else ("", ()))
    por_tipo = {t: 0 for t in regra_da_base.TIPOS}
    por_tipo.update(dict(c.execute("select tipo, count(*) from pendencia where resolvida_em is null group by tipo").fetchall()))
    return {"itens": linhas(c.execute("select p.id, p.termo, p.seq, p.motivo, p.tipo, t.cliente_nome from pendencia p left join termo t on t.numero=p.termo "
                                      "where p.resolvida_em is null" + filtro + " order by p.id desc limit 300", args)),
            "por_tipo": por_tipo}


@app.post("/api/pendencia/{pid}/resolver")
def resolver(pid: int, c=Depends(con), autor=Depends(autenticado)):
    nucleo.resolver_pendencia(c, pid, autor); c.commit(); return {"ok": True}


# ---------------- checklist do técnico ----------------
@app.get("/api/checklist/modelo/{slug}")
def checklist_modelo(slug: str, todos: int = 0, c=Depends(con), _=Depends(autenticado)):
    try: return dict(checklist.modelo(c, slug, so_ativo=not todos), etapas=checklist.ETAPAS, tipos_de_resposta=checklist.TIPOS_DE_RESPOSTA)
    except ValueError as e: raise HTTPException(404, str(e))


@app.post("/api/checklist/resposta")
async def checklist_enviar(valores: str = Form(...), veiculo_id: str = Form(default=""), numero_os: str = Form(default=""), tecnico: str = Form(...), modelo: str = Form(default=""),
                           iniciado_em: str = Form(default=""), latitude: str = Form(default=""), longitude: str = Form(default=""),
                           arquivos: list[UploadFile] = File(default=[]), c=Depends(con), autor=Depends(autenticado)):
    """Os arquivos chegam com o nome `campo__nomeoriginal` (ex.: `foto_fiacao__IMG_1.jpg`)."""
    try: vals = json.loads(valores)
    except ValueError: raise HTTPException(422, "valores não é JSON.")
    arqs = {}
    for a in arquivos:
        campo, _, nome = (a.filename or "").partition("__")
        arqs.setdefault(campo, []).append((nome or campo, a.content_type or "", await a.read()))
    num = lambda s: float(s) if s.strip() else None
    try:
        rid = checklist.registrar(c, PASTA_CHECKLIST, (modelo.strip() or checklist.modelo_da_os(c, numero_os)), int(veiculo_id) if veiculo_id.strip() else None, numero_os, tecnico, vals, arqs, autor,
                                  iniciado_em or None, num(latitude), num(longitude))
    except ValueError as e:
        c.rollback(); raise HTTPException(422, str(e))
    c.commit(); return {"id": rid}


@app.get("/api/checklist/respostas")
def checklist_respostas(estado: str = "", c=Depends(con), _=Depends(autenticado)):
    f, a = ("where r.estado=?", [estado]) if estado else ("", [])
    return {"itens": linhas(c.execute("select r.id, r.numero_os, r.tecnico, r.enviado_em, r.estado, r.por, v.ident, cl.razao, (select count(*) from checklist_arquivo x where x.resposta_id=r.id and x.substituido_em is null) as arquivos "
                                      f"from checklist_resposta r left join cliente_veiculo v on v.id=r.veiculo_id left join cliente cl on cl.chave=v.cliente_chave {f} order by r.id desc limit 300", a))}


@app.get("/api/checklist/resposta/{rid}")
def checklist_resposta(rid: int, c=Depends(con), _=Depends(autenticado)):
    r = linhas(c.execute("select r.*, v.ident, cl.razao from checklist_resposta r left join cliente_veiculo v on v.id=r.veiculo_id left join cliente cl on cl.chave=v.cliente_chave where r.id=?", (rid,)))
    if not r: raise HTTPException(404, "Resposta não existe.")
    r = r[0]; r["valores"] = json.loads(r.pop("valores_json"))
    return {"resposta": r, "modelo": checklist.modelo(c, r["modelo"]),
            "arquivos": linhas(c.execute("select id, campo, nome, tipo, bytes from checklist_arquivo where resposta_id=? and substituido_em is null order by id", (rid,))),
            "versoes": c.execute("select count(*) from checklist_resposta_versao where resposta_id=?", (rid,)).fetchone()[0]}


@app.get("/api/checklist/arquivo/{aid}")
def checklist_arquivo(aid: int, c=Depends(con), _=Depends(autenticado)):
    r = c.execute("select caminho, tipo, nome from checklist_arquivo where id=?", (aid,)).fetchone()
    if not r or not os.path.realpath(r[0]).startswith(os.path.realpath(PASTA_CHECKLIST)) or not os.path.exists(r[0]): raise HTTPException(404, "Arquivo não existe.")
    return FileResponse(r[0], media_type=r[1] or "application/octet-stream", filename=r[2] or None)


class Estado(BaseModel):
    estado: str
    motivo: str = ""


@app.post("/api/checklist/resposta/{rid}/estado")
def checklist_estado(rid: int, corpo: Estado, c=Depends(con), autor=Depends(autenticado)):
    try: checklist.mudar_estado(c, rid, corpo.estado, autor, corpo.motivo)
    except ValueError as e: raise HTTPException(422, str(e))
    c.commit(); return {"ok": True}


# ---------------- inventário do cliente (é do CONTRATUAL) ----------------
@app.get("/api/cliente/{doc}/inventario")
def inventario_do_cliente(doc: str, c=Depends(con), _=Depends(autenticado)):
    """Os veículos do cliente, cada um com o equipamento instalado e os itens contratados. Chave: o documento."""
    chave = "".join(ch for ch in doc if ch.isalnum())
    cli = linhas(c.execute("select chave, doc, razao, fantasia from cliente where chave=?", (chave,)))
    # 15/12: o rastreador, o chip e a linha de contrato trazem o CÓDIGO do inventário (o do catálogo). Sem código = "a definir" na tela.
    vs = linhas(c.execute("select v.id, v.ident, v.ident_tipo, v.descricao, v.situacao, v.pre_existente, v.aberto_por, v.fechado_por, e.rastreador_serie, e.rastreador_modelo, e.perfil, "
                          "e.chip_numero, e.chip_operadora, e.chip_iccid, e.rastreador_codigo, pr.nome as rastreador_item, e.chip_codigo, pc.nome as chip_item, (e.veiculo_id is not null) as tem_equipamento "
                          "from cliente_veiculo v left join equipamento_instalado e on e.veiculo_id=v.id left join produto pr on pr.codigo=e.rastreador_codigo left join produto pc on pc.codigo=e.chip_codigo "
                          "where v.cliente_chave=? order by (v.situacao='ATIVO') desc, v.ident", (chave,)))
    for v in vs:
        v["itens"] = linhas(c.execute("select i.id, i.item, i.natureza, i.valor_mensal_cent, i.valor_anterior_cent, i.termo_entrada, i.termo_saida, i.situacao, i.codigo, p.nome as item_do_inventario "
                                      "from inventario i left join produto p on p.codigo=i.codigo where i.veiculo_id=? order by i.situacao desc, i.natureza, i.item", (v["id"],)))
        v["os"] = linhas(c.execute(OS_CURTA + " where o.veiculo_id=? order by o.numero desc limit 5", (v["id"],)))
    ativos = [v for v in vs if v["situacao"] == "ATIVO"]
    # 15/12: as pendências em aberto do cliente (o que não casou entre Termos, WESO, OS e Planilha Lei, e as dos termos dele)
    pend = linhas(c.execute("select p.id, p.termo, p.seq, p.motivo, p.tipo from pendencia p join termo t on t.numero=p.termo where t.cliente_chave=? and p.resolvida_em is null order by p.id", (chave,)))
    return {"cliente": cli[0] if cli else None, "veiculos": vs, "ativos": len(ativos), "pendencias": pend,
            "mensal_cent": sum(i["valor_mensal_cent"] or 0 for v in ativos for i in v["itens"] if i["natureza"] == "MENSAL" and i["situacao"] == "VIGENTE")}


# ---------------- ordem de serviço (versão 2: campos da raspagem, cadastros reais) ----------------
def _tentar(f, c):
    try: r = f()
    except ValueError as e:
        c.rollback(); raise HTTPException(422, str(e))
    c.commit(); return r


FILTROS_OS = ("abertura_de", "abertura_ate", "fechamento_de", "fechamento_ate", "cliente_codigo", "cliente", "contato", "numero", "tipo_id", "problema_id",
              "prioridade_id", "situacao_id", "status_codigo", "produto", "material", "tecnico", "status_tecnico", "agendamento_de", "agendamento_ate",
              "placa", "placa_oficina", "cidade", "uf", "termo")


def _filtros(pedido: Request) -> dict:
    return {k: pedido.query_params.get(k, "") for k in FILTROS_OS}


@app.get("/api/os")
def os_lista(pedido: Request, prazo: str = "", com_itens: int = 0, limite: int = Query(300, le=2000), c=Depends(con), _=Depends(autenticado)):
    return _tentar(lambda: ordem.listar(c, _filtros(pedido), prazo, limite, bool(com_itens)), c)


@app.get("/api/os/visao/{qual}")
def os_visao(qual: str, pedido: Request, c=Depends(con), _=Depends(autenticado)):
    return {"itens": _tentar(lambda: ordem.visao(c, qual, _filtros(pedido)), c)}


@app.get("/api/os/por-tecnico")
def os_por_tecnico(c=Depends(con), _=Depends(autenticado)):
    return {"itens": linhas(c.execute("""select t.nome as tecnico, count(distinct o.numero) as total, count(distinct case when o.status_codigo not in (4,18) then o.numero end) as abertas,
        count(distinct case when o.status_codigo=4 then o.numero end) as finalizadas, min(case when o.status_codigo not in (4,18) and t.finalizado=0 then t.data_inicial end) as proxima
        from os_tecnico t join os o on o.numero=t.os where t.removido_em is null and o.status_codigo<>18 group by 1 order by abertas desc, 1"""))}


@app.get("/api/os/{numero}")
def os_ficha(numero: int, c=Depends(con), _=Depends(autenticado)):
    try: f = ordem.ficha(c, numero)
    except ValueError as e: raise HTTPException(404, str(e))
    f["checklists"] = checklist.da_os(c, numero)              # os DADOS do checklist dentro da OS: valores por etapa, fotos e assinaturas
    f["checklist_link"] = checklist.link_da_os(c, numero)     # o link válido desta OS, se houver
    f["checklist_modelo"] = checklist.modelo_da_os(c, numero)  # o tipo de checklist que vale para esta OS (o operador pode trocar ao gerar o link)
    f["checklist_modelos"] = [{"slug": m["slug"], "titulo": m["titulo"]} for m in checklist.modelos(c) if m["ativo"]]
    return f


@app.post("/api/os")
def os_nova(corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"numero": _tentar(lambda: ordem.criar(c, corpo, autor), c)}


@app.post("/api/os/{numero}/salvar")
def os_salvar(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"alterados": _tentar(lambda: ordem.salvar(c, numero, corpo, autor), c)}


@app.post("/api/os/{numero}/finalizar")
def os_finalizar(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: ordem.finalizar(c, numero, autor, corpo.get("solucao")), c); return {"ok": True}


@app.post("/api/os/{numero}/reabrir")
def os_reabrir(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: ordem.reabrir(c, numero, corpo.get("motivo") or "", autor), c); return {"ok": True}


@app.post("/api/os/{numero}/excluir")
def os_excluir(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: ordem.excluir(c, numero, corpo.get("motivo") or "", autor), c); return {"ok": True}


@app.post("/api/os/{numero}/enviada")
def os_enviada(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    """Só REGISTRA que a OS foi enviada ao cliente (quem envia é o MoviZap, que tem o canal)."""
    _tentar(lambda: ordem.marcar_enviada(c, numero, autor, str(corpo.get("por_onde") or "")[:40], str(corpo.get("destino") or "")[:160]), c); return {"ok": True}


@app.post("/api/os/{numero}/item")
def os_item(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"id": _tentar(lambda: ordem.por_item(c, numero, corpo, autor), c)}


@app.post("/api/os/{numero}/item/{item_id}")
def os_item_editar(numero: int, item_id: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: ordem.editar_item(c, numero, item_id, corpo, autor), c); return {"ok": True}


@app.post("/api/os/{numero}/item/{item_id}/tirar")
def os_item_tirar(numero: int, item_id: int, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: ordem.tirar_item(c, numero, item_id, autor), c); return {"ok": True}


@app.post("/api/os/{numero}/tecnico")
def os_tecnico(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"id": _tentar(lambda: ordem.agendar_tecnico(c, numero, corpo, autor), c)}


@app.post("/api/os/{numero}/tecnico/{tid}/{gesto}")
def os_tecnico_gesto(numero: int, tid: int, gesto: str, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    gestos = {"reagendar": lambda: ordem.reagendar_tecnico(c, numero, tid, corpo, autor),
              "status": lambda: ordem.status_tecnico(c, numero, tid, int(corpo.get("status_codigo") or 0), autor),
              "finalizar": lambda: ordem.finalizar_tecnico(c, numero, tid, autor),
              "tirar": lambda: ordem.tirar_tecnico(c, numero, tid, autor)}
    if gesto not in gestos: raise HTTPException(404, "Gesto desconhecido.")
    _tentar(gestos[gesto], c); return {"ok": True}


@app.post("/api/os/{numero}/equipamento")
def os_equipamento(numero: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"id": _tentar(lambda: ordem.por_equipamento(c, numero, corpo, autor), c)}


@app.post("/api/os/{numero}/equipamento/{eid}/{gesto}")
def os_equipamento_gesto(numero: int, eid: int, gesto: str, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    gestos = {"instalar": lambda: ordem.instalar_equipamento(c, numero, eid, autor),
              "trocar": lambda: ordem.trocar_equipamento(c, numero, eid, str(corpo.get("id_aparelho") or ""), autor),
              "desinstalar": lambda: ordem.desinstalar_equipamento(c, numero, eid, autor)}
    if gesto not in gestos: raise HTTPException(404, "Gesto desconhecido.")
    _tentar(gestos[gesto], c); return {"ok": True}


@app.post("/api/os/{numero}/anexo")
async def os_anexo(numero: int, tipo: str = Form(...), arquivo: UploadFile = File(...), c=Depends(con), autor=Depends(autenticado)):
    dados = await arquivo.read()
    if not dados: raise HTTPException(422, "Arquivo vazio.")
    if len(dados) > 30 * 1024 * 1024: raise HTTPException(422, "Arquivo acima de 30 MB.")
    pasta = os.path.join(PASTA_ANEXOS, str(numero)); os.makedirs(pasta, mode=0o700, exist_ok=True)
    caminho = os.path.join(pasta, hashlib.sha256(dados).hexdigest())
    def gravar():
        aid = ordem.por_anexo(c, numero, tipo, os.path.basename(arquivo.filename or "anexo"), arquivo.content_type or "", len(dados), caminho, autor)
        with open(caminho, "wb") as f: f.write(dados)
        return aid
    return {"id": _tentar(gravar, c)}


@app.get("/api/os/{numero}/anexo/{aid}")
def os_anexo_ler(numero: int, aid: int, c=Depends(con), _=Depends(autenticado)):
    r = c.execute("select caminho, mime, nome from os_anexo where id=? and os=? and removido_em is null", (aid, numero)).fetchone()
    if not r or not os.path.realpath(r[0]).startswith(os.path.realpath(PASTA_ANEXOS)) or not os.path.exists(r[0]): raise HTTPException(404, "Anexo não existe.")
    return FileResponse(r[0], media_type=r[1] or "application/octet-stream", filename=r[2] or None)


@app.post("/api/os/{numero}/anexo/{aid}/tirar")
def os_anexo_tirar(numero: int, aid: int, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: ordem.tirar_anexo(c, numero, aid, autor), c); return {"ok": True}


# ---------------- as bases de apoio da OS (clonadas; a tela só lê) ----------------
@app.get("/api/base/clientes")
def base_clientes(q: str = "", c=Depends(con), _=Depends(autenticado)):
    return {"itens": bases.clientes(c, q)}


@app.get("/api/base/cliente")
def base_cliente(doc: str = "", c=Depends(con), _=Depends(autenticado)):
    return {"cliente": bases.cliente_por_doc(c, doc)}


@app.get("/api/base/veiculos")
def base_veiculos(doc: str = "", q: str = "", c=Depends(con), _=Depends(autenticado)):
    return {"itens": bases.veiculos_do_cliente(c, doc, q)}


@app.get("/api/base/equipamentos")
def base_equipamentos(c=Depends(con), _=Depends(autenticado)):
    return {"itens": bases.equipamentos(c)}


@app.get("/api/base/tecnicos")
def base_tecnicos(c=Depends(con), _=Depends(autenticado)):
    return {"itens": bases.tecnicos(c)}


@app.get("/api/base/produtos")
def base_produtos(q: str = "", tipo: str = "", c=Depends(con), _=Depends(autenticado)):
    return {"itens": bases.produtos(c, q, tipo)}


# ---------------- os cadastros que regulam a OS ----------------
@app.get("/api/dominio/{qual}")
def dominio_lista(qual: str, ativos: int = 0, c=Depends(con), _=Depends(autenticado)):
    try: return {"itens": dominios.listar(c, qual, bool(ativos)), "ultimo_codigo": dominios.ultimo_codigo(c, qual)}
    except ValueError as e: raise HTTPException(404, str(e))


@app.post("/api/dominio/{qual}")
def dominio_novo(qual: str, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"id": _tentar(lambda: dominios.salvar(c, qual, corpo, autor), c)}


@app.post("/api/dominio/{qual}/{id_}")
def dominio_editar(qual: str, id_: int, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"id": _tentar(lambda: dominios.salvar(c, qual, corpo, autor, id_), c)}


# ---------------- checklist por LINK da OS (o técnico preenche no navegador, sem login) ----------------
@app.post("/api/os/{numero}/checklist/link")
def checklist_gerar_link(numero: int, modelo: str = "", c=Depends(con), autor=Depends(autenticado)):
    """Gera o link desta OS (ou devolve o que ainda vale)."""
    return _tentar(lambda: checklist.gerar_link(c, numero, autor, modelo_slug=modelo), c)


@app.post("/api/os/{numero}/checklist/link/cancelar")
def checklist_cancelar_link(numero: int, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: checklist.cancelar_link(c, numero, autor), c); return {"ok": True}


@app.get("/api/checklist/link/{token}")
def checklist_abrir_link(token: str, c=Depends(con), _=Depends(autenticado)):
    """O que a página do técnico mostra. Quem chama é o MoviZap (rota pública dele), com a chave: este serviço não fala com a internet."""
    try: r = checklist.abrir_link(c, token)
    except LookupError as e: raise HTTPException(404, str(e))
    c.commit(); return r


@app.post("/api/checklist/link/{token}/resposta")
async def checklist_responder_link(token: str, valores: str = Form(...), iniciado_em: str = Form(default=""), latitude: str = Form(default=""), longitude: str = Form(default=""),
                                   arquivos: list[UploadFile] = File(default=[]), c=Depends(con), _=Depends(autenticado)):
    try: vals = json.loads(valores)
    except ValueError: raise HTTPException(422, "valores não é JSON.")
    if not isinstance(vals, dict): raise HTTPException(422, "valores não é um objeto.")
    arqs = {}
    for a in arquivos:
        campo, _sep, nome = (a.filename or "").partition("__")
        arqs.setdefault(campo, []).append((nome or campo, a.content_type or "", await a.read()))
    def num(s):
        try: return float(s) if s.strip() else None
        except ValueError: return None
    try: rid = checklist.responder_pelo_link(c, PASTA_CHECKLIST, token, vals, arqs, iniciado_em or None, num(latitude), num(longitude))
    except LookupError as e:
        c.rollback(); raise HTTPException(404, str(e))
    except ValueError as e:
        c.rollback(); raise HTTPException(422, str(e))
    c.commit(); return {"id": rid}


# ---------------- as perguntas do checklist, por TIPO de OS (aba "Perguntas" do Checklist interno) ----------------
@app.get("/api/checklist/modelos")
def checklist_modelos(c=Depends(con), _=Depends(autenticado)):
    return {"itens": checklist.modelos(c), "etapas": checklist.ETAPAS, "tipos_de_resposta": checklist.TIPOS_DE_RESPOSTA}


@app.post("/api/checklist/modelo")
def checklist_modelo_novo(corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    """Tipo novo de checklist: nasce com as perguntas do padrão (ou as que vierem) e é editado na tela."""
    return {"slug": _tentar(lambda: checklist.salvar_modelo(c, None, corpo, autor), c)}


@app.post("/api/checklist/modelo/{slug}/excluir")
def checklist_modelo_excluir(slug: str, c=Depends(con), autor=Depends(autenticado)):
    _tentar(lambda: checklist.excluir_modelo(c, slug, autor), c); return {"ok": True}


@app.post("/api/checklist/modelo/{slug}")
def checklist_modelo_salvar(slug: str, corpo: dict, c=Depends(con), autor=Depends(autenticado)):
    return {"slug": _tentar(lambda: checklist.salvar_modelo(c, slug, corpo, autor), c)}
