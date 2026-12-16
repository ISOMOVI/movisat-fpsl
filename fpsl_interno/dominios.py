"""Os cadastros que REGULAM a OS: Prioridade, Problema, Tipo, Situação e Status. 14/12/2026.

Fonte da forma: a raspagem do hControl de 10/12 (`Raspagem_hControl_Ordem_de_Servico.md`,
seções 2.1 a 2.6). Fonte dos registros: a leitura única do Harmonit de 14/12
(`semente_dominios.json`), com os MESMOS ids -- a OS de lá e a daqui falam do mesmo
tipo, problema, prioridade e situação. Registro novo nasce de 1.000.000 em diante,
para nunca colidir com id do Harmonit.

Regras que vêm da tela de lá:
  · Prioridade: SLA, Limite e SLA da OS em horas e minutos; "somente dias úteis".
  · Problema: o CÓDIGO é informado por quem cadastra, e é único.
  · Tipo: o código é sequencial e não se edita; tipo DE SISTEMA só muda o "Ativo".
  · Situação é etapa do processo (livre); Status é lista fixa de 18 códigos, sem cadastro.
🚨 Nada se apaga: o histórico usa registro inativo (5 de 28 tipos estão ativos, e as OS
antigas usam os outros). Em vez de excluir, inativa-se.
"""
import json, os
from . import nucleo

PRIMEIRO_ID_NOSSO = 1_000_000
ESQUEMA = """
CREATE TABLE IF NOT EXISTS prioridade (
  id INTEGER PRIMARY KEY, descricao TEXT NOT NULL, sla_min INTEGER NOT NULL DEFAULT 0, limite_min INTEGER NOT NULL DEFAULT 0,
  sla_os_min INTEGER NOT NULL DEFAULT 0, somente_dias_uteis INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS problema (
  id INTEGER PRIMARY KEY, codigo INTEGER NOT NULL UNIQUE, descricao TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS tipo_os (
  id INTEGER PRIMARY KEY, codigo INTEGER NOT NULL UNIQUE, descricao TEXT NOT NULL, gera_financeiro INTEGER NOT NULL DEFAULT 0,
  modalidade TEXT, sistema INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS situacao_os (
  id INTEGER PRIMARY KEY, descricao TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS status_os (
  codigo INTEGER PRIMARY KEY, descricao TEXT NOT NULL, aplica_tecnico INTEGER NOT NULL DEFAULT 0);
"""
# A lista fixa do hControl (raspagem, 2.6): código, nome, também é status do técnico.
STATUS = [(1, "Agendado", 1), (2, "Nova", 0), (3, "Despachado", 1), (4, "Finalizado", 0), (5, "A Caminho", 1), (6, "Atendendo", 1),
          (7, "Reagendado", 1), (8, "Entregue", 0), (9, "Iniciada", 1), (10, "Finalização do Técnico", 1), (11, "Entrega Cancelada", 0),
          (12, "Fechamento Parcial", 0), (13, "Cancelamento de Fechamento", 0), (14, "Cancelamento da Conclusão", 0),
          (15, "Cancelamento da Conclusão do Técnico", 1), (16, "Visualizada pelo Técnico", 0), (17, "Finalização sem Sucesso do Técnico", 1),
          (18, "Excluído", 0)]
# 🚨 A API do Harmonit devolve `ativo: false` nos 28 tipos (medido em 14/12): o campo não
# presta. Quem diz quais estão ativos é a TELA (raspagem de 10/12, 2.3): estes cinco.
TIPOS_ATIVOS_NA_TELA = {2, 1782, 1783, 1784, 1785}   # Contrato · Demanda Interna · Solicitação de Cliente · Ordem de Serviço · Teste ou Treinamento
TABELA = {"prioridade": "prioridade", "problema": "problema", "tipo": "tipo_os", "situacao": "situacao_os", "status": "status_os"}
ORDEM = {"prioridade": "sla_min DESC, id", "problema": "descricao", "tipo": "codigo", "situacao": "ordem, id", "status": "codigo"}


