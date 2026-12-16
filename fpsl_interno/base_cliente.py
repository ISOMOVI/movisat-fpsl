"""A BASE DO CLIENTE: o que ele já tem contratado, montado de Termos × WESO × OS × Planilha Lei. 15/12/2026.

🔵 Dele, 15/12: *"todos os itens que vem dos termos devem encontrar destino a partir do FPSL. se for comodato,
é estoque; se for mensalidade, financeiro; se for avulso, variável mensal; se for compra, financeiro variável
também, planos, central, etc tudo tem destino e não podemos perder, tudo deve compor a base do cliente e o
inventário do contrato e de cada veículo"* · *"o que tem na WESO é o que aparece ao cliente de fato - pode haver
erro em algum deles - esse é o objetivo nosso. ajustar cada cliente base 1 a 1"* · *"RD é outro rastreador,
significa 2 por placa mesmo, 2 pagamentos"* · *"o saldo é fictício até subirmos os saldos"*.

Como a base nasce (um cliente por vez):
  · a UNIDADE é o veículo ativo da WESO. `RD`+placa (WESO) e placa+`RD` (Planilha Lei) são a MESMA unidade:
    o segundo rastreador daquela placa, com pagamento próprio;
  · cada unidade ganha UMA linha mensal: o item é o PLANO (perfil da WESO, serviço do catálogo, com código);
    o valor e o termo vêm da Planilha Lei. Carnê terminado (CALADA) entra com o valor que tinha;
  · a linha nasce de um TERMO DE BASE (número NEGATIVO: -8711 = o termo 8711 lido da planilha; quem não tem
    linha na planilha nasce do termo de base da WESO do cliente). Assim a trava do núcleo continua valendo
    (toda linha do inventário aponta para termo+linha) e o termo de verdade, quando chegar, não colide;
  · o que não casa NÃO se perde nem se adivinha: vira PENDÊNCIA nomeada, com a última OS daquela placa.
O rastreador e o chip já estão no veículo com o código do inventário (`amarracao`); a planilha não diz se é
comodato ou aquisição, então a base não afirma isso.
"""
import json
import re
from decimal import Decimal, ROUND_HALF_UP

from . import nucleo

BASE_WESO = 1_000_000_000          # termo de base sem número: -(BASE_WESO + raiz do documento)
ITEM_SEM_PERFIL = "Mensalidade de rastreamento"

# 🔵 15/12 (noite), proposta que ele mandou seguir: a pendência tem TIPO. Nada some; só deixa de misturar.
#   · DIVERGENCIA: as fontes se enxergam e discordam (cobrando fora da WESO, rescindida e ainda ativa...). É trabalho.
#   · LIMITE: "está na WESO e não aparece nos termos" quando o cruzamento NÃO TINHA COMO casar -- o identificador não é
#     placa (chassi, provisório, "a definir": os termos listam por placa) ou o cliente não tem placa NENHUMA nos termos
#     (em geral, cliente sem documento na chave). Medido em 15/12: 186 das 1.732 (132 + 54).
TIPO_DIVERGENCIA = "divergencia"
TIPO_LIMITE = "limite_do_cruzamento"
TIPOS = (TIPO_DIVERGENCIA, TIPO_LIMITE)
FORA_DOS_TERMOS = "está na WESO e não aparece nos termos"
_PLACA = re.compile(r"[A-Z]{3}\d[A-Z0-9]\d{2}")


def e_placa(ident) -> bool:
    """Placa brasileira na forma em que a unidade é guardada (antiga já convertida para Mercosul)."""
    return bool(_PLACA.fullmatch(str(ident or "")))


def tipo_da_pendencia(motivo: str, ident, cliente_tem_termos: bool) -> str:
    """UMA regra para as duas pontas: a pendência que nasce (`montar`) e a que já estava gravada (`reclassificar`)."""
    if FORA_DOS_TERMOS in (motivo or "") and (not e_placa(ident) or not cliente_tem_termos):
        return TIPO_LIMITE
    return TIPO_DIVERGENCIA


def unidade(ident) -> tuple:
    """(placa na forma Mercosul, é o segundo rastreador?). `RDCUB0764` e `CUB0764RD` -> ("CUB0764", True)."""
    s = re.sub(r"[^A-Z0-9]", "", str(ident or "").upper())
    rd = False
    if len(s) >= 9 and s.startswith("RD"):
        s, rd = s[2:], True
    elif len(s) >= 9 and s.endswith("RD"):
        s, rd = s[:-2], True
    return nucleo.chave_placa(s), rd


