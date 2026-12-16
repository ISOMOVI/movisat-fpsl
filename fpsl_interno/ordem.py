"""A Ordem de Serviço do FPSL interno. Versão 2, 14/12/2026 (tarde).

Fonte da forma: a raspagem do hControl (`Raspagem_hControl_Ordem_de_Servico.md`, seção 3.2,
blocos A a M) e o mockup aprovado por ele em 14/12. A OS usa os cadastros que a regulam
(`dominios.py`): Tipo, Problema, Prioridade, Situação e o Status fixo de 18 códigos, COMO SÃO.

Decisões dele que moram aqui:
  · fora da OS: Obra/Imóvel, retenções, Vendedor, Zona/Partição, peso, Locação, Local do
    serviço e veículo na linha do técnico;
  · Comodato e Cobrar são FLAG na linha do item, como no Harmonit;
  · contato e local de prestação ficam GRAVADOS na OS (cópia, não vínculo ao cadastro);
  · Finalizar pede ciência e trava a OS; Reabrir e Excluir pedem a palavra digitada (a tela
    confere) e o motivo; todos podem;
  · a numeração SEGUE a do Harmonit (base em `meta.os_numero_base`), não a faixa 900.000.
Todo gesto grava linha em `os_historico`, com autor e hora. Nada se apaga.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import nucleo

FUSO = ZoneInfo("America/Sao_Paulo")
NOVA, AGENDADO, FINALIZADO, REAGENDADO, FIM_TECNICO, CANC_CONCLUSAO, EXCLUIDO = 2, 1, 4, 7, 10, 14, 18
TRAVADOS = (FINALIZADO, EXCLUIDO)
TIPOS_ANEXO = ("Fotos", "Vídeo", "Ordem de Serviço finalizada", "Assinatura")
NUMERO_BASE_PADRAO = 17236          # último nº do Harmonit no espelho do FPSL em 14/12/2026

ESQUEMA = """
CREATE TABLE IF NOT EXISTS os (
  numero INTEGER PRIMARY KEY, origem TEXT NOT NULL DEFAULT 'manual', termo INTEGER, lote TEXT,
  tipo_id INTEGER NOT NULL, problema_id INTEGER NOT NULL, prioridade_id INTEGER NOT NULL, situacao_id INTEGER,
  status_codigo INTEGER NOT NULL DEFAULT 2,
  produto_codigo TEXT NOT NULL, produto_descricao TEXT NOT NULL,
  descricao TEXT, observacao_interna TEXT, solucao TEXT,
  cliente_chave TEXT, cliente_codigo TEXT, cliente_nome TEXT NOT NULL, cliente_telefone TEXT,
  cep TEXT, cidade TEXT, uf TEXT, endereco TEXT, numero_end TEXT, complemento TEXT, bairro TEXT,
  contato_nome TEXT, contato_telefone TEXT, contato_celular TEXT, contato_email TEXT,
  veiculo_id INTEGER, placa TEXT, veiculo TEXT, ano TEXT, cor TEXT, chassi TEXT,
  solicitado_em TEXT NOT NULL, solicitado_por TEXT NOT NULL, previsao_entrega TEXT,
  fechado_em TEXT, fechado_por TEXT, enviada_em TEXT, enviada_por TEXT);
CREATE TABLE IF NOT EXISTS os_item (
  id INTEGER PRIMARY KEY, os INTEGER NOT NULL REFERENCES os(numero), codigo TEXT NOT NULL, descricao TEXT NOT NULL,
  tipo TEXT NOT NULL DEFAULT 'produto', unidade TEXT NOT NULL DEFAULT 'UN', quantidade REAL NOT NULL DEFAULT 1, valor_cent INTEGER NOT NULL DEFAULT 0,
  comodato INTEGER NOT NULL DEFAULT 0, cobrar INTEGER NOT NULL DEFAULT 0, executado_por TEXT, origem TEXT NOT NULL DEFAULT 'manual',
  termo INTEGER, removido_em TEXT, removido_por TEXT);
CREATE TABLE IF NOT EXISTS os_tecnico (
  id INTEGER PRIMARY KEY, os INTEGER NOT NULL REFERENCES os(numero), tecnico_id INTEGER, nome TEXT NOT NULL,
  data_inicial TEXT, data_final TEXT, status_codigo INTEGER NOT NULL DEFAULT 1, responsavel INTEGER NOT NULL DEFAULT 0,
  finalizado INTEGER NOT NULL DEFAULT 0, removido_em TEXT, removido_por TEXT);
CREATE TABLE IF NOT EXISTS os_equipamento (
  id INTEGER PRIMARY KEY, os INTEGER NOT NULL REFERENCES os(numero), id_aparelho TEXT NOT NULL, placa TEXT, veiculo TEXT,
  instalado_em TEXT, registrado_em TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'a instalar', contrato TEXT,
  removido_em TEXT, removido_por TEXT);
CREATE TABLE IF NOT EXISTS os_anexo (
  id INTEGER PRIMARY KEY, os INTEGER NOT NULL REFERENCES os(numero), tipo TEXT NOT NULL, nome TEXT NOT NULL, mime TEXT,
  bytes INTEGER, caminho TEXT NOT NULL, criado_em TEXT NOT NULL, por TEXT NOT NULL, removido_em TEXT, removido_por TEXT);