def _minutos(hhmm) -> int:
    """'48.00' / '12:30' / 48 -> minutos. O Harmonit devolve horas.minutos como texto."""
    s = str(hhmm if hhmm is not None else "0").replace(":", ".").strip() or "0"
    h, _, m = s.partition(".")
    return int(h or 0) * 60 + int((m or "0")[:2] or 0)


def preparar(con, semente: str | None = None) -> None:
    con.executescript(ESQUEMA)
    if not con.execute("SELECT 1 FROM status_os").fetchone():
        con.executemany("INSERT INTO status_os VALUES (?,?,?)", STATUS)
    if not con.execute("SELECT 1 FROM tipo_os").fetchone():          # a semente só entra em banco vazio: nunca desfaz edição
        d = json.load(open(semente or os.path.join(os.path.dirname(__file__), "semente_dominios.json"), encoding="utf-8"))
        for p in d.get("prioridade", []):
            con.execute("INSERT OR IGNORE INTO prioridade VALUES (?,?,?,?,?,?,1)", (p["id"], p["descricao"], _minutos(p.get("sla")), _minutos(p.get("limite")),
                        _minutos(p.get("slaOrdemServico")), int(bool(p.get("somenteDiasUteis")))))
        for p in d.get("problema", []):
            con.execute("INSERT OR IGNORE INTO problema VALUES (?,?,?,?)", (p["id"], p["codigo"], p["descricao"], int(bool(p.get("status", True)))))
        for i, s in enumerate(d.get("situacao", [])):
            con.execute("INSERT OR IGNORE INTO situacao_os VALUES (?,?,?,1)", (s["id"], s["descricao"], (i + 1) * 10))
        for t in d.get("tipo", []):
            con.execute("INSERT OR IGNORE INTO tipo_os VALUES (?,?,?,?,?,?,?)", (t["id"], t["codigo"], t["descricao"], int(bool(t.get("geraFinanceiro"))),
                        t.get("tpModalidade"), int(t.get("empresaId") == 0), int(t["id"] in TIPOS_ATIVOS_NA_TELA)))
    con.commit()


def listar(con, qual: str, so_ativos: bool = False) -> list:
    if qual not in TABELA: raise ValueError("Cadastro desconhecido.")
    t = TABELA[qual]
    filtro = " WHERE ativo=1" if so_ativos and qual != "status" else ""
    cur = con.execute(f"SELECT * FROM {t}{filtro} ORDER BY {ORDEM[qual]}")
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _novo_id(con, tabela) -> int:
    return max(PRIMEIRO_ID_NOSSO, (con.execute(f"SELECT max(id) FROM {tabela}").fetchone()[0] or 0) + 1)


def _texto(d, campo="descricao") -> str:
    v = (d.get(campo) or "").strip()
    if not v: raise ValueError("Falta a descrição.")
    if len(v) > 120: raise ValueError("Descrição acima de 120 caracteres.")
    return v


def _min(d, campo) -> int:
    try: v = int(d.get(campo) or 0)
    except (TypeError, ValueError): raise ValueError("Tempo inválido.")
    if v < 0 or v > 60 * 24 * 365: raise ValueError("Tempo inválido.")
    return v


