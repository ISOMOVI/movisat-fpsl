"""Checklist do técnico (o que hoje é o formulário "Serviços Técnicos" do DataScope).

Vive no FPSL interno. A resposta nasce ligada à OS, ao VEÍCULO do cliente e ao técnico de
verdade -- acabam o "Nº da O.S." digitado e os logins compartilhados.

Padrões aceitos por ele em 14/12 (manhã): uma resposta por placa · as 9 fotos obrigatórias ·
início e fim marcados pelo sistema (abrir e enviar) · Buzina fica.

🔵 Dele, 14/12 (tarde), sobre o mockup aprovado:
  · cada técnico recebe um LINK para preencher no navegador; o link é só daquela OS e expira;
  · dentro da OS o operador gera o link e envia ao técnico (a conversa abre com o texto pronto);
  · o operador também preenche, com as fotos que recebeu no WhatsApp;
  · identificação e documento de quem acompanhou, assinatura dele na tela e a do TÉCNICO também;
  · "vários campos já podem ser preenchidos com dados da OS e não precisam aparecer nas etapas,
    precisa ser objetivo" -- por isso o tipo de serviço e o técnico NÃO são campos: vêm da OS;
  · as etapas nascem fechadas e o técnico preenche na ordem que quiser (a tela não tranca).
O link vale 24 horas (dele, 14/12: "link de checklist é 24hrs só mesmo") e morre ao enviar. Escolhas minhas, que ele pode trocar: depois de enviado
o técnico não edita (o operador devolve e gera outro link); quando é o OPERADOR que preenche, as
duas assinaturas deixam de ser obrigatórias e a resposta guarda quem preencheu.
"""
import hashlib, json, os, secrets
from datetime import datetime, timedelta, timezone

from . import nucleo