def centavos(texto):
    """"79,9" -> 7990. Vazio ou ilegível -> None."""
    t = str(texto or "").strip().replace("R$", "").replace(" ", "")
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return int((Decimal(t) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except Exception:
        return None


def nome_do_plano(perfil) -> str:
    """"03 - FULL MANAGER + CHECKLIST" -> "PLANO FULL MANAGER + CHECKLIST"."""
    p = re.sub(r"^\s*\d+\s*-\s*", "", str(perfil or "")).strip()
    return ("PLANO " + " ".join(p.split())) if p else ITEM_SEM_PERFIL


def termo_base_weso(chave: str) -> int:
    d = "".join(c for c in str(chave) if c.isdigit())[:8]
    return -(BASE_WESO + (int(d) if d else sum(ord(c) for c in str(chave))))


def rotulo_unidade(u) -> str:
    return u[0] + (" (RD)" if u[1] else "")


def ler_fontes(con, atual, chave: str) -> dict:
    """Lê as quatro fontes do cliente. Só leitura."""
    weso = {}
    for vid, ident, perfil, modelo, rc, cc in con.execute(
            """SELECT v.id, v.ident, e.perfil, e.rastreador_modelo, e.rastreador_codigo, e.chip_codigo
                 FROM cliente_veiculo v LEFT JOIN equipamento_instalado e ON e.veiculo_id = v.id
                WHERE v.cliente_chave = ? AND v.situacao = 'ATIVO' ORDER BY v.ident""", (chave,)):
        weso.setdefault(unidade(ident), []).append({"veiculo_id": vid, "ident": ident, "perfil": perfil, "modelo": modelo,
                                                    "rastreador_codigo": rc, "chip_codigo": cc})
    lei = {}
    for numero, placa, valor, situacao, desde, motivo in atual.execute(
            """SELECT numero, placa_chave, valor_vigente, situacao, vigente_desde, reservado_motivo
                 FROM carteira_placa WHERE cnpj = ? ORDER BY id""", (chave,)):
        lei.setdefault(unidade(placa), []).append({"termo": numero, "placa": placa, "valor": valor, "valor_cent": centavos(valor),
                                                   "situacao": situacao, "desde": desde, "motivo": motivo})
    termos = {}
    for placa, situacao, termo in atual.execute("SELECT placa_chave, situacao, termo_vigente FROM contrato_placa WHERE cnpj = ?", (chave,)):
        termos[unidade(placa)] = {"situacao": situacao, "termo": termo}
    os_ = {}
    try:
        tipos = dict(atual.execute("SELECT tipo_id, nome FROM tipos_os").fetchall())
    except Exception:
        tipos = {}
    ids = [r[0] for r in atual.execute(
        "SELECT id FROM harmonit_clientes WHERE replace(replace(replace(coalesce(cnpj_cpf,''),'.',''),'/',''),'-','') = ?", (chave,))]
    for cid in ids:
        for numero, tipo, previsao, status, oficinas in atual.execute(
                "SELECT numero_os, tipo, data_previsao, status_str, oficinas_json FROM os_historico WHERE cliente_id = ? AND coalesce(excluida, 0) = 0 ORDER BY numero_os", (cid,)):
            try:
                lista = json.loads(oficinas or "[]")
            except ValueError:
                lista = []
            for o in lista:
                u = unidade(o.get("veiculoPlaca"))
                if u[0]:
                    os_[u] = {"numero": numero, "tipo": tipos.get(tipo, tipo), "data": (previsao or "")[:10], "status": status}   # a mais nova fica
    return {"weso": weso, "lei": lei, "termos": termos, "os": os_}


def montar(con, atual, chave: str) -> dict:
    """O plano da base do cliente: linhas (uma por unidade) e pendências. Não grava."""
    f = ler_fontes(con, atual, chave)
    codigo = {str(n).upper(): c for c, n in con.execute("SELECT codigo, nome FROM produto WHERE tipo <> 'produto' AND ativo = 1")}
    linhas, pendencias, planos_sem_codigo = [], [], set()

    def ultima_os(u):
        o = f["os"].get(u)
        return f" · última OS nº {o['numero']} ({o['tipo']}, {o['data']}, {o['status']})" if o else " · sem OS no histórico"

    for u, veics in sorted(f["weso"].items()):
        if len(veics) > 1:
            pendencias.append({"unidade": u, "motivo": f"{rotulo_unidade(u)}: {len(veics)} veículos ativos na WESO para a mesma unidade ({', '.join(v['ident'] for v in veics)})"})
        v = veics[0]
        item = nome_do_plano(v["perfil"])
        cod = codigo.get(item.upper())
        if not cod:
            planos_sem_codigo.add(item)
        vivas = [x for x in f["lei"].get(u, []) if x["situacao"] in ("COBRAVEL", "CALADA")]
        vivas.sort(key=lambda x: (x["situacao"] == "COBRAVEL", x["desde"] or ""), reverse=True)
        fonte = vivas[0] if vivas else None
        linhas.append({"unidade": u, "veiculo_id": v["veiculo_id"], "ident": v["ident"], "item": item, "codigo": cod,
                       "valor_cent": fonte["valor_cent"] if fonte else None,
                       "termo": int(fonte["termo"]) if fonte and str(fonte["termo"]).isdigit() else None,
                       "lei": fonte, "weso": v})
        if not fonte:
            pendencias.append({"unidade": u, "motivo": f"{rotulo_unidade(u)}: está na WESO e sem cobrança na Planilha Lei" + ultima_os(u)})
        elif len(vivas) > 1:
            pendencias.append({"unidade": u, "motivo": f"{rotulo_unidade(u)}: {len(vivas)} linhas vivas na Planilha Lei (termos {', '.join(str(x['termo']) for x in vivas)}); usei a do termo {fonte['termo']}"})
        if fonte and fonte["situacao"] == "CALADA":
            pendencias.append({"unidade": u, "motivo": f"{rotulo_unidade(u)}: carnê terminado na Planilha Lei (termo {fonte['termo']}); entrou com o valor que tinha"})
        t = f["termos"].get(u) or (f["termos"].get((u[0], False)) if u[1] else None)   # o RD vale pelo termo da placa
        if not t or t["situacao"] not in ("ATIVA", "EM_AVISO_PREVIO"):
            pendencias.append({"unidade": u, "motivo": f"{rotulo_unidade(u)}: está na WESO e " + ("não aparece nos termos" if not t else f"nos termos está {t['situacao']}") + ultima_os(u)})
    for u, ls in sorted(f["lei"].items()):
        if u in f["weso"]:
            continue
        for x in ls:
            if x["situacao"] == "COBRAVEL":
                if not u[0]:
                    pendencias.append({"unidade": u, "lei": x, "motivo": f"contrato sem veículo indicado: a Planilha Lei cobra R$ {x['valor']} pelo termo {x['termo']} sem placa"})
                else:
                    pendencias.append({"unidade": u, "lei": x, "motivo": f"{rotulo_unidade(u)}: cobrando na Planilha Lei (termo {x['termo']}, R$ {x['valor']}) e NÃO está na WESO" + ultima_os(u)})
    for u, t in sorted(f["termos"].items()):
        if u not in f["weso"] and t["situacao"] in ("ATIVA", "EM_AVISO_PREVIO") and not any(x["situacao"] == "COBRAVEL" for x in f["lei"].get(u, [])):
            pendencias.append({"unidade": u, "motivo": f"{rotulo_unidade(u)}: ativa nos termos (termo {t['termo']}), fora da WESO e sem cobrança na Planilha Lei" + ultima_os(u)})
    for pe in pendencias:
        pe["tipo"] = tipo_da_pendencia(pe["motivo"], pe["unidade"][0], bool(f["termos"]))
    return {"chave": chave, "linhas": linhas, "pendencias": pendencias, "planos_sem_codigo": sorted(planos_sem_codigo),
            "contagem": {"weso": len(f["weso"]), "lei_cobraveis": sum(1 for ls in f["lei"].values() for x in ls if x["situacao"] == "COBRAVEL"),
                         "termos_ativas": sum(1 for t in f["termos"].values() if t["situacao"] in ("ATIVA", "EM_AVISO_PREVIO")), "os_com_placa": len(f["os"])}}


def ja_carregada(con, chave: str) -> bool:
    return bool(con.execute("SELECT 1 FROM termo WHERE cliente_chave = ? AND numero < 0", (chave,)).fetchone())


def carregar(con, atual, chave: str, autor: str) -> dict:
    """Grava a base do cliente. Recusa se já foi carregada ou se algum plano não tem código. Quem chama faz o commit."""
    if ja_carregada(con, chave):
        raise ValueError("a base deste cliente já foi carregada (desfaça antes de carregar de novo)")
    p = montar(con, atual, chave)
    if p["planos_sem_codigo"]:
        raise ValueError("plano sem código no catálogo: " + "; ".join(p["planos_sem_codigo"]))
    cli = con.execute("SELECT doc, razao FROM cliente WHERE chave = ?", (chave,)).fetchone() or (chave, None)
    seqs = {}

    def termo_de(numero_real):
        n = -int(numero_real) if numero_real else termo_base_weso(chave)
        if n not in seqs:
            dono = con.execute("SELECT cliente_chave FROM termo WHERE numero = ?", (n,)).fetchone()
            if dono and dono[0] != chave:
                raise ValueError(f"o termo {abs(n)} já está na base de outro cliente ({dono[0]})")
            con.execute("""INSERT INTO termo (numero, tipo, cliente_chave, cliente_doc, cliente_nome, como_achou_cliente, bruto_json)
                           VALUES (?,?,?,?,?,?,?)""",
                        (n, "BASE_PLANILHA" if numero_real else "BASE_WESO", chave, cli[0], cli[1], "base do cliente",
                         json.dumps({"fonte": "Planilha Lei + WESO" if numero_real else "WESO", "termo": numero_real}, ensure_ascii=False)))
            seqs[n] = 0
        seqs[n] += 1
        return n, seqs[n]

    for l in p["linhas"]:
        n, seq = termo_de(l["termo"])
        con.execute("INSERT INTO termo_linha (termo, seq, tipo_linha, natureza, destino, bruto_json) VALUES (?,?,?,?,?,?)",
                    (n, seq, "ITEM", "MENSAL", "inventario", json.dumps({"unidade": rotulo_unidade(l["unidade"]), "lei": l["lei"], "weso": l["weso"]}, ensure_ascii=False)))
        con.execute("""INSERT INTO inventario (veiculo_id, item, natureza, valor_mensal_cent, termo_entrada, seq_entrada, codigo)
                       VALUES (?,?,?,?,?,?,?)""", (l["veiculo_id"], l["item"], "MENSAL", l["valor_cent"], n, seq, l["codigo"]))
    for pe in p["pendencias"]:
        n, seq = termo_de((pe.get("lei") or {}).get("termo") if str((pe.get("lei") or {}).get("termo") or "").isdigit() else None)
        con.execute("INSERT INTO termo_linha (termo, seq, tipo_linha, natureza, destino, bruto_json) VALUES (?,?,?,?,?,?)",
                    (n, seq, "ITEM", None, "pendencia", json.dumps({"unidade": rotulo_unidade(pe["unidade"]), "lei": pe.get("lei")}, ensure_ascii=False)))
        con.execute("INSERT INTO pendencia (termo, seq, motivo, tipo) VALUES (?,?,?,?)", (n, seq, pe["motivo"], pe["tipo"]))
    nucleo.registrar(con, autor, "BASE_DO_CLIENTE", texto=f"{chave}: {len(p['linhas'])} linhas, {len(p['pendencias'])} pendências")
    return {"linhas": len(p["linhas"]), "pendencias": len(p["pendencias"]), "termos_de_base": sorted(seqs),
            "limite_do_cruzamento": sum(1 for pe in p["pendencias"] if pe["tipo"] == TIPO_LIMITE),
            "mensal_cent": sum(l["valor_cent"] or 0 for l in p["linhas"])}


def reclassificar(con, atual, gravar: bool = False) -> dict:
    """Dá o TIPO às pendências que a base já gravou (termos negativos), pela mesma regra de quem nasce. Idempotente.
    Lê o identificador do começo do motivo (é como a base o escreve) e pergunta ao FPSL atual se o cliente tem placa
    nos termos. Sem `gravar`, só conta. Quem chama faz o commit."""
    com_termos = {r[0] for r in atual.execute("SELECT DISTINCT cnpj FROM contrato_placa")}
    r = {"lidas": 0, TIPO_DIVERGENCIA: 0, TIPO_LIMITE: 0, "mudam": 0, "clientes_no_limite": set()}
    for pid, motivo, tipo, chave in con.execute(
            """SELECT p.id, p.motivo, p.tipo, t.cliente_chave FROM pendencia p JOIN termo t ON t.numero = p.termo
                WHERE p.termo < 0 ORDER BY p.id""").fetchall():
        ident = (motivo or "").split(":", 1)[0].replace(" (RD)", "").strip()
        novo = tipo_da_pendencia(motivo, ident, chave in com_termos)
        r["lidas"] += 1; r[novo] += 1
        if novo == TIPO_LIMITE:
            r["clientes_no_limite"].add(chave)
        if novo != tipo:
            r["mudam"] += 1
            if gravar:
                con.execute("UPDATE pendencia SET tipo = ? WHERE id = ?", (novo, pid))
    r["clientes_no_limite"] = len(r["clientes_no_limite"])
    return r


def desfazer(con, chave: str, autor: str) -> dict:
    """Apaga SÓ o que a base criou (termos negativos do cliente e o que aponta para eles). Quem chama faz o commit."""
    termos = [r[0] for r in con.execute("SELECT numero FROM termo WHERE cliente_chave = ? AND numero < 0", (chave,))]
    r = {"termos": len(termos), "linhas": 0, "pendencias": 0}
    for n in termos:
        r["linhas"] += con.execute("DELETE FROM inventario WHERE termo_entrada = ?", (n,)).rowcount
        r["pendencias"] += con.execute("DELETE FROM pendencia WHERE termo = ?", (n,)).rowcount
        con.execute("DELETE FROM termo_linha WHERE termo = ?", (n,))
        con.execute("DELETE FROM termo WHERE numero = ?", (n,))
    if termos:
        nucleo.registrar(con, autor, "BASE_DO_CLIENTE_DESFEITA", texto=f"{chave}: {r}")
    return r
