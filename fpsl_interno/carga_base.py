"""Base de partida: os veiculos ativos da WESO, com rastreador e chip.

Entrada: a exportacao da tela de veiculos da WESO (arquivo .xls que e uma tabela HTML)
e o mapa nome -> documento do cliente. Idempotente: rodar de novo so atualiza o equipamento.
"""
import html, json, re
from . import nucleo

PLACA = re.compile(r"[A-Z]{3}\d[A-Z0-9]\d{2}")


def ler_planilha(caminho: str) -> list:
    t = open(caminho, encoding="utf-8", errors="replace").read()
    limpa = lambda x: html.unescape(re.sub("<[^>]+>", "", x)).replace("\xa0", " ").strip()
    cab = [limpa(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", t, flags=re.S)]
    linhas = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, flags=re.S):
        tds = [limpa(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
        if tds:
            linhas.append({k: ("" if v == "---" else v) for k, v in zip(cab, tds)})
    return linhas


def _n(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def mapa_de_clientes(caminho_json: str) -> dict:
    f = json.load(open(caminho_json, encoding="utf-8"))
    mapa = {}
    for fonte in ("cadastro", "weso"):
        for r in f.get(fonte, []):
            doc = re.sub(r"\W", "", str(r.get("doc") or ""))
            if not doc or not doc.strip("0"):
                continue
            for nome in (r.get("razao"), r.get("fantasia")):
                if nome:
                    mapa.setdefault(_n(nome), {})[doc] = (r.get("razao"), r.get("fantasia"))
    return mapa


def carregar(con, linhas: list, mapa: dict, autor: str, fonte: str) -> dict:
    r = {"veiculos_novos": 0, "ja_existiam": 0, "equipamento": 0, "cliente_sem_documento": 0, "cliente_ambiguo": 0, "placa_repetida": 0}
    quando = nucleo.agora()
    for l in linhas:
        docs = mapa.get(_n(l.get("Razão Social"))) or mapa.get(_n(l.get("Nome Fantasia"))) or {}
        if len(docs) == 1:
            chave = next(iter(docs))
        else:
            chave = "NOME:" + re.sub(r"\s+", " ", (l.get("Razão Social") or "?").upper()).strip()
            r["cliente_ambiguo" if docs else "cliente_sem_documento"] += 1
        con.execute("INSERT OR IGNORE INTO cliente (chave, doc, razao, fantasia, fonte, criado_em) VALUES (?,?,?,?,?,?)",
                    (chave, None if chave.startswith("NOME:") else chave, l.get("Razão Social"), l.get("Nome Fantasia"), fonte, quando))
        k = nucleo.chave_placa(l.get("Placa"))
        tipo = "placa" if PLACA.fullmatch(k) else "provisorio"
        if k.startswith("CHASSI") and len(k) >= 14:      # a WESO guarda "CHASSI:9BD..." no lugar da placa
            tipo, k = "chassi", k[6:]
        v = con.execute("SELECT id FROM cliente_veiculo WHERE cliente_chave=? AND ident=? AND situacao='ATIVO'", (chave, k)).fetchone()
        if v:
            vid = v[0]; r["ja_existiam"] += 1
        else:
            vid = con.execute("INSERT INTO cliente_veiculo (cliente_chave, ident_tipo, ident, descricao, pre_existente) VALUES (?,?,?,?,1)",
                              (chave, tipo, k, " ".join(x for x in (l.get("Apelido"), l.get("Marca"), l.get("Modelo")) if x))).lastrowid
            r["veiculos_novos"] += 1
            nucleo.registrar(con, autor, "VEICULO_DA_BASE", veiculo_id=vid, para=k, texto=fonte)
        if l.get("Numero de Série") or l.get("IccId"):
            antes = con.execute("SELECT rastreador_serie, chip_iccid FROM equipamento_instalado WHERE veiculo_id=?", (vid,)).fetchone()
            con.execute("INSERT OR REPLACE INTO equipamento_instalado (veiculo_id, rastreador_serie, rastreador_modelo, perfil, grupo_eventos, "
                        "chip_numero, chip_operadora, chip_iccid, apn, fonte, lido_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (vid, l.get("Numero de Série") or None, l.get("Rastreador") or None, l.get("Perfil") or None, l.get("Grupo de Eventos") or None,
                         l.get("Telefone") or None, l.get("Operadora") or None, l.get("IccId") or None, l.get("Apn") or None, fonte, quando))
            r["equipamento"] += 1
            if antes and antes != (l.get("Numero de Série") or None, l.get("IccId") or None):
                nucleo.registrar(con, autor, "EQUIPAMENTO_MUDOU", veiculo_id=vid, de=f"{antes[0]}/{antes[1]}", para=f"{l.get('Numero de Série')}/{l.get('IccId')}", texto=fonte)
    con.commit()
    return r