ESQUEMA = """
CREATE TABLE IF NOT EXISTS checklist_modelo (
  slug TEXT PRIMARY KEY, titulo TEXT NOT NULL, campos_json TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS checklist_resposta (
  id INTEGER PRIMARY KEY, modelo TEXT NOT NULL REFERENCES checklist_modelo(slug),
  veiculo_id INTEGER REFERENCES cliente_veiculo(id), os_pedido_id INTEGER, numero_os TEXT,
  tecnico TEXT NOT NULL, valores_json TEXT NOT NULL, iniciado_em TEXT, enviado_em TEXT NOT NULL,
  latitude REAL, longitude REAL, estado TEXT NOT NULL DEFAULT 'recebido'
     CHECK (estado IN ('recebido','aprovado','devolvido')),
  estado_por TEXT, estado_em TEXT, estado_motivo TEXT, por TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS checklist_arquivo (
  id INTEGER PRIMARY KEY, resposta_id INTEGER NOT NULL REFERENCES checklist_resposta(id),
  campo TEXT NOT NULL, nome TEXT, tipo TEXT, caminho TEXT NOT NULL, bytes INTEGER NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS checklist_link (
  token TEXT PRIMARY KEY, os INTEGER NOT NULL, criado_em TEXT NOT NULL, criado_por TEXT NOT NULL, expira_em TEXT NOT NULL,
  aberto_em TEXT, usado_em TEXT, resposta_id INTEGER, cancelado_em TEXT, cancelado_por TEXT);
CREATE INDEX IF NOT EXISTS checklist_link_os ON checklist_link(os);
CREATE TABLE IF NOT EXISTS checklist_resposta_versao (      -- 16/12: o retrato da resposta ANTES de cada correção pelo link
  id INTEGER PRIMARY KEY, resposta_id INTEGER NOT NULL REFERENCES checklist_resposta(id),
  quando TEXT NOT NULL, por TEXT NOT NULL, valores_json TEXT NOT NULL, enviado_em TEXT);
"""
HORAS_DO_LINK = 24
OK_OUTRO = ["Ok", "Outro"]
CAMPOS = [
    {"etapa": "O serviço", "nome": "visita", "rotulo": "Visita", "tipo": "lista", "opcoes": ["Produtiva (Serviço realizado)", "Improdutiva"], "obrigatorio": True},
    {"etapa": "O serviço", "nome": "atraso", "rotulo": "Houve atraso na disponibilização do veículo?", "tipo": "lista", "opcoes": ["Não", "Sim, aguardei menos de 30 minutos", "Sim, aguardei mais de 30 minutos"], "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "km", "rotulo": "Odômetro / KM do veículo", "tipo": "numero", "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "tensao_desligada", "rotulo": "Tensão da bateria desligada", "tipo": "numero", "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "tensao_ligada", "rotulo": "Tensão da bateria ligada", "tipo": "numero", "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "lataria", "rotulo": "Lataria", "tipo": "lista", "opcoes": OK_OUTRO, "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "farol_lanterna", "rotulo": "Farol e lanterna", "tipo": "lista", "opcoes": OK_OUTRO, "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "setas", "rotulo": "Setas", "tipo": "lista", "opcoes": OK_OUTRO, "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "vidro", "rotulo": "Vidro", "tipo": "lista", "opcoes": OK_OUTRO, "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "alarme", "rotulo": "Alarme", "tipo": "lista", "opcoes": OK_OUTRO, "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "buzina", "rotulo": "Buzina", "tipo": "lista", "opcoes": OK_OUTRO, "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "obs_veiculo", "rotulo": "O que foi visto no veículo (quando marcar Outro)", "tipo": "texto_longo", "obrigatorio": False},
    {"etapa": "O veículo antes", "nome": "foto_painel_antes", "rotulo": "Painel com veículo ligado antes do serviço", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "foto_frente_lateral", "rotulo": "Frente/Lateral", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "foto_tras_lateral", "rotulo": "Trás/Lateral", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O veículo antes", "nome": "foto_ciencia_cliente", "rotulo": "Ciência do cliente sobre detalhe do veículo", "tipo": "foto", "obrigatorio": False},
    {"etapa": "O serviço feito", "nome": "local_ocultacao", "rotulo": "Local de ocultação", "tipo": "texto", "obrigatorio": True},
    {"etapa": "O serviço feito", "nome": "acessorios", "rotulo": "Acessórios", "tipo": "marcar", "opcoes": ["Bloqueio", "Leitor RFID", "Leitor I-Button", "Sirene"], "obrigatorio": False},
    {"etapa": "O serviço feito", "nome": "foto_id_rastreador", "rotulo": "Número de série (ID) do rastreador", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O serviço feito", "nome": "foto_fiacao", "rotulo": "Fiação da instalação (rastreador conectado)", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O serviço feito", "nome": "foto_ocultacao", "rotulo": "Ocultação com a fiação finalizada", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O serviço feito", "nome": "foto_interior", "rotulo": "Interior do veículo com o painel montado", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O serviço feito", "nome": "foto_painel_depois", "rotulo": "Painel com veículo ligado depois do serviço", "tipo": "foto", "obrigatorio": True},
    {"etapa": "O serviço feito", "nome": "fotos_extras", "rotulo": "Fotos extras", "tipo": "foto", "multiplo": True, "obrigatorio": False},
    {"etapa": "O serviço feito", "nome": "obs_visita", "rotulo": "Alguma observação sobre a visita?", "tipo": "texto_longo", "obrigatorio": False},
    {"etapa": "Quem acompanhou", "nome": "acompanhante_nome", "rotulo": "Nome completo de quem acompanhou", "tipo": "texto", "obrigatorio": True},
    {"etapa": "Quem acompanhou", "nome": "acompanhante_doc", "rotulo": "CPF ou RG", "tipo": "texto", "obrigatorio": True},
    {"etapa": "Quem acompanhou", "nome": "assinatura", "rotulo": "Assinatura de quem acompanhou", "tipo": "assinatura", "obrigatorio": True},
    {"etapa": "Técnico", "nome": "assinatura_tecnico", "rotulo": "Assinatura do técnico", "tipo": "assinatura", "obrigatorio": True},
]
DE_ARQUIVO = ("foto", "assinatura")
TETO_ARQUIVO = 15 * 1024 * 1024

# 🔵 Dele, 14/12 (fim da tarde): em "Checklist interno", uma aba para "editar as perguntas do checklist do técnico,
# adicionar, remover, editar, se tiver imagem para pedir ou não, etc -- e daí salvar por tipo de OS: Instalação,
# Retirada, Entrega de item, Substituição, Manutenção, etc". Cada TIPO é um modelo (`checklist_modelo`); o padrão vale
# para a OS cujo tipo não tem checklist próprio. O que NÃO sai de nenhum tipo (pedido dele no mesmo dia): a identificação
# e o documento de quem acompanhou, a assinatura dele e a do técnico.
PADRAO = "checklist-servico"
TIPOS_DA_SEMENTE = [("instalacao", "Instalação"), ("retirada", "Retirada"), ("entrega-de-item", "Entrega de item"), ("substituicao", "Substituição"), ("manutencao", "Manutenção")]
ETAPAS = ["O serviço", "O veículo antes", "O serviço feito", "Quem acompanhou", "Técnico"]
TIPOS_DE_RESPOSTA = {"texto": "Texto", "texto_longo": "Texto longo", "numero": "Número", "lista": "Escolha única", "marcar": "Múltipla escolha", "foto": "Foto", "assinatura": "Assinatura"}
FIXOS = {"acompanhante_nome": "texto", "acompanhante_doc": "texto", "assinatura": "assinatura", "assinatura_tecnico": "assinatura"}
TETO_DE_PERGUNTAS = 80


def preparar(con) -> None:
    con.executescript(ESQUEMA)
    cols = [r[1] for r in con.execute("PRAGMA table_info(checklist_resposta)")]
    if "origem" not in cols: con.execute("ALTER TABLE checklist_resposta ADD COLUMN origem TEXT NOT NULL DEFAULT 'operador'")     # 'link' | 'operador'
    if "link_token" not in cols: con.execute("ALTER TABLE checklist_resposta ADD COLUMN link_token TEXT")
    if "editado_em" not in cols: con.execute("ALTER TABLE checklist_resposta ADD COLUMN editado_em TEXT")              # 16/12: corrigida pelo link novo
    if "edicoes" not in cols: con.execute("ALTER TABLE checklist_resposta ADD COLUMN edicoes INTEGER NOT NULL DEFAULT 0")
    if "substituido_em" not in [r[1] for r in con.execute("PRAGMA table_info(checklist_arquivo)")]:
        con.execute("ALTER TABLE checklist_arquivo ADD COLUMN substituido_em TEXT")       # foto reenviada na correção: a antiga fica marcada, não some
    if "campos_json" not in cols: con.execute("ALTER TABLE checklist_resposta ADD COLUMN campos_json TEXT")    # o retrato das perguntas no dia da resposta
    if "modelo" not in [r[1] for r in con.execute("PRAGMA table_info(checklist_link)")]: con.execute("ALTER TABLE checklist_link ADD COLUMN modelo TEXT")
    cm = [r[1] for r in con.execute("PRAGMA table_info(checklist_modelo)")]
    if "alterado_em" not in cm: con.execute("ALTER TABLE checklist_modelo ADD COLUMN alterado_em TEXT")
    if "excluido_em" not in cm: con.execute("ALTER TABLE checklist_modelo ADD COLUMN excluido_em TEXT")          # excluir é marcar: a resposta e o link antigos ainda apontam para o tipo
    # 🚨 A semente só entra onde o modelo NÃO existe: desde que as perguntas são editáveis, regravar aqui apagaria a edição a cada reinício.
    con.execute("INSERT OR IGNORE INTO checklist_modelo (slug, titulo, campos_json) VALUES (?, 'Padrão', ?)", (PADRAO, json.dumps(CAMPOS, ensure_ascii=False)))
    con.execute("UPDATE checklist_modelo SET titulo='Padrão' WHERE slug=? AND titulo='Checklist do serviço'", (PADRAO,))
    base = con.execute("SELECT campos_json FROM checklist_modelo WHERE slug=?", (PADRAO,)).fetchone()[0]
    for slug, titulo in TIPOS_DA_SEMENTE:                 # cada tipo nasce como cópia do padrão; daí em diante é editado na tela
        con.execute("INSERT OR IGNORE INTO checklist_modelo (slug, titulo, campos_json) VALUES (?,?,?)", (slug, titulo, base))
    con.commit()


def modelo(con, slug: str, so_ativo: bool = True) -> dict:
    r = con.execute("SELECT slug, titulo, campos_json, ativo FROM checklist_modelo WHERE slug=?" + (" AND ativo=1" if so_ativo else ""), (slug,)).fetchone()
    if not r: raise ValueError("modelo de checklist não existe: " + slug)
    return {"slug": r[0], "titulo": r[1], "ativo": r[3], "padrao": r[0] == PADRAO, "campos": [dict(c, fixo=c["nome"] in FIXOS) for c in json.loads(r[2])]}


def modelos(con) -> list:
    """Os tipos de checklist, o padrão primeiro: título, se está ativo, quantas perguntas e quantas fotos pede."""
    saida = []
    for slug, titulo, campos, ativo, alterado in con.execute("SELECT slug, titulo, campos_json, ativo, alterado_em FROM checklist_modelo WHERE excluido_em IS NULL ORDER BY (slug<>?), titulo COLLATE NOCASE", (PADRAO,)):
        cs = json.loads(campos)
        saida.append({"slug": slug, "titulo": titulo, "ativo": ativo, "padrao": slug == PADRAO, "perguntas": len(cs), "fotos": sum(1 for c in cs if c["tipo"] == "foto"),
                      "obrigatorias": sum(1 for c in cs if c.get("obrigatorio")), "alterado_em": alterado})
    return saida


def _sem_acento(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii").upper()


def _slug(titulo: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", _sem_acento(titulo).lower()).strip("-")[:40]


def salvar_modelo(con, slug, dados: dict, autor: str) -> str:
    """Cria (slug None) ou altera um tipo de checklist: título, ativo e as perguntas, na ordem em que vieram. Devolve o slug."""
    titulo = str(dados.get("titulo") or "").strip()
    if not titulo: raise ValueError("Falta o nome do tipo de checklist.")
    if len(titulo) > 60: raise ValueError("Nome do tipo acima de 60 caracteres.")
    antes = None
    if slug is None:
        slug = _slug(titulo)
        if not slug: raise ValueError("Nome do tipo inválido.")
        ja = con.execute("SELECT excluido_em FROM checklist_modelo WHERE slug=?", (slug,)).fetchone()
        if ja and not ja[0]: raise ValueError(f"Já existe um tipo de checklist com este nome ({titulo}).")
        renasce = bool(ja)                                   # o nome de um tipo excluído pode voltar: a linha é reaproveitada
        origem = PADRAO
        if dados.get("de"):
            origem = str(dados["de"])
            if not con.execute("SELECT 1 FROM checklist_modelo WHERE slug=? AND excluido_em IS NULL", (origem,)).fetchone(): raise ValueError("O checklist de origem da cópia não existe.")
        base = json.loads(con.execute("SELECT campos_json FROM checklist_modelo WHERE slug=?", (origem,)).fetchone()[0])
        if dados.get("em_branco"): base = [c for c in json.loads(con.execute("SELECT campos_json FROM checklist_modelo WHERE slug=?", (PADRAO,)).fetchone()[0]) if c["nome"] in FIXOS]
        campos = dados.get("campos") if dados.get("campos") is not None else base
    else:
        renasce = False
        r = con.execute("SELECT titulo, campos_json, ativo FROM checklist_modelo WHERE slug=? AND excluido_em IS NULL", (slug,)).fetchone()
        if not r: raise ValueError("Tipo de checklist não existe.")
        antes = {"titulo": r[0], "campos": json.loads(r[1]), "ativo": r[2]}
        campos = dados.get("campos") if dados.get("campos") is not None else antes["campos"]
    if con.execute("SELECT 1 FROM checklist_modelo WHERE titulo=? COLLATE NOCASE AND slug<>? AND excluido_em IS NULL", (titulo, slug)).fetchone(): raise ValueError(f"Já existe um tipo de checklist com este nome ({titulo}).")
    ativo = int(bool(dados.get("ativo", antes["ativo"] if antes else True)))
    if slug == PADRAO and not ativo: raise ValueError("O checklist padrão não pode ser desativado: é ele que vale quando o tipo da OS não tem checklist próprio.")
    if not isinstance(campos, list) or not campos: raise ValueError("O checklist precisa de ao menos uma pergunta.")
    if len(campos) > TETO_DE_PERGUNTAS: raise ValueError(f"Checklist acima de {TETO_DE_PERGUNTAS} perguntas.")
    import re, secrets as _s
    limpos, nomes = [], set()
    for n, c in enumerate(campos, 1):
        if not isinstance(c, dict): raise ValueError(f"Pergunta {n}: inválida.")
        rotulo = str(c.get("rotulo") or "").strip(); tipo = c.get("tipo"); etapa = c.get("etapa")
        if not rotulo: raise ValueError(f"Pergunta {n}: falta o texto da pergunta.")
        if len(rotulo) > 160: raise ValueError(f"Pergunta {n}: texto acima de 160 caracteres.")
        if etapa not in ETAPAS: raise ValueError(f"Pergunta {n} ({rotulo}): etapa desconhecida.")
        if tipo not in TIPOS_DE_RESPOSTA: raise ValueError(f"Pergunta {n} ({rotulo}): tipo de resposta desconhecido.")
        nome = str(c.get("nome") or "")
        if not re.fullmatch(r"[a-z0-9_]{1,40}", nome) or nome in nomes:
            nome = "p_" + _s.token_hex(4)
            while nome in nomes: nome = "p_" + _s.token_hex(4)
        if tipo == "assinatura" and nome not in FIXOS: raise ValueError(f"Pergunta {n} ({rotulo}): assinatura só existe nas duas do sistema (quem acompanhou e técnico).")
        if nome in FIXOS and tipo != FIXOS[nome]: raise ValueError(f"Pergunta {n} ({rotulo}): esta pergunta é do sistema e não muda de tipo.")
        novo = {"etapa": etapa, "nome": nome, "rotulo": rotulo, "tipo": tipo, "obrigatorio": True if nome in FIXOS else bool(c.get("obrigatorio"))}
        if tipo in ("lista", "marcar"):
            ops = [str(o).strip() for o in (c.get("opcoes") or []) if str(o).strip()]
            if len(ops) < 2: raise ValueError(f"Pergunta {n} ({rotulo}): escolha pede ao menos duas opções.")
            if len(set(ops)) != len(ops) or any(len(o) > 80 for o in ops) or len(ops) > 20: raise ValueError(f"Pergunta {n} ({rotulo}): opções repetidas, longas demais ou acima de 20.")
            novo["opcoes"] = ops
        if tipo == "foto" and c.get("multiplo"): novo["multiplo"] = True
        nomes.add(nome); limpos.append(novo)
    falta = [k for k in FIXOS if k not in nomes]
    if falta: raise ValueError("Não dá para tirar do checklist a identificação e o documento de quem acompanhou nem as duas assinaturas.")
    limpos.sort(key=lambda c: ETAPAS.index(c["etapa"]))          # estável: dentro da etapa vale a ordem que veio da tela
    mudou = not antes or antes["titulo"] != titulo or antes["ativo"] != ativo or antes["campos"] != limpos
    if antes or renasce: con.execute("UPDATE checklist_modelo SET titulo=?, campos_json=?, ativo=?, excluido_em=NULL, alterado_em=CASE WHEN ? THEN datetime('now','localtime') ELSE alterado_em END WHERE slug=?", (titulo, json.dumps(limpos, ensure_ascii=False), ativo, int(mudou), slug))
    else: con.execute("INSERT INTO checklist_modelo (slug, titulo, campos_json, ativo, alterado_em) VALUES (?,?,?,?,datetime('now','localtime'))", (slug, titulo, json.dumps(limpos, ensure_ascii=False), ativo))
    if mudou:
        resumo = f"{len(limpos)} perguntas, {sum(1 for c in limpos if c['tipo'] == 'foto')} fotos" + ("" if ativo else ", inativo")
        nucleo.registrar(con, autor, "CHECKLIST_MODELO_" + ("ALTERADO" if antes else "CRIADO"), de=(f"{len(antes['campos'])} perguntas" if antes else None), para=resumo, texto=f"{slug} · {titulo}")
    return slug


def excluir_modelo(con, slug: str, autor: str) -> None:
    """Tira o tipo de checklist da tela e das escolhas. É marca, não DELETE: as respostas e os links antigos continuam lendo as
    perguntas dele. As OS desse tipo passam a usar o padrão (`modelo_da_os` só vê tipo ativo)."""
    if slug == PADRAO: raise ValueError("O checklist padrão não se exclui: é ele que vale quando o tipo da OS não tem checklist próprio.")
    r = con.execute("SELECT titulo FROM checklist_modelo WHERE slug=? AND excluido_em IS NULL", (slug,)).fetchone()
    if not r: raise ValueError("Tipo de checklist não existe.")
    con.execute("UPDATE checklist_modelo SET ativo=0, excluido_em=datetime('now','localtime') WHERE slug=?", (slug,))
    nucleo.registrar(con, autor, "CHECKLIST_MODELO_EXCLUIDO", texto=f"{slug} · {r[0]}")


def modelo_da_os(con, numero) -> str:
    """O tipo de checklist que vale para a OS: o primeiro tipo ATIVO cujo nome aparece no serviço, no problema ou no tipo da OS; senão o padrão."""
    r = con.execute("""SELECT o.produto_descricao, pb.descricao, tp.descricao, o.descricao FROM os o LEFT JOIN problema pb ON pb.id=o.problema_id
                       LEFT JOIN tipo_os tp ON tp.id=o.tipo_id WHERE o.numero=?""", (numero,)).fetchone() if str(numero or "").isdigit() else None
    if not r: return PADRAO
    textos = [_sem_acento(x) for x in r[:3] if x] + [_sem_acento((r[3] or "").split(":")[0])]
    for slug, titulo in con.execute("SELECT slug, titulo FROM checklist_modelo WHERE ativo=1 AND slug<>? ORDER BY length(titulo) DESC", (PADRAO,)):
        alvo = _sem_acento(titulo); primeira = alvo.split()[0] if alvo.split() else alvo
        if any(alvo in t or (len(primeira) >= 5 and primeira in t) for t in textos): return slug
    return PADRAO


def validar(campos: list, valores: dict, arquivos: dict, exigir_assinaturas: bool = True, ja_tem=()) -> list:
    """Lista do que falta ou está errado. Vazia = pode gravar. Quem decide é o servidor, não a tela.
    `ja_tem`: campos de arquivo que a resposta JÁ tem (correção pelo link novo): foto ou assinatura que não foi reenviada continua valendo."""
    erros = []
    for c in campos:
        n = c["nome"]
        if c["tipo"] in DE_ARQUIVO:
            if c["obrigatorio"] and not arquivos.get(n) and n not in ja_tem and (exigir_assinaturas or c["tipo"] != "assinatura"): erros.append(f"{c['rotulo']}: falta.")
            continue
        v = valores.get(n)
        if v in (None, "", []):
            if c["obrigatorio"]: erros.append(f"{c['rotulo']}: falta.")
            continue
        if c["tipo"] == "lista" and v not in c["opcoes"]: erros.append(f"{c['rotulo']}: opção desconhecida.")
        if c["tipo"] == "marcar" and (not isinstance(v, list) or any(x not in c["opcoes"] for x in v)): erros.append(f"{c['rotulo']}: opção desconhecida.")
        if c["tipo"] == "numero":
            try: float(str(v).replace(",", "."))
            except ValueError: erros.append(f"{c['rotulo']}: não é número.")
    if any(valores.get(n) == "Outro" for n in ("lataria", "farol_lanterna", "setas", "vidro", "alarme", "buzina")) and not (valores.get("obs_veiculo") or "").strip():
        erros.append("Marcou 'Outro' no veículo: descreva o que foi visto.")
    return erros


def registrar(con, pasta: str, slug: str, veiculo_id, numero_os, tecnico: str, valores: dict, arquivos: dict,
              autor: str, iniciado_em=None, latitude=None, longitude=None, os_pedido_id=None, origem: str = "operador", link_token=None) -> int:
    """`arquivos`: {campo: [(nome, tipo, bytes), ...]}. Grava a resposta e os arquivos; devolve o id."""
    m = modelo(con, slug, so_ativo=False)            # o tipo escolhido ao gerar o link vale mesmo se foi desativado depois
    if not (tecnico or "").strip(): raise ValueError("Falta o técnico.")
    if veiculo_id is not None and not con.execute("SELECT 1 FROM cliente_veiculo WHERE id=?", (veiculo_id,)).fetchone():
        raise ValueError("Veículo não existe.")
    nomes = {c["nome"] for c in m["campos"]}
    valores = {k: v for k, v in valores.items() if k in nomes}          # chave que não é do modelo não entra
    arquivos = {k: v for k, v in arquivos.items() if k in nomes and v}
    erros = validar(m["campos"], valores, arquivos, exigir_assinaturas=(origem == "link"))
    for campo, lista in arquivos.items():
        if any(len(b) > TETO_ARQUIVO for _, _, b in lista): erros.append(f"{campo}: arquivo acima de 15 MB.")
    if erros: raise ValueError(" ".join(erros))
    # o retrato das perguntas vai junto: se o tipo for editado depois, esta resposta continua lida como foi respondida
    retrato = json.dumps([{k: v for k, v in c.items() if k != "fixo"} for c in m["campos"]], ensure_ascii=False)
    rid = con.execute("INSERT INTO checklist_resposta (modelo, veiculo_id, os_pedido_id, numero_os, tecnico, valores_json, iniciado_em, enviado_em, latitude, longitude, por, origem, link_token, campos_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (slug, veiculo_id, os_pedido_id, (str(numero_os).strip() or None) if numero_os is not None else None, tecnico.strip(),
                       json.dumps(valores, ensure_ascii=False), iniciado_em, nucleo.agora(), latitude, longitude, autor, origem, link_token, retrato)).lastrowid
    destino = os.path.join(pasta, str(rid)); os.makedirs(destino, exist_ok=True)
    for campo, lista in arquivos.items():
        for i, (nome, tipo, dados) in enumerate(lista):
            ext = "." + ("".join(ch for ch in os.path.splitext(nome or "")[1].lower() if ch.isalnum())[:5] or "bin")
            caminho = os.path.join(destino, f"{campo}_{i}{ext}")
            with open(caminho, "wb") as f: f.write(dados)
            con.execute("INSERT INTO checklist_arquivo (resposta_id, campo, nome, tipo, caminho, bytes, sha256) VALUES (?,?,?,?,?,?,?)",
                        (rid, campo, nome, tipo, caminho, len(dados), hashlib.sha256(dados).hexdigest()))
    nucleo.registrar(con, autor, "CHECKLIST_RECEBIDO", veiculo_id=veiculo_id, para=str(rid), texto=f"OS {numero_os or '-'} · {tecnico}")
    if str(numero_os or "").strip().isdigit() and con.execute("SELECT 1 FROM os WHERE numero=?", (int(numero_os),)).fetchone():
        con.execute("INSERT INTO os_historico (os, quando, autor, evento, de, para, detalhe) VALUES (?,?,?,?,?,?,?)",
                    (int(numero_os), nucleo.agora(), autor, "Checklist recebido", None, f"nº {rid}", "pelo link" if origem == "link" else "preenchido pelo operador"))
    return rid


def resposta_aberta(con, numero, slug: str):
    """16/12: a resposta que o link novo REABRE -- a última desta OS, do mesmo tipo de checklist. None se não há."""
    r = con.execute("SELECT id, enviado_em, valores_json FROM checklist_resposta WHERE numero_os=? AND modelo=? ORDER BY id DESC LIMIT 1", (str(numero), slug)).fetchone()
    if not r: return None
    arqs = {}
    for (campo,) in con.execute("SELECT campo FROM checklist_arquivo WHERE resposta_id=? AND substituido_em IS NULL", (r[0],)): arqs[campo] = arqs.get(campo, 0) + 1
    return {"id": r[0], "enviado_em": r[1], "valores": json.loads(r[2]), "arquivos": arqs}


def corrigir(con, pasta: str, resposta_id: int, valores: dict, arquivos: dict, autor: str, link_token=None) -> int:
    """16/12 (dele: "o operador pode clicar em gerar link sobre o mesmo atendimento e daí pode (então ela fica aberta, só o link que expira mesmo)").
    Corrige a MESMA resposta: guarda o retrato de antes em `checklist_resposta_versao`, troca os valores, e em cada campo que recebeu arquivo novo
    marca os antigos como substituídos (ficam no disco e na tabela). Campo de arquivo que não veio continua com o que tinha. A resposta volta a `recebido`."""
    r = con.execute("SELECT modelo, veiculo_id, numero_os, valores_json, enviado_em, coalesce(edicoes, 0), estado FROM checklist_resposta WHERE id=?", (resposta_id,)).fetchone()
    if not r: raise ValueError("resposta não existe")
    m = modelo(con, r[0], so_ativo=False)
    nomes = {c["nome"] for c in m["campos"]}
    valores = {k: v for k, v in valores.items() if k in nomes}
    arquivos = {k: v for k, v in arquivos.items() if k in nomes and v}
    ja = {a[0] for a in con.execute("SELECT DISTINCT campo FROM checklist_arquivo WHERE resposta_id=? AND substituido_em IS NULL", (resposta_id,))}
    erros = validar(m["campos"], valores, arquivos, exigir_assinaturas=True, ja_tem=ja)
    for campo, lista in arquivos.items():
        if any(len(b) > TETO_ARQUIVO for _, _, b in lista): erros.append(f"{campo}: arquivo acima de 15 MB.")
    if erros: raise ValueError(" ".join(erros))
    agora = nucleo.agora(); vez = r[5] + 1
    con.execute("INSERT INTO checklist_resposta_versao (resposta_id, quando, por, valores_json, enviado_em) VALUES (?,?,?,?,?)", (resposta_id, agora, autor, r[3], r[4]))
    retrato = json.dumps([{k: v for k, v in c.items() if k != "fixo"} for c in m["campos"]], ensure_ascii=False)
    con.execute("UPDATE checklist_resposta SET valores_json=?, enviado_em=?, editado_em=?, edicoes=?, estado='recebido', estado_por=NULL, estado_em=NULL, estado_motivo=NULL, link_token=?, campos_json=? WHERE id=?",
                (json.dumps(valores, ensure_ascii=False), agora, agora, vez, link_token, retrato, resposta_id))
    destino = os.path.join(pasta, str(resposta_id)); os.makedirs(destino, exist_ok=True)
    for campo, lista in arquivos.items():
        con.execute("UPDATE checklist_arquivo SET substituido_em=? WHERE resposta_id=? AND campo=? AND substituido_em IS NULL", (agora, resposta_id, campo))
        for i, (nome, tipo, dados) in enumerate(lista):
            ext = "." + ("".join(ch for ch in os.path.splitext(nome or "")[1].lower() if ch.isalnum())[:5] or "bin")
            caminho = os.path.join(destino, f"{campo}_c{vez}_{i}{ext}")          # nome próprio da correção: o arquivo antigo não é sobrescrito
            with open(caminho, "wb") as f: f.write(dados)
            con.execute("INSERT INTO checklist_arquivo (resposta_id, campo, nome, tipo, caminho, bytes, sha256) VALUES (?,?,?,?,?,?,?)",
                        (resposta_id, campo, nome, tipo, caminho, len(dados), hashlib.sha256(dados).hexdigest()))
    nucleo.registrar(con, autor, "CHECKLIST_CORRIGIDO", veiculo_id=r[1], de=r[6], para=str(resposta_id), texto=f"OS {r[2] or '-'} · correção {vez}")
    if str(r[2] or "").strip().isdigit() and con.execute("SELECT 1 FROM os WHERE numero=?", (int(r[2]),)).fetchone():
        con.execute("INSERT INTO os_historico (os, quando, autor, evento, de, para, detalhe) VALUES (?,?,?,?,?,?,?)",
                    (int(r[2]), agora, autor, "Checklist corrigido", None, f"nº {resposta_id}", f"pelo link · correção {vez}"))
    return resposta_id


def mudar_estado(con, resposta_id: int, estado: str, autor: str, motivo: str = "") -> None:
    if estado not in ("aprovado", "devolvido"): raise ValueError("estado desconhecido")
    if estado == "devolvido" and not (motivo or "").strip(): raise ValueError("Devolver pede o motivo.")
    r = con.execute("SELECT estado, veiculo_id, numero_os FROM checklist_resposta WHERE id=?", (resposta_id,)).fetchone()
    if not r: raise ValueError("resposta não existe")
    con.execute("UPDATE checklist_resposta SET estado=?, estado_por=?, estado_em=?, estado_motivo=? WHERE id=?", (estado, autor, nucleo.agora(), motivo or None, resposta_id))
    nucleo.registrar(con, autor, "CHECKLIST_" + estado.upper(), veiculo_id=r[1], de=r[0], para=estado, texto=motivo or None)
    if str(r[2] or "").isdigit() and con.execute("SELECT 1 FROM os WHERE numero=?", (int(r[2]),)).fetchone():
        con.execute("INSERT INTO os_historico (os, quando, autor, evento, de, para, detalhe) VALUES (?,?,?,?,?,?,?)",
                    (int(r[2]), nucleo.agora(), autor, "Checklist " + ("aprovado" if estado == "aprovado" else "devolvido"), r[0], estado, (f"nº {resposta_id}" + (f" · {motivo}" if motivo else ""))))


# ------------------------------ o link por OS ------------------------------
def _os_do_link(con, numero: int) -> dict:
    cur = con.execute("SELECT numero, status_codigo, cliente_nome, cidade, uf, placa, veiculo, veiculo_id, produto_descricao, descricao, termo FROM os WHERE numero=?", (numero,)); r = cur.fetchone()
    if not r: raise ValueError("OS não existe.")
    return dict(zip([c[0] for c in cur.description], r))


def _tecnico_da_os(con, numero: int):
    r = con.execute("SELECT nome, data_inicial, tecnico_id FROM os_tecnico WHERE os=? AND removido_em IS NULL ORDER BY responsavel DESC, id LIMIT 1", (numero,)).fetchone()
    return {"nome": r[0], "data_inicial": r[1], "tecnico_id": r[2]} if r else None


def link_da_os(con, numero: int):
    """O link VÁLIDO da OS (não usado, não cancelado, não vencido), ou None."""
    cur = con.execute("SELECT token, criado_em, criado_por, expira_em, aberto_em, coalesce(modelo, 'checklist-servico') AS modelo, (SELECT titulo FROM checklist_modelo m WHERE m.slug = coalesce(checklist_link.modelo, 'checklist-servico')) AS modelo_titulo FROM checklist_link WHERE os=? AND usado_em IS NULL AND cancelado_em IS NULL AND expira_em > ? ORDER BY criado_em DESC LIMIT 1",
                      (numero, nucleo.agora())); r = cur.fetchone()
    return dict(zip([c[0] for c in cur.description], r)) if r else None


def gerar_link(con, numero: int, autor: str, horas: int = HORAS_DO_LINK, modelo_slug: str | None = None) -> dict:
    """Gera o link do checklist desta OS, com o TIPO de checklist escolhido (ou o que vale para a OS). Se já há um válido,
    devolve o mesmo (o operador "pega o link"); para trocar o tipo, cancela-se o link e gera-se outro."""
    o = _os_do_link(con, numero)
    if o["status_codigo"] == 18: raise ValueError("A OS está excluída.")
    if not _tecnico_da_os(con, numero): raise ValueError("Agende o técnico na OS antes de gerar o link do checklist.")
    ja = link_da_os(con, numero)
    if ja: return ja
    slug = (modelo_slug or "").strip() or modelo_da_os(con, numero)
    m = con.execute("SELECT titulo FROM checklist_modelo WHERE slug=? AND ativo=1", (slug,)).fetchone()
    if not m: raise ValueError("Tipo de checklist desconhecido ou inativo.")
    token = secrets.token_urlsafe(24); agora = nucleo.agora()
    expira = (datetime.now(timezone.utc) + timedelta(hours=horas)).isoformat(timespec="seconds")
    con.execute("INSERT INTO checklist_link (token, os, criado_em, criado_por, expira_em, modelo) VALUES (?,?,?,?,?,?)", (token, numero, agora, autor, expira, slug))
    con.execute("INSERT INTO os_historico (os, quando, autor, evento, de, para, detalhe) VALUES (?,?,?,?,?,?,?)", (numero, agora, autor, "Link do checklist gerado", None, m[0], f"vale {horas} h"))
    return link_da_os(con, numero)


def cancelar_link(con, numero: int, autor: str) -> None:
    l = link_da_os(con, numero)
    if not l: raise ValueError("Esta OS não tem link válido.")
    con.execute("UPDATE checklist_link SET cancelado_em=?, cancelado_por=? WHERE token=?", (nucleo.agora(), autor, l["token"]))
    con.execute("INSERT INTO os_historico (os, quando, autor, evento, de, para, detalhe) VALUES (?,?,?,?,?,?,?)", (numero, nucleo.agora(), autor, "Link do checklist cancelado", None, None, None))


def abrir_link(con, token: str) -> dict:
    """O que a página do técnico precisa: a OS em poucas linhas, o técnico, a validade e o modelo. Link inválido, vencido,
    usado ou cancelado levanta o MESMO erro (não se conta de fora qual link existiu)."""
    r = con.execute("SELECT os, expira_em, aberto_em, coalesce(modelo, 'checklist-servico') FROM checklist_link WHERE token=? AND usado_em IS NULL AND cancelado_em IS NULL AND expira_em > ?", (token or "", nucleo.agora())).fetchone()
    if not r: raise LookupError("Este link não vale mais.")
    try: m = modelo(con, r[3], so_ativo=False)            # o tipo do link vale mesmo se foi desativado depois de gerado
    except ValueError: m = modelo(con, PADRAO)
    if not r[2]: con.execute("UPDATE checklist_link SET aberto_em=? WHERE token=?", (nucleo.agora(), token))
    o = _os_do_link(con, r[0])
    if o["status_codigo"] == 18: raise LookupError("Este link não vale mais.")
    t = _tecnico_da_os(con, r[0]) or {"nome": "", "data_inicial": None}
    return {"os": {"numero": o["numero"], "servico": o["produto_descricao"], "cliente": o["cliente_nome"], "cidade": "/".join(x for x in (o["cidade"], o["uf"]) if x),
                   "placa": o["placa"], "veiculo": o["veiculo"], "descricao": o["descricao"]},
            "tecnico": t["nome"], "agendada_para": t["data_inicial"], "expira_em": r[1], "modelo": m,
            # 16/12: link novo sobre o mesmo atendimento REABRE a resposta já enviada (a página nasce preenchida)
            "anterior": resposta_aberta(con, o["numero"], m["slug"])}


def responder_pelo_link(con, pasta: str, token: str, valores: dict, arquivos: dict, iniciado_em=None, latitude=None, longitude=None) -> int:
    ctx = abrir_link(con, token)
    numero = ctx["os"]["numero"]; o = _os_do_link(con, numero)
    if ctx.get("anterior"):            # 16/12: já há resposta deste atendimento -- o link novo a CORRIGE, não cria outra
        rid = corrigir(con, pasta, ctx["anterior"]["id"], valores, arquivos, "link:" + (ctx["tecnico"] or "técnico"), link_token=token)
    else:
        rid = registrar(con, pasta, ctx["modelo"]["slug"], o["veiculo_id"], numero, ctx["tecnico"] or "técnico", valores, arquivos, "link:" + (ctx["tecnico"] or "técnico"),
                        iniciado_em, latitude, longitude, origem="link", link_token=token)
    con.execute("UPDATE checklist_link SET usado_em=?, resposta_id=? WHERE token=?", (nucleo.agora(), rid, token))
    return rid


def da_os(con, numero: int) -> list:
    """As respostas da OS, prontas para a ficha: os valores por etapa (rótulo e resposta) e os arquivos de cada etapa."""
    saida = []
    cur = con.execute("""SELECT r.id, r.tecnico, r.iniciado_em, r.enviado_em, r.estado, r.estado_por, r.estado_em, r.estado_motivo, r.por, r.origem, r.latitude, r.longitude, r.modelo,
                                (SELECT titulo FROM checklist_modelo m WHERE m.slug=r.modelo) AS modelo_titulo, r.valores_json, r.campos_json
                         FROM checklist_resposta r WHERE r.numero_os=? ORDER BY r.id DESC""", (str(numero),))
    cols = [c[0] for c in cur.description]
    for linha in cur.fetchall():
        r = dict(zip(cols, linha)); valores = json.loads(r.pop("valores_json")); retrato = r.pop("campos_json")
        # as perguntas são as do DIA da resposta (retrato); resposta antiga, sem retrato, usa o tipo como está hoje
        campos = json.loads(retrato) if retrato else json.loads((con.execute("SELECT campos_json FROM checklist_modelo WHERE slug=?", (r["modelo"],)).fetchone() or
                                                                 con.execute("SELECT campos_json FROM checklist_modelo WHERE slug=?", (PADRAO,)).fetchone())[0])
        arqs = [dict(zip(("id", "campo", "nome", "tipo"), a)) for a in con.execute("SELECT id, campo, nome, tipo FROM checklist_arquivo WHERE resposta_id=? AND substituido_em IS NULL ORDER BY id", (r["id"],))]
        etapas = []
        for c in campos:
            e = next((x for x in etapas if x["titulo"] == c["etapa"]), None)
            if not e: e = {"titulo": c["etapa"], "valores": [], "fotos": [], "assinaturas": []}; etapas.append(e)
            if c["tipo"] in DE_ARQUIVO:
                for a in arqs:
                    if a["campo"] == c["nome"]: e["assinaturas" if c["tipo"] == "assinatura" else "fotos"].append({"id": a["id"], "rotulo": c["rotulo"]})
            else:
                v = valores.get(c["nome"])
                if v not in (None, "", []): e["valores"].append({"rotulo": c["rotulo"], "valor": ", ".join(v) if isinstance(v, list) else str(v)})
        r["etapas"] = etapas; saida.append(r)
    return saida