CREATE TABLE IF NOT EXISTS os_historico (
  id INTEGER PRIMARY KEY, os INTEGER NOT NULL, quando TEXT NOT NULL, autor TEXT NOT NULL, evento TEXT NOT NULL,
  de TEXT, para TEXT, detalhe TEXT);
CREATE INDEX IF NOT EXISTS os_por_veiculo ON os(veiculo_id);
CREATE INDEX IF NOT EXISTS os_por_abertura ON os(solicitado_em);
CREATE INDEX IF NOT EXISTS os_item_por_os ON os_item(os);
CREATE INDEX IF NOT EXISTS os_tecnico_por_os ON os_tecnico(os);
CREATE INDEX IF NOT EXISTS os_historico_por_os ON os_historico(os);
"""
# Campos que o Salvar aceita, com o rótulo que vai para o histórico.
EDITAVEIS = {"tipo_id": "Tipo", "problema_id": "Problema", "prioridade_id": "Prioridade", "situacao_id": "Situação",
             "produto_codigo": "Produto/Serviço", "produto_descricao": "Produto/Serviço", "descricao": "Descrição",
             "observacao_interna": "Observação interna", "solucao": "Solução técnica",
             "cliente_chave": "Cliente", "cliente_codigo": "Cliente", "cliente_nome": "Cliente", "cliente_telefone": "Telefone do cliente",
             "cep": "CEP", "cidade": "Cidade", "uf": "Estado", "endereco": "Endereço", "numero_end": "Número", "complemento": "Complemento", "bairro": "Bairro",
             "contato_nome": "Contato", "contato_telefone": "Telefone", "contato_celular": "Celular", "contato_email": "E-mail",
             "veiculo_id": "Veículo", "placa": "Placa", "veiculo": "Veículo", "ano": "Ano", "cor": "Cor", "chassi": "Chassi"}
LIMITE = {"descricao": 3000, "observacao_interna": 3000, "solucao": 2000}
DOMINIO = {"tipo_id": ("tipo_os", "Tipo"), "problema_id": ("problema", "Problema"), "prioridade_id": ("prioridade", "Prioridade"), "situacao_id": ("situacao_os", "Situação")}


def preparar(con) -> None:
    """Cria as tabelas. A OS da 1ª versão (tipos e status inventados, 0 linhas em produção) sai da frente, sem apagar."""
    cols = [r[1] for r in con.execute("PRAGMA table_info(os)")]
    if cols and "status_codigo" not in cols:
        for t in ("os_item", "os"):
            con.execute(f"DROP INDEX IF EXISTS {t}_por_veiculo"); con.execute("DROP INDEX IF EXISTS os_por_status")
            con.execute(f"ALTER TABLE {t} RENAME TO {t}_v1_1412")
    con.executescript(ESQUEMA)
    con.execute("INSERT OR IGNORE INTO meta VALUES ('os_numero_base', ?)", (str(NUMERO_BASE_PADRAO),))
    con.commit()


def _proximo(con) -> int:
    base = int(con.execute("SELECT valor FROM meta WHERE chave='os_numero_base'").fetchone()[0])
    return max(base, con.execute("SELECT max(numero) FROM os").fetchone()[0] or 0) + 1


def hist(con, numero, autor, evento, de=None, para=None, detalhe=None) -> None:
    con.execute("INSERT INTO os_historico (os, quando, autor, evento, de, para, detalhe) VALUES (?,?,?,?,?,?,?)",
                (numero, nucleo.agora(), autor, evento, None if de is None else str(de)[:300], None if para is None else str(para)[:300], detalhe))


def _nome(con, tabela, id_):
    if id_ is None: return None
    r = con.execute(f"SELECT descricao FROM {tabela} WHERE {'codigo' if tabela == 'status_os' else 'id'}=?", (id_,)).fetchone()
    return r[0] if r else None


def previsao(con, prioridade_id, desde_iso: str):
    """Abertura + SLA da prioridade. Com "somente dias úteis", sábado e domingo não contam."""
    r = con.execute("SELECT sla_min, somente_dias_uteis FROM prioridade WHERE id=?", (prioridade_id,)).fetchone()
    if not r or not r[0]: return None
    t = datetime.fromisoformat(desde_iso); resta = timedelta(minutes=r[0])
    if not r[1]: return (t + resta).isoformat(timespec="seconds")
    while resta > timedelta(0):
        local = t.astimezone(FUSO)
        if local.weekday() >= 5:
            t = (local.replace(hour=0, minute=0, second=0) + timedelta(days=7 - local.weekday())).astimezone(timezone.utc); continue
        fim_do_dia = (local.replace(hour=0, minute=0, second=0) + timedelta(days=1)).astimezone(timezone.utc)
        passo = min(resta, fim_do_dia - t); t += passo; resta -= passo
    return t.isoformat(timespec="seconds")


def _limpo(dados: dict) -> dict:
    """Só os campos editáveis, texto aparado; vazio vira None."""
    d = {}
    for k in EDITAVEIS:
        if k not in dados: continue
        v = dados[k]
        if isinstance(v, str): v = v.strip() or None
        if k.endswith("_id") and v is not None:
            try: v = int(v)
            except (TypeError, ValueError): raise ValueError(f"{EDITAVEIS[k]}: valor inválido.")
        if k in LIMITE and v and len(v) > LIMITE[k]: raise ValueError(f"{EDITAVEIS[k]}: acima de {LIMITE[k]} caracteres.")
        if k not in LIMITE and isinstance(v, str) and len(v) > 255: raise ValueError(f"{EDITAVEIS[k]}: acima de 255 caracteres.")
        d[k] = v
    if d.get("placa"): d["placa"] = d["placa"].upper()
    if d.get("uf"): d["uf"] = d["uf"].upper()[:2]
    return d


def _conferir_dominios(con, d: dict, antes: dict | None = None) -> None:
    for campo, (tabela, rotulo) in DOMINIO.items():
        if campo not in d or d[campo] is None: continue
        if antes and antes.get(campo) == d[campo]: continue          # o que já estava na OS não se reconfere (pode ter sido inativado depois)
        r = con.execute(f"SELECT ativo FROM {tabela} WHERE id=?", (d[campo],)).fetchone()
        if not r: raise ValueError(f"{rotulo} não existe no cadastro.")
        if not r[0]: raise ValueError(f"{rotulo} está inativo no cadastro.")


def _obrigatorios(d: dict) -> None:
    falta = [r for c, r in (("tipo_id", "Tipo"), ("problema_id", "Problema"), ("prioridade_id", "Prioridade"), ("produto_codigo", "Produto/Serviço"), ("cliente_nome", "Cliente")) if not d.get(c)]
    if falta: raise ValueError("Falta preencher: " + ", ".join(falta) + ".")


def criar(con, dados: dict, autor: str, origem: str = "manual", termo=None, lote=None) -> int:
    """A OS aberta à mão só aceita cadastro ATIVO (é o que a tela oferece). A que nasce do termo usa os tipos que as
    regras da Operações fixam -- e vários deles estão inativos na tela (5 de 28 ativos); ali basta existir."""
    d = _limpo(dados); _obrigatorios(d)
    if origem == "manual": _conferir_dominios(con, d)
    else:
        for campo, (tabela, rotulo) in DOMINIO.items():
            if d.get(campo) is not None and not con.execute(f"SELECT 1 FROM {tabela} WHERE id=?", (d[campo],)).fetchone():
                raise ValueError(f"{rotulo} {d[campo]} não existe no cadastro.")
    d.setdefault("produto_descricao", d["produto_codigo"])
    n = _proximo(con); agora = nucleo.agora()
    d.update(numero=n, origem=origem, termo=termo, lote=lote, status_codigo=NOVA, solicitado_em=agora, solicitado_por=autor,
             previsao_entrega=previsao(con, d["prioridade_id"], agora))
    con.execute(f"INSERT INTO os ({', '.join(d)}) VALUES ({', '.join('?' * len(d))})", list(d.values()))
    hist(con, n, autor, "OS criada", para="Nova", detalhe=f"termo {termo}" if termo else "aberta à mão")
    return n


def ler(con, numero: int) -> dict:
    cur = con.execute("SELECT * FROM os WHERE numero=?", (numero,)); r = cur.fetchone()
    if not r: raise ValueError("OS não existe.")
    return dict(zip([c[0] for c in cur.description], r))


def _aberta(con, numero: int, gesto: str = "alterar") -> dict:
    o = ler(con, numero)
    if o["status_codigo"] == FINALIZADO: raise ValueError(f"A OS está finalizada: reabra antes de {gesto}.")
    if o["status_codigo"] == EXCLUIDO: raise ValueError("A OS está excluída.")
    return o


def salvar(con, numero: int, dados: dict, autor: str) -> list:
    """O botão Salvar: grava só o que mudou e registra cada campo no histórico. Devolve os rótulos alterados."""
    o = _aberta(con, numero); d = _limpo(dados)
    mudou = {k: v for k, v in d.items() if o.get(k) != v}
    if not mudou: return []
    _obrigatorios({**o, **mudou}); _conferir_dominios(con, mudou, o)
    if "prioridade_id" in mudou: mudou["previsao_entrega"] = previsao(con, mudou["prioridade_id"], o["solicitado_em"])
    con.execute(f"UPDATE os SET {', '.join(k + '=?' for k in mudou)} WHERE numero=?", list(mudou.values()) + [numero])
    rotulos = []
    for k, v in mudou.items():
        if k == "previsao_entrega" or k in ("produto_descricao", "cliente_codigo", "cliente_chave", "veiculo_id"): continue
        if k in DOMINIO: de, para = _nome(con, DOMINIO[k][0], o[k]), _nome(con, DOMINIO[k][0], v)
        else: de, para = o[k], v
        hist(con, numero, autor, EDITAVEIS[k], de=de, para=para); rotulos.append(EDITAVEIS[k])
    return rotulos


def _status(con, numero, codigo, autor, evento, detalhe=None):
    de = con.execute("SELECT status_codigo FROM os WHERE numero=?", (numero,)).fetchone()[0]
    if de != codigo: con.execute("UPDATE os SET status_codigo=? WHERE numero=?", (codigo, numero))
    hist(con, numero, autor, evento, de=_nome(con, "status_os", de), para=_nome(con, "status_os", codigo), detalhe=detalhe)


# ------------------------------- itens -------------------------------
def _cent(v) -> int:
    try: c = int(v or 0)
    except (TypeError, ValueError): raise ValueError("Valor inválido.")
    if c < 0: raise ValueError("Valor inválido.")
    return c


def _qtd(v) -> float:
    try: q = float(v if v not in (None, "") else 1)
    except (TypeError, ValueError): raise ValueError("Quantidade inválida.")
    if q <= 0: raise ValueError("Quantidade inválida.")
    return q


def por_item(con, numero: int, d: dict, autor: str, origem: str = "manual", termo=None) -> int:
    _aberta(con, numero, "mexer nos itens")
    codigo, desc = str(d.get("codigo") or "").strip(), str(d.get("descricao") or "").strip()
    if not codigo or not desc: raise ValueError("Falta o item (código e descrição).")
    i = con.execute("INSERT INTO os_item (os, codigo, descricao, tipo, unidade, quantidade, valor_cent, comodato, cobrar, executado_por, origem, termo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (numero, codigo, desc, "servico" if str(d.get("tipo") or "").lower().startswith("serv") else "produto", (str(d.get("unidade") or "UN").strip().upper() or "UN")[:12], _qtd(d.get("quantidade")), _cent(d.get("valor_cent")),
                     int(bool(d.get("comodato"))), int(bool(d.get("cobrar"))), (d.get("executado_por") or None), origem, termo)).lastrowid
    hist(con, numero, autor, "Item incluído", para=f"{codigo} · {desc}")
    return i


def _item(con, numero, item_id):
    cur = con.execute("SELECT * FROM os_item WHERE id=? AND os=? AND removido_em IS NULL", (item_id, numero)); r = cur.fetchone()
    if not r: raise ValueError("Item não existe nesta OS.")
    return dict(zip([c[0] for c in cur.description], r))


def editar_item(con, numero: int, item_id: int, d: dict, autor: str) -> None:
    """As flags Comodato e Cobrar, a quantidade, o valor e quem executou."""
    _aberta(con, numero, "mexer nos itens"); it = _item(con, numero, item_id)
    novo = {}
    if "comodato" in d: novo["comodato"] = int(bool(d["comodato"]))
    if "cobrar" in d: novo["cobrar"] = int(bool(d["cobrar"]))
    if "quantidade" in d: novo["quantidade"] = _qtd(d["quantidade"])
    if "valor_cent" in d: novo["valor_cent"] = _cent(d["valor_cent"])
    if "executado_por" in d: novo["executado_por"] = (d["executado_por"] or None)
    novo = {k: v for k, v in novo.items() if it[k] != v}
    if not novo: return
    con.execute(f"UPDATE os_item SET {', '.join(k + '=?' for k in novo)} WHERE id=?", list(novo.values()) + [item_id])
    rot = {"comodato": "Comodato", "cobrar": "Cobrar", "quantidade": "Quantidade", "valor_cent": "Valor", "executado_por": "Executado por"}
    sn = lambda k, v: ("sim" if v else "não") if k in ("comodato", "cobrar") else v
    for k, v in novo.items():
        hist(con, numero, autor, "Item alterado", de=sn(k, it[k]), para=sn(k, v), detalhe=f"{it['codigo']} · {rot[k]}")


def tirar_item(con, numero: int, item_id: int, autor: str) -> None:
    _aberta(con, numero, "mexer nos itens"); it = _item(con, numero, item_id)
    con.execute("UPDATE os_item SET removido_em=?, removido_por=? WHERE id=?", (nucleo.agora(), autor, item_id))
    hist(con, numero, autor, "Item tirado", de=f"{it['codigo']} · {it['descricao']}")


# ------------------------------ técnicos ------------------------------
def _tecnico(con, numero, tid):
    cur = con.execute("SELECT * FROM os_tecnico WHERE id=? AND os=? AND removido_em IS NULL", (tid, numero)); r = cur.fetchone()
    if not r: raise ValueError("Técnico não está nesta OS.")
    return dict(zip([c[0] for c in cur.description], r))


def _data_hora(v, rotulo="Data"):
    v = (v or "").strip()
    if not v: return None
    try: datetime.fromisoformat(v)
    except ValueError: raise ValueError(f"{rotulo} inválida.")
    return v[:16]


def agendar_tecnico(con, numero: int, d: dict, autor: str) -> int:
    o = _aberta(con, numero, "agendar")
    nome = str(d.get("nome") or "").strip()
    if not nome: raise ValueError("Falta o técnico.")
    quando = _data_hora(d.get("data_inicial"), "Data inicial")
    tem = con.execute("SELECT count(*) FROM os_tecnico WHERE os=? AND removido_em IS NULL", (numero,)).fetchone()[0]
    resp = int(bool(d.get("responsavel"))) or int(tem == 0)          # o primeiro técnico é o responsável
    if resp: con.execute("UPDATE os_tecnico SET responsavel=0 WHERE os=?", (numero,))
    tid = con.execute("INSERT INTO os_tecnico (os, tecnico_id, nome, data_inicial, status_codigo, responsavel) VALUES (?,?,?,?,?,?)",
                      (numero, d.get("tecnico_id"), nome, quando, AGENDADO if quando else 0, resp)).lastrowid
    if quando: _status(con, numero, AGENDADO, autor, "Técnico agendado", detalhe=f"{nome} · {quando.replace('T', ' ')}")
    else: hist(con, numero, autor, "Técnico atribuído", para=nome)          # sem data não é agendamento: o status da OS não muda
    return tid


def reagendar_tecnico(con, numero: int, tid: int, d: dict, autor: str) -> None:
    _aberta(con, numero, "reagendar"); t = _tecnico(con, numero, tid)
    quando = _data_hora(d.get("data_inicial"), "Data inicial")
    if not quando: raise ValueError("Falta a nova data.")
    con.execute("UPDATE os_tecnico SET data_inicial=?, data_final=NULL, finalizado=0, status_codigo=? WHERE id=?", (quando, REAGENDADO, tid))
    _status(con, numero, REAGENDADO, autor, "Técnico reagendado", detalhe=f"{t['nome']} · {(t['data_inicial'] or 'sem data').replace('T', ' ')} → {quando.replace('T', ' ')}")


def status_tecnico(con, numero: int, tid: int, codigo: int, autor: str) -> None:
    _aberta(con, numero); t = _tecnico(con, numero, tid)
    r = con.execute("SELECT descricao, aplica_tecnico FROM status_os WHERE codigo=?", (codigo,)).fetchone()
    if not r or not r[1]: raise ValueError("Este status não é de técnico.")
    con.execute("UPDATE os_tecnico SET status_codigo=? WHERE id=?", (codigo, tid))
    _status(con, numero, codigo, autor, "Status do técnico", detalhe=t["nome"])


def finalizar_tecnico(con, numero: int, tid: int, autor: str) -> None:
    _aberta(con, numero); t = _tecnico(con, numero, tid)
    if t["finalizado"]: return
    con.execute("UPDATE os_tecnico SET finalizado=1, data_final=?, status_codigo=? WHERE id=?", (nucleo.agora(), FIM_TECNICO, tid))
    _status(con, numero, FIM_TECNICO, autor, "Técnico finalizado", detalhe=t["nome"])


def tirar_tecnico(con, numero: int, tid: int, autor: str) -> None:
    _aberta(con, numero); t = _tecnico(con, numero, tid)
    con.execute("UPDATE os_tecnico SET removido_em=?, removido_por=?, responsavel=0 WHERE id=?", (nucleo.agora(), autor, tid))
    hist(con, numero, autor, "Técnico tirado", de=t["nome"])


# ---------------------------- equipamentos ----------------------------
def _equip(con, numero, eid):
    cur = con.execute("SELECT * FROM os_equipamento WHERE id=? AND os=? AND removido_em IS NULL", (eid, numero)); r = cur.fetchone()
    if not r: raise ValueError("Equipamento não está nesta OS.")
    return dict(zip([c[0] for c in cur.description], r))


def por_equipamento(con, numero: int, d: dict, autor: str) -> int:
    o = _aberta(con, numero, "mexer nos equipamentos")
    ap = str(d.get("id_aparelho") or "").strip()
    if not ap: raise ValueError("Falta o Id do equipamento.")
    eid = con.execute("INSERT INTO os_equipamento (os, id_aparelho, placa, veiculo, instalado_em, registrado_em, status, contrato) VALUES (?,?,?,?,?,?,?,?)",
                      (numero, ap, (d.get("placa") or o["placa"] or None), (d.get("veiculo") or o["veiculo"] or None), _data_hora(d.get("instalado_em"), "Data da instalação"),
                       nucleo.agora(), "instalado" if d.get("instalado_em") else "a instalar", str(d.get("contrato") or o["termo"] or "") or None)).lastrowid
    hist(con, numero, autor, "Equipamento adicionado", para=ap)
    return eid


def instalar_equipamento(con, numero: int, eid: int, autor: str) -> None:
    _aberta(con, numero, "mexer nos equipamentos"); e = _equip(con, numero, eid)
    con.execute("UPDATE os_equipamento SET status='instalado', instalado_em=? WHERE id=?", (nucleo.agora(), eid))
    hist(con, numero, autor, "Equipamento instalado", de=e["status"], para="instalado", detalhe=e["id_aparelho"])


def trocar_equipamento(con, numero: int, eid: int, novo_id: str, autor: str) -> int:
    _aberta(con, numero, "mexer nos equipamentos"); e = _equip(con, numero, eid)
    novo_id = (novo_id or "").strip()
    if not novo_id: raise ValueError("Falta o Id do equipamento que entra.")
    con.execute("UPDATE os_equipamento SET status='trocado' WHERE id=?", (eid,))
    nid = con.execute("INSERT INTO os_equipamento (os, id_aparelho, placa, veiculo, registrado_em, status, contrato) VALUES (?,?,?,?,?,?,?)",
                      (numero, novo_id, e["placa"], e["veiculo"], nucleo.agora(), "a instalar", e["contrato"])).lastrowid
    hist(con, numero, autor, "Equipamento trocado", de=e["id_aparelho"], para=novo_id)
    return nid


def desinstalar_equipamento(con, numero: int, eid: int, autor: str) -> None:
    _aberta(con, numero, "mexer nos equipamentos"); e = _equip(con, numero, eid)
    con.execute("UPDATE os_equipamento SET status='desinstalado' WHERE id=?", (eid,))
    hist(con, numero, autor, "Equipamento desinstalado", de=e["status"], para="desinstalado", detalhe=e["id_aparelho"])


# ------------------------------- anexos -------------------------------
def por_anexo(con, numero: int, tipo: str, nome: str, mime: str, tamanho: int, caminho: str, autor: str) -> int:
    ler(con, numero)                                       # anexo entra mesmo com a OS finalizada (a "OS finalizada" assinada é anexo)
    if tipo not in TIPOS_ANEXO: raise ValueError("Tipo de anexo desconhecido.")
    aid = con.execute("INSERT INTO os_anexo (os, tipo, nome, mime, bytes, caminho, criado_em, por) VALUES (?,?,?,?,?,?,?,?)",
                      (numero, tipo, nome[:200], mime, tamanho, caminho, nucleo.agora(), autor)).lastrowid
    hist(con, numero, autor, "Anexo incluído", para=f"{tipo} · {nome[:120]}")
    return aid


def tirar_anexo(con, numero: int, aid: int, autor: str) -> None:
    _aberta(con, numero)
    r = con.execute("SELECT nome FROM os_anexo WHERE id=? AND os=? AND removido_em IS NULL", (aid, numero)).fetchone()
    if not r: raise ValueError("Anexo não existe nesta OS.")
    con.execute("UPDATE os_anexo SET removido_em=?, removido_por=? WHERE id=?", (nucleo.agora(), autor, aid))
    hist(con, numero, autor, "Anexo tirado", de=r[0])


# ------------------------ finalizar · reabrir · excluir ------------------------
def finalizar(con, numero: int, autor: str, solucao: str | None = None) -> None:
    o = _aberta(con, numero, "finalizar")
    sol = (solucao if solucao is not None else o["solucao"] or "").strip()
    if not sol: raise ValueError("Finalizar pede a solução técnica.")
    if len(sol) > LIMITE["solucao"]: raise ValueError("Solução técnica: acima de 2000 caracteres.")
    con.execute("UPDATE os SET solucao=?, fechado_em=?, fechado_por=? WHERE numero=?", (sol, nucleo.agora(), autor, numero))
    _status(con, numero, FINALIZADO, autor, "OS finalizada")


def marcar_enviada(con, numero: int, autor: str, por_onde: str, destino: str) -> None:
    ler(con, numero)
    con.execute("UPDATE os SET enviada_em=?, enviada_por=? WHERE numero=?", (nucleo.agora(), autor, numero))
    hist(con, numero, autor, "OS enviada ao cliente", para=destino, detalhe=por_onde)


def reabrir(con, numero: int, motivo: str, autor: str) -> None:
    o = ler(con, numero)
    if o["status_codigo"] != FINALIZADO: raise ValueError("Só se reabre OS finalizada.")
    if not (motivo or "").strip(): raise ValueError("Reabrir pede o motivo.")
    con.execute("UPDATE os SET fechado_em=NULL, fechado_por=NULL WHERE numero=?", (numero,))
    _status(con, numero, CANC_CONCLUSAO, autor, "OS reaberta", detalhe=motivo.strip()[:300])


def excluir(con, numero: int, motivo: str, autor: str) -> None:
    o = ler(con, numero)
    if o["status_codigo"] == EXCLUIDO: return
    if not (motivo or "").strip(): raise ValueError("Excluir pede o motivo.")
    _status(con, numero, EXCLUIDO, autor, "OS excluída", detalhe=motivo.strip()[:300])       # a OS fica; só muda de status


# ------------------------------- leitura -------------------------------
def _linhas(cur) -> list:
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def ficha(con, numero: int) -> dict:
    o = ler(con, numero)
    o.update(tipo=_nome(con, "tipo_os", o["tipo_id"]), problema=_nome(con, "problema", o["problema_id"]), prioridade=_nome(con, "prioridade", o["prioridade_id"]),
             situacao=_nome(con, "situacao_os", o["situacao_id"]), status=_nome(con, "status_os", o["status_codigo"]), prazo=prazo_de(o))
    itens = _linhas(con.execute("SELECT id, codigo, descricao, tipo, unidade, quantidade, valor_cent, comodato, cobrar, executado_por, origem, termo FROM os_item WHERE os=? AND removido_em IS NULL ORDER BY id", (numero,)))
    return {"os": o, "itens": itens,
            "total_cent": sum(round(i["quantidade"] * i["valor_cent"]) for i in itens),
            "total_cobrar_cent": sum(round(i["quantidade"] * i["valor_cent"]) for i in itens if i["cobrar"]),
            "tecnicos": _linhas(con.execute("SELECT t.id, t.tecnico_id, t.nome, t.data_inicial, t.data_final, t.status_codigo, s.descricao AS status, t.responsavel, t.finalizado FROM os_tecnico t LEFT JOIN status_os s ON s.codigo=t.status_codigo WHERE t.os=? AND t.removido_em IS NULL ORDER BY t.id", (numero,))),
            "equipamentos": _linhas(con.execute("SELECT id, id_aparelho, placa, veiculo, instalado_em, registrado_em, status, contrato FROM os_equipamento WHERE os=? AND removido_em IS NULL ORDER BY id", (numero,))),
            "anexos": _linhas(con.execute("SELECT id, tipo, nome, mime, bytes, criado_em, por FROM os_anexo WHERE os=? AND removido_em IS NULL ORDER BY id", (numero,))),
            "historico": _linhas(con.execute("SELECT quando, autor, evento, de, para, detalhe FROM os_historico WHERE os=? ORDER BY id DESC", (numero,)))}


def prazo_de(o: dict, agora: str | None = None) -> str:
    if o["status_codigo"] == FINALIZADO: return "finalizada"
    if o["status_codigo"] == EXCLUIDO: return "excluida"
    if not o.get("previsao_entrega"): return "no_prazo"
    return "no_prazo" if o["previsao_entrega"] >= (agora or nucleo.agora()) else "em_atraso"


def _dia(d: str, fim: bool = False) -> str:
    """Data local (AAAA-MM-DD) -> instante UTC do começo (ou do fim) daquele dia em São Paulo."""
    try: t = datetime.fromisoformat(d[:10]).replace(tzinfo=FUSO)
    except ValueError: raise ValueError("Data inválida no filtro.")
    return (t + timedelta(days=1 if fim else 0)).astimezone(timezone.utc).isoformat(timespec="seconds")


def filtro(f: dict):
    """Os filtros da Lista (raspagem 3.1) e da Consulta (4), numa cláusula só. Devolve (where, args)."""
    w, a = ["1=1"], []
    g = lambda k: str(f.get(k) or "").strip()
    gosta = lambda col, v: (w.append(f"upper(coalesce({col},'')) LIKE ?"), a.append("%" + v.upper() + "%"))
    if g("abertura_de"): w.append("o.solicitado_em >= ?"); a.append(_dia(g("abertura_de")))
    if g("abertura_ate"): w.append("o.solicitado_em < ?"); a.append(_dia(g("abertura_ate"), True))
    if g("fechamento_de"): w.append("o.fechado_em >= ?"); a.append(_dia(g("fechamento_de")))
    if g("fechamento_ate"): w.append("o.fechado_em < ?"); a.append(_dia(g("fechamento_ate"), True))
    if g("cliente_codigo"): w.append("o.cliente_codigo = ?"); a.append(g("cliente_codigo"))
    if g("cliente"): w.append("(upper(o.cliente_nome) LIKE ? OR o.cliente_chave LIKE ?)"); a += ["%" + g("cliente").upper() + "%", "%" + "".join(c for c in g("cliente") if c.isdigit()) + "%" if any(c.isdigit() for c in g("cliente")) else "\x00"]
    if g("contato"): gosta("o.contato_nome", g("contato"))
    if g("numero"): w.append("cast(o.numero AS TEXT) LIKE ?"); a.append(g("numero") + "%")
    for k in ("tipo_id", "problema_id", "prioridade_id", "situacao_id", "status_codigo"):
        if g(k): w.append(f"o.{k} = ?"); a.append(int(g(k)))
    if g("produto"): w.append("(upper(o.produto_codigo) LIKE ? OR upper(o.produto_descricao) LIKE ?)"); a += ["%" + g("produto").upper() + "%"] * 2
    if g("material"):
        w.append("EXISTS (SELECT 1 FROM os_item i WHERE i.os=o.numero AND i.removido_em IS NULL AND (upper(i.codigo) LIKE ? OR upper(i.descricao) LIKE ?))"); a += ["%" + g("material").upper() + "%"] * 2
    tec = []
    if g("tecnico"): tec.append("upper(t.nome) LIKE ?"); a.append("%" + g("tecnico").upper() + "%")
    if g("status_tecnico"): tec.append("t.status_codigo = ?"); a.append(int(g("status_tecnico")))
    if g("agendamento_de"): tec.append("t.data_inicial >= ?"); a.append(g("agendamento_de")[:10])
    if g("agendamento_ate"): tec.append("t.data_inicial < ?"); a.append(g("agendamento_ate")[:10] + "U")
    if tec: w.append("EXISTS (SELECT 1 FROM os_tecnico t WHERE t.os=o.numero AND t.removido_em IS NULL AND " + " AND ".join(tec) + ")")
    if g("placa"): w.append("replace(replace(upper(coalesce(o.placa,'')),' ',''),'-','') LIKE ?"); a.append("%" + "".join(c for c in g("placa").upper() if c.isalnum()) + "%")
    if g("placa_oficina"):
        w.append("EXISTS (SELECT 1 FROM os_equipamento e WHERE e.os=o.numero AND e.removido_em IS NULL AND replace(replace(upper(coalesce(e.placa,'')),' ',''),'-','') LIKE ?)")
        a.append("%" + "".join(c for c in g("placa_oficina").upper() if c.isalnum()) + "%")
    if g("cidade"): gosta("o.cidade", g("cidade"))
    if g("uf"): w.append("upper(coalesce(o.uf,'')) = ?"); a.append(g("uf").upper())
    if g("termo"): w.append("o.termo = ?"); a.append(int(g("termo")))
    if not g("status_codigo"): w.append(f"o.status_codigo <> {EXCLUIDO}")          # excluída só aparece quando pedida pelo status
    return " AND ".join(w), a


BASE = """FROM os o LEFT JOIN tipo_os tp ON tp.id=o.tipo_id LEFT JOIN problema pb ON pb.id=o.problema_id LEFT JOIN prioridade pr ON pr.id=o.prioridade_id
          LEFT JOIN situacao_os si ON si.id=o.situacao_id LEFT JOIN status_os st ON st.codigo=o.status_codigo"""
PRAZO_SQL = {"no_prazo": f"o.status_codigo NOT IN ({FINALIZADO},{EXCLUIDO}) AND (o.previsao_entrega IS NULL OR o.previsao_entrega >= ?)",
             "em_atraso": f"o.status_codigo NOT IN ({FINALIZADO},{EXCLUIDO}) AND o.previsao_entrega < ?", "finalizadas": f"o.status_codigo = {FINALIZADO}"}


def listar(con, f: dict, prazo: str = "", limite: int = 300, com_itens: bool = False) -> dict:
    w, a = filtro(f); agora = nucleo.agora()
    conta = {"todas": con.execute(f"SELECT count(*) {BASE} WHERE {w}", a).fetchone()[0]}
    for k, sql in PRAZO_SQL.items():
        conta[k] = con.execute(f"SELECT count(*) {BASE} WHERE {w} AND {sql}", a + ([agora] if "?" in sql else [])).fetchone()[0]
    if prazo in PRAZO_SQL: w += " AND " + PRAZO_SQL[prazo]; a = a + ([agora] if "?" in PRAZO_SQL[prazo] else [])
    itens = _linhas(con.execute(f"""SELECT o.numero, o.solicitado_em, o.fechado_em, o.previsao_entrega, o.cliente_codigo, o.cliente_nome, o.descricao, o.origem, o.termo, o.placa,
        o.produto_codigo, o.produto_descricao, o.status_codigo, tp.descricao AS tipo, pb.descricao AS problema, pr.descricao AS prioridade, si.descricao AS situacao, st.descricao AS status,
        (SELECT t.nome FROM os_tecnico t WHERE t.os=o.numero AND t.removido_em IS NULL ORDER BY t.responsavel DESC, t.id LIMIT 1) AS responsavel
        {BASE} WHERE {w} ORDER BY o.numero DESC LIMIT ?""", a + [limite]))
    for o in itens:
        o["prazo"] = prazo_de(o, agora)
        if com_itens:
            o["itens"] = _linhas(con.execute("SELECT codigo, descricao, quantidade, CASE WHEN tipo='servico' THEN 'Serviços' ELSE 'Produtos' END AS tipo FROM os_item WHERE os=? AND removido_em IS NULL ORDER BY id", (o["numero"],)))
    return {"contagem": conta, "total": conta.get(prazo, conta["todas"]) if prazo in PRAZO_SQL else conta["todas"], "itens": itens, "agora": agora}


def visao(con, qual: str, f: dict) -> list:
    """As visões da Consulta (raspagem, 4): por produto/serviço, por material/serviço, por técnico e por hora."""
    w, a = filtro(f)
    if qual == "produto":
        return _linhas(con.execute(f"SELECT o.produto_codigo AS codigo, o.produto_descricao AS descricao, count(*) AS quantidade {BASE} WHERE {w} GROUP BY 1, 2 ORDER BY 3 DESC, 2", a))
    if qual == "material":
        return _linhas(con.execute(f"""SELECT i.codigo, i.descricao, count(DISTINCT o.numero) AS quantidade, sum(i.quantidade) AS quantidade_materiais, NULL AS valor_custo_cent,
            sum(round(i.quantidade * i.valor_cent)) AS valor_total_cent {BASE} JOIN os_item i ON i.os=o.numero AND i.removido_em IS NULL WHERE {w} GROUP BY 1, 2 ORDER BY 3 DESC, 2""", a))
    if qual == "tecnico":
        return _linhas(con.execute(f"""SELECT t.tecnico_id AS codigo, t.nome AS descricao, count(DISTINCT o.numero) AS quantidade {BASE} JOIN os_tecnico t ON t.os=o.numero AND t.removido_em IS NULL
            WHERE {w} GROUP BY 1, 2 ORDER BY 3 DESC, 2""", a))
    if qual == "hora":
        linhas = _linhas(con.execute(f"""SELECT o.cliente_nome, o.numero, t.data_inicial, o.fechado_em, t.data_final AS finalizacao_tecnico, t.nome AS tecnico {BASE}
            JOIN os_tecnico t ON t.os=o.numero AND t.removido_em IS NULL WHERE {w} ORDER BY o.cliente_nome, o.numero""", a))
        for l in linhas:
            l["total_min"] = None
            if l["data_inicial"] and l["finalizacao_tecnico"]:
                ini = datetime.fromisoformat(l["data_inicial"]); fim = datetime.fromisoformat(l["finalizacao_tecnico"])
                if ini.tzinfo is None: ini = ini.replace(tzinfo=FUSO)
                l["total_min"] = max(0, int((fim - ini).total_seconds() // 60))
        return linhas
    raise ValueError("Visão desconhecida.")