def salvar(con, qual: str, dados: dict, autor: str, id_=None) -> int:
    """Cria (id_ None) ou altera. Devolve o id. Cada cadastro com a regra da tela de origem."""
    if qual == "status": raise ValueError("Status é lista fixa do sistema: não tem cadastro.")
    if qual not in TABELA: raise ValueError("Cadastro desconhecido.")
    t = TABELA[qual]
    antes = None
    if id_ is not None:
        cur = con.execute(f"SELECT * FROM {t} WHERE id=?", (id_,)); r = cur.fetchone()
        if not r: raise ValueError("Registro não existe.")
        antes = dict(zip([d[0] for d in cur.description], r))
    ativo = int(bool(dados.get("ativo", antes["ativo"] if antes else True)))
    if qual == "prioridade":
        v = (_texto(dados), _min(dados, "sla_min"), _min(dados, "limite_min"), _min(dados, "sla_os_min"), int(bool(dados.get("somente_dias_uteis"))), ativo)
        if antes: con.execute("UPDATE prioridade SET descricao=?, sla_min=?, limite_min=?, sla_os_min=?, somente_dias_uteis=?, ativo=? WHERE id=?", v + (id_,))
        else: id_ = _novo_id(con, t); con.execute("INSERT INTO prioridade VALUES (?,?,?,?,?,?,?)", (id_,) + v)
    elif qual == "problema":
        try: codigo = int(dados.get("codigo"))
        except (TypeError, ValueError): raise ValueError("Falta o código (número).")
        if codigo <= 0: raise ValueError("Código inválido.")
        if con.execute("SELECT 1 FROM problema WHERE codigo=? AND id<>?", (codigo, id_ or 0)).fetchone(): raise ValueError(f"Já existe problema com o código {codigo}.")
        if antes: con.execute("UPDATE problema SET codigo=?, descricao=?, ativo=? WHERE id=?", (codigo, _texto(dados), ativo, id_))
        else: id_ = _novo_id(con, t); con.execute("INSERT INTO problema VALUES (?,?,?,?)", (id_, codigo, _texto(dados), ativo))
    elif qual == "tipo":
        if antes and antes["sistema"]:                      # tipo de sistema: só o Ativo muda
            if (dados.get("descricao") or antes["descricao"]).strip() != antes["descricao"] or int(bool(dados.get("gera_financeiro", antes["gera_financeiro"]))) != antes["gera_financeiro"]:
                raise ValueError("Tipo de sistema: só o campo Ativo pode mudar.")
            con.execute("UPDATE tipo_os SET ativo=? WHERE id=?", (ativo, id_))
        elif antes: con.execute("UPDATE tipo_os SET descricao=?, gera_financeiro=?, ativo=? WHERE id=?", (_texto(dados), int(bool(dados.get("gera_financeiro"))), ativo, id_))
        else:
            id_ = _novo_id(con, t); codigo = (con.execute("SELECT max(codigo) FROM tipo_os").fetchone()[0] or 0) + 1      # sequencial, não se informa
            con.execute("INSERT INTO tipo_os (id, codigo, descricao, gera_financeiro, sistema, ativo) VALUES (?,?,?,?,0,?)", (id_, codigo, _texto(dados), int(bool(dados.get("gera_financeiro"))), ativo))
    elif qual == "situacao":
        try: ordem = int(dados.get("ordem") if dados.get("ordem") not in (None, "") else (antes["ordem"] if antes else (con.execute("SELECT max(ordem) FROM situacao_os").fetchone()[0] or 0) + 10))
        except (TypeError, ValueError): raise ValueError("Ordem inválida.")
        if antes: con.execute("UPDATE situacao_os SET descricao=?, ordem=?, ativo=? WHERE id=?", (_texto(dados), ordem, ativo, id_))
        else: id_ = _novo_id(con, t); con.execute("INSERT INTO situacao_os VALUES (?,?,?,?)", (id_, _texto(dados), ordem, ativo))
    cur = con.execute(f"SELECT * FROM {t} WHERE id=?", (id_,)); depois = dict(zip([d[0] for d in cur.description], cur.fetchone()))
    if antes != depois:
        mudou = {k: (antes[k], depois[k]) for k in depois if antes and antes[k] != depois[k]}
        nucleo.registrar(con, autor, "CADASTRO_" + ("ALTERADO" if antes else "CRIADO"), de=json.dumps({k: v[0] for k, v in mudou.items()}, ensure_ascii=False) if antes else None,
                         para=json.dumps({k: v[1] for k, v in mudou.items()} if antes else depois, ensure_ascii=False), texto=f"{qual} {id_}")
    return id_


def ultimo_codigo(con, qual: str):
    if qual not in ("problema", "tipo"): return None
    return con.execute(f"SELECT max(codigo) FROM {TABELA[qual]}").fetchone()[0]
