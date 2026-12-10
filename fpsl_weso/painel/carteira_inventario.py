"""O inventário de cobrança se faz com a MOVIMENTAÇÃO (09/12/2026).

🔵 Dele, pendência 5: *"os valores que serão cobrados deverão estar gerados na
ficha de cada cliente e daí disponíveis conforme a movimentação. Então se o
cliente X tiver termos com 5 placas - ele tem as 5 mensalidades, conforme os
itens do termo"*. E, na 14, aprovou a tela de PAREAMENTO.

📏 Medido em 09/12: só a carga da planilha (02/12) tinha escrito em
`carteira_placa`/`carteira_ficha`. Gravar termo não mudava nada nelas, e o CAR
cobra pela carteira primeiro (`car_motor.valor_da_placa`, degrau 2).

O QUE CADA EVENTO DO TERMO FAZ (o tipo do termo não decide nada: são os
EVENTOS por placa, os mesmos que o motor de contratos aplica):
  ENTRA     -> placa COBRÁVEL no inventário. Valor, em ordem: item do termo
               (`contrato_item.valor_mensal`) / valor do evento / mesmo valor da
               placa que SAIU no mesmo termo (substituição) / mesmo valor da
               mesma placa noutro cliente (transferência, que SAI de lá) /
               valor ÚNICO do cliente na carteira / SEM VALOR (nulo, nunca 0).
  SAI       -> substituição: encerra na data do termo.
  RESCINDE  -> encerra na data de FIM = assinatura + aviso prévio, a mesma
               régua do motor (`contratos_eventos.AVISO_PREVIO_DIAS`). Fim no
               futuro: continua COBRÁVEL com `encerra_em`; o CAR para de contar
               a partir da competência seguinte ao fim.
  UPGRADE   -> só muda valor quando o termo traz valor (ficha VALOR de→para).
  ANULA     -> nada (e evento anulado não aplica).

🚨 GUARDA DO MOTOR: só entra no inventário a placa que o contrato SUSTENTA
depois de recalcular (`contrato_placa` ATIVA ou EM_AVISO_PREVIO). Evento do
Harmonit que o motor não aceitou não vira cobrança.

🚨 IDEMPOTENTE: `carteira_ficha.termo_id` + placa + ação é única. Regravar ou
reaplicar o mesmo termo não duplica nada.

🚨 FALHA NÃO É CALADA E NÃO DERRUBA O TERMO: `aplicar_com_registro` roda num
SAVEPOINT; se algo quebrar, desfaz só o inventário, grava em
`carteira_inventario_falha` e o termo segue gravado. A rota do inventário
mostra as falhas do cliente.

⚠️ Dinheiro entra e sai como TEXT, como a carteira guarda (`'81,9055'`).
Nenhuma soma aqui.
"""
import logging
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from . import carteira_tabelas as ct
from . import contratos_eventos as motor

log = logging.getLogger("fpsl.carteira_inventario")

FONTE_TERMO = "termo"
FONTE_PAREAMENTO = "pareamento"
COBRAVEL, ENCERRADA = "COBRAVEL", "ENCERRADA"
SUSTENTADA = (motor.ATIVA, motor.EM_AVISO_PREVIO)


def chave(identificador) -> str:
    """A mesma chave do motor de contratos (equivalência Mercosul)."""
    return motor.chave(identificador)


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _comp(d) -> str:
    return (str(d or "")[:7]) or date.today().strftime("%Y-%m")


def _data(texto) -> date | None:
    try:
        return date.fromisoformat(str(texto)[:10])
    except (TypeError, ValueError):
        return None


def garantir(conn) -> None:
    ct.criar(conn)
    ct.migrar(conn)


def _tipo_da_placa(texto: str, k: str) -> str:
    if not k:
        return ct.EM_BRANCO
    if len(k) >= 15:
        return ct.CHASSI
    if re.fullmatch(r"[A-Z]{3}\d[A-J0-9]\d{2}", k):
        return ct.PLACA_BR
    return ct.OUTRO


def _ja_feito(conn, termo_id, k, acao) -> bool:
    return conn.execute(
        "SELECT 1 FROM carteira_ficha WHERE termo_id=? AND placa_chave=? AND acao=? "
        "AND anula_id IS NULL", (termo_id, k, acao)).fetchone() is not None


def _ficha(conn, *, cnpj, numero, k, item, acao, de, para, comp, fonte, motivo, por, termo_id):
    conn.execute(
        """INSERT INTO carteira_ficha (cnpj, numero, placa_chave, item, acao, valor_de,
               valor_para, competencia, fonte, motivo, por, criado_em, termo_id)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (cnpj, numero, k, item or "", acao, de, para, comp, fonte, motivo, por,
         _agora(), termo_id))


def _cobraveis(conn, cnpj, k):
    return conn.execute(
        "SELECT id, numero, item, valor_vigente FROM carteira_placa "
        "WHERE cnpj=? AND placa_chave=? AND situacao=?", (cnpj, k, COBRAVEL)).fetchall()


def _valor_unico_do_cliente(conn, cnpj):
    vals = {v for (v,) in conn.execute(
        "SELECT DISTINCT valor_vigente FROM carteira_placa WHERE cnpj=? AND situacao=? "
        "AND valor_vigente IS NOT NULL AND trim(valor_vigente) <> ''", (cnpj, COBRAVEL))}
    return vals.pop() if len(vals) == 1 else None


def _encerrar(conn, cnpj, k, *, fim: date, termo, por, motivo):
    """Encerra as linhas COBRÁVEIS da placa no cliente. Devolve o valor que saiu."""
    linhas = _cobraveis(conn, cnpj, k)
    saiu = None
    for lid, numero, item, valor in linhas:
        saiu = valor if saiu is None else saiu
        if fim <= date.today():
            conn.execute("UPDATE carteira_placa SET situacao=?, encerra_em=? WHERE id=?",
                         (ENCERRADA, fim.isoformat(), lid))
        else:
            conn.execute("UPDATE carteira_placa SET encerra_em=? WHERE id=?",
                         (fim.isoformat(), lid))
    return linhas, saiu


def _eventos_validos(conn, termo_id):
    anulados = {r[0] for r in conn.execute(
        "SELECT corrige_evento_id FROM contrato_evento WHERE acao=? AND corrige_evento_id IS NOT NULL",
        (motor.ANULA,))}
    return [r for r in conn.execute(
        "SELECT id, placa_chave, placa_texto, acao, valor_mensal FROM contrato_evento "
        "WHERE termo_id=? ORDER BY id", (termo_id,)) if r[0] not in anulados and r[3] != motor.ANULA]


def _situacao_no_contrato(conn, cnpj, k):
    r = conn.execute("SELECT situacao FROM contrato_placa WHERE cnpj=? AND placa_chave=?",
                     (cnpj, k)).fetchone()
    return r[0] if r else None


def aplicar_termo(conn, termo_id: int, por: str) -> dict:
    """Escreve no inventário o que o termo `termo_id` move. Não commita."""
    garantir(conn)
    t = conn.execute("SELECT cnpj, numero, tipo, assinado_em, enviado_em FROM contrato_termo "
                     "WHERE id=?", (termo_id,)).fetchone()
    if not t:
        raise ValueError(f"termo {termo_id} não existe")
    cnpj, numero, tipo, assinado_em, enviado_em = t
    numero = str(numero or termo_id)
    dia = _data(assinado_em) or _data(enviado_em) or date.today()
    rotulo = f"termo {numero} ({tipo or '?'})"
    eventos = _eventos_validos(conn, termo_id)
    feito = {"entra": 0, "sai": 0, "valor": 0, "sem_valor": 0, "ignoradas": 0}

    # 1) quem SAI primeiro: o valor delas segue para quem entra no mesmo termo.
    valores_que_sairam = []
    for _eid, k, texto, acao, _v in eventos:
        if acao not in (motor.SAI, motor.RESCINDE) or _ja_feito(conn, termo_id, k, "SAI"):
            continue
        # 🚨 O MOTOR JULGA TAMBÉM A SAÍDA: termo antigo anexado hoje (o lote de
        # `contratos_assinados.py`) não encerra placa que voltou depois por
        # outro termo -- se o contrato ainda a sustenta como ATIVA, nada sai.
        cp = conn.execute("SELECT situacao, aviso_ate FROM contrato_placa WHERE cnpj=? "
                          "AND placa_chave=?", (cnpj, k)).fetchone()
        if cp and cp[0] == motor.ATIVA:
            feito["ignoradas"] += 1
            continue
        if acao == motor.SAI:
            fim = dia
        else:
            fim = _data(cp[1]) if cp and cp[1] else dia + timedelta(days=motor.AVISO_PREVIO_DIAS)
        linhas, saiu = _encerrar(conn, cnpj, k, fim=fim, termo=t, por=por, motivo=rotulo)
        if acao == motor.SAI and saiu is not None:
            valores_que_sairam.append((texto, saiu))
        _ficha(conn, cnpj=cnpj, numero=(linhas[0][1] if linhas else numero), k=k,
               item=(linhas[0][2] if linhas else ""), acao="SAI", de=saiu, para=None,
               comp=_comp(fim.isoformat()), fonte=FONTE_TERMO,
               motivo=(f"{rotulo}: "
                       + ("substituição" if acao == motor.SAI else
                          f"rescisão, fim em {fim.strftime('%d/%m/%Y')}")
                       + ("" if linhas else "; placa sem linha no inventário")),
               por=por, termo_id=termo_id)
        feito["sai"] += 1

    trocado = None
    if valores_que_sairam and len({v for _p, v in valores_que_sairam}) == 1:
        trocado = valores_que_sairam[0]

    # 2) quem ENTRA (e o UPGRADE, que só muda valor)
    for _eid, k, texto, acao, v_evento in eventos:
        if acao not in (motor.ENTRA, motor.UPGRADE) or not k:
            continue
        item_termo = conn.execute(
            "SELECT valor_mensal FROM contrato_item WHERE termo_id=? AND placa_chave=? "
            "AND valor_mensal IS NOT NULL AND trim(valor_mensal) <> '' LIMIT 1",
            (termo_id, k)).fetchone()
        valor = (item_termo[0] if item_termo else None) or (v_evento or None)
        motivo = rotulo + (": valor do item do termo" if valor else "")

        if acao == motor.UPGRADE:
            if not valor or _ja_feito(conn, termo_id, k, "VALOR"):
                continue
            for lid, num, item, atual in _cobraveis(conn, cnpj, k):
                if atual != valor:
                    conn.execute("UPDATE carteira_placa SET valor_vigente=?, valor_motivo=? WHERE id=?",
                                 (valor, motivo, lid))
                    _ficha(conn, cnpj=cnpj, numero=num, k=k, item=item, acao="VALOR", de=atual,
                           para=valor, comp=_comp(dia.isoformat()), fonte=FONTE_TERMO,
                           motivo=motivo, por=por, termo_id=termo_id)
                    feito["valor"] += 1
            continue

        if _ja_feito(conn, termo_id, k, "ENTRA"):
            continue
        if _situacao_no_contrato(conn, cnpj, k) not in SUSTENTADA:
            feito["ignoradas"] += 1          # o motor não sustenta: não vira cobrança
            continue

        if not valor and trocado:
            valor, motivo = trocado[1], f"{rotulo}: substituição, mesmo valor de {trocado[0]}"
        if not valor:
            outro = conn.execute(
                "SELECT id, cnpj, numero, item, valor_vigente FROM carteira_placa "
                "WHERE placa_chave=? AND cnpj<>? AND situacao=? AND valor_vigente IS NOT NULL "
                "ORDER BY id DESC LIMIT 1", (k, cnpj, COBRAVEL)).fetchone()
            if outro:
                oid, ocnpj, onum, oitem, ovalor = outro
                valor = ovalor
                motivo = f"{rotulo}: transferência, mesmo valor do titular anterior ({ocnpj})"
                conn.execute("UPDATE carteira_placa SET situacao=?, encerra_em=? WHERE id=?",
                             (ENCERRADA, dia.isoformat(), oid))
                _ficha(conn, cnpj=ocnpj, numero=onum, k=k, item=oitem, acao="SAI", de=ovalor,
                       para=None, comp=_comp(dia.isoformat()), fonte=FONTE_TERMO,
                       motivo=f"{rotulo}: transferida para {cnpj}", por=por, termo_id=termo_id)
        if not valor:
            unico = _valor_unico_do_cliente(conn, cnpj)
            if unico:
                valor, motivo = unico, f"{rotulo}: valor único do cliente na carteira"

        atuais = _cobraveis(conn, cnpj, k)
        if atuais:
            # já cobrável: só registra mudança de valor quando há valor novo
            for lid, num, item, atual in atuais:
                if valor and atual != valor:
                    conn.execute("UPDATE carteira_placa SET valor_vigente=?, valor_motivo=? WHERE id=?",
                                 (valor, motivo, lid))
                    _ficha(conn, cnpj=cnpj, numero=num, k=k, item=item, acao="VALOR", de=atual,
                           para=valor, comp=_comp(dia.isoformat()), fonte=FONTE_TERMO,
                           motivo=motivo, por=por, termo_id=termo_id)
            _ficha(conn, cnpj=cnpj, numero=atuais[0][1], k=k, item=atuais[0][2], acao="ENTRA",
                   de=None, para=valor or atuais[0][3], comp=_comp(dia.isoformat()),
                   fonte=FONTE_TERMO, motivo=motivo + " (já estava no inventário)",
                   por=por, termo_id=termo_id)
            feito["entra"] += 1
            continue

        existente = conn.execute(
            "SELECT id FROM carteira_placa WHERE cnpj=? AND numero=? AND placa_chave=? AND item=''",
            (cnpj, numero, k)).fetchone()
        if existente:
            conn.execute(
                "UPDATE carteira_placa SET valor_vigente=?, valor_motivo=?, situacao=?, "
                "encerra_em=NULL, vigente_desde=?, fonte=?, por=? WHERE id=?",
                (valor, motivo, COBRAVEL, _comp(dia.isoformat()), FONTE_TERMO, por, existente[0]))
        else:
            conn.execute(
                """INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto, placa_tipo,
                       item, valor_vigente, valor_motivo, vigente_desde, situacao, fonte, por,
                       criado_em)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cnpj, numero, k, texto or k, _tipo_da_placa(texto, k), "", valor,
                 motivo if valor else f"{rotulo}: sem valor no termo e o cliente não tem valor único",
                 _comp(dia.isoformat()), COBRAVEL, FONTE_TERMO, por, _agora()))
        _ficha(conn, cnpj=cnpj, numero=numero, k=k, item="", acao="ENTRA", de=None,
               para=valor, comp=_comp(dia.isoformat()), fonte=FONTE_TERMO,
               motivo=motivo if valor else f"{rotulo}: sem valor", por=por, termo_id=termo_id)
        feito["entra"] += 1
        if not valor:
            feito["sem_valor"] += 1
    return feito


def aplicar_com_registro(conn, termo_id: int, por: str) -> dict:
    """Chama `aplicar_termo` num SAVEPOINT. Falha desfaz só o inventário e fica
    registrada em `carteira_inventario_falha` -- o termo continua gravado."""
    garantir(conn)
    conn.execute("SAVEPOINT inventario")
    try:
        r = aplicar_termo(conn, termo_id, por)
        conn.execute("RELEASE inventario")
        return r
    except Exception as e:  # noqa: BLE001 -- registrada e visível, nunca calada
        conn.execute("ROLLBACK TO inventario")
        conn.execute("RELEASE inventario")
        log.exception("inventário do termo %s falhou", termo_id)
        cnpj = conn.execute("SELECT cnpj FROM contrato_termo WHERE id=?", (termo_id,)).fetchone()
        conn.execute("INSERT INTO carteira_inventario_falha (termo_id, cnpj, erro, criado_em) "
                     "VALUES (?,?,?,?)", (termo_id, cnpj[0] if cnpj else None,
                                         f"{type(e).__name__}: {e}"[:500], _agora()))
        return {"erro": str(e)}


# ── leitura ──────────────────────────────────────────────────────────────────
def inventario(conn, cnpj: str) -> dict:
    garantir(conn)
    conn.row_factory = None
    cols = ["id", "numero", "placa_chave", "placa_texto", "placa_tipo", "item", "valor_vigente",
            "valor_motivo", "vigente_desde", "encerra_em", "situacao", "fonte", "por",
            "pareada_placa"]
    placas = [dict(zip(cols, r)) for r in conn.execute(
        f"SELECT {', '.join(cols)} FROM carteira_placa WHERE cnpj=? "
        "ORDER BY situacao <> 'COBRAVEL', placa_texto", (cnpj,))]
    fcols = ["id", "numero", "placa_chave", "item", "acao", "valor_de", "valor_para",
             "competencia", "fonte", "motivo", "por", "criado_em", "termo_id", "anula_id"]
    ficha = [dict(zip(fcols, r)) for r in conn.execute(
        f"SELECT {', '.join(fcols)} FROM carteira_ficha WHERE cnpj=? ORDER BY id DESC LIMIT 500",
        (cnpj,))]
    falhas = [dict(zip(["termo_id", "erro", "criado_em"], r)) for r in conn.execute(
        "SELECT termo_id, erro, criado_em FROM carteira_inventario_falha WHERE cnpj=? "
        "ORDER BY id DESC", (cnpj,))]
    ativas = [dict(zip(["placa_chave", "placa_texto", "situacao"], r)) for r in conn.execute(
        "SELECT placa_chave, placa_texto, situacao FROM contrato_placa WHERE cnpj=? "
        "AND situacao IN (?,?)", (cnpj, *SUSTENTADA))]
    com_valor = {p["placa_chave"] for p in placas
                 if p["situacao"] == COBRAVEL and p["valor_vigente"] not in (None, "")}
    return {"cnpj": cnpj, "placas": placas, "ficha": ficha, "falhas": falhas,
            "contrato_ativas": len(ativas),
            "ativas_sem_valor": [a for a in ativas if a["placa_chave"] not in com_valor]}


# ── pareamento ───────────────────────────────────────────────────────────────
def _sufixo_chassi(a: str, b: str) -> bool:
    """Chassi: um dos lados tem 15+ caracteres e os 8 últimos dos dois batem."""
    if max(len(a), len(b)) < 15 or min(len(a), len(b)) < 8:
        return False
    return a[-8:] == b[-8:]


def _normal(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or ""))
    return re.sub(r"[^A-Z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)).upper())


def pareamento(conn) -> dict:
    """Por cliente: placas ATIVAS do contrato sem valor na carteira × linhas da
    carteira cuja placa não está ativa no contrato (e ainda não pareadas)."""
    garantir(conn)
    ativas: dict = {}
    for cnpj, k, texto in conn.execute(
            "SELECT cnpj, placa_chave, placa_texto FROM contrato_placa WHERE situacao IN (?,?)",
            SUSTENTADA):
        ativas.setdefault(cnpj, {})[k] = texto
    cart: dict = {}
    for row in conn.execute(
            "SELECT id, cnpj, numero, placa_chave, placa_texto, placa_tipo, item, valor_vigente, "
            "situacao, pareada_placa FROM carteira_placa"):
        cart.setdefault(row[1], []).append(row)
    trocas: dict = {}
    for termo_id, cnpj in conn.execute(
            "SELECT t.id, t.cnpj FROM contrato_termo t WHERE EXISTS (SELECT 1 FROM contrato_evento e "
            "WHERE e.termo_id=t.id AND e.acao=?)", (motor.SAI,)):
        ev = conn.execute("SELECT acao, placa_chave FROM contrato_evento WHERE termo_id=?",
                          (termo_id,)).fetchall()
        sai = [k for a, k in ev if a == motor.SAI]
        entra = [k for a, k in ev if a == motor.ENTRA]
        if len(sai) == 1 and len(entra) == 1:      # só 1:1 se prova
            trocas.setdefault(cnpj, {})[entra[0]] = sai[0]

    clientes = []
    for cnpj, linhas in cart.items():
        if cnpj not in ativas:
            continue
        com_valor = {r[3] for r in linhas if r[8] == COBRAVEL and r[7] not in (None, "")}
        sem_par = [(k, t) for k, t in ativas[cnpj].items() if k not in com_valor]
        soltas = [r for r in linhas if r[3] not in ativas[cnpj] and not r[9]
                  and r[7] not in (None, "")]
        if not sem_par or not soltas:
            continue
        por_chave = {r[3]: r for r in soltas}
        itens = []
        for k, texto in sorted(sem_par, key=lambda x: x[1] or x[0]):
            sug = None
            antiga = trocas.get(cnpj, {}).get(k)
            if antiga and antiga in por_chave:
                sug = ("substituicao", por_chave[antiga])
            if not sug:
                for r in soltas:
                    if chave(r[4]) == k or (_normal(r[4]) and _normal(r[4]) == _normal(texto)):
                        sug = ("placa_igual", r)
                        break
            if not sug:
                for r in soltas:
                    if _sufixo_chassi(r[3], k):
                        sug = ("chassi", r)
                        break
            itens.append({"placa_chave": k, "placa_texto": texto,
                          "sugestao": ({"regra": sug[0], "carteira_placa_id": sug[1][0],
                                        "placa_texto": sug[1][4], "valor": sug[1][7]}
                                       if sug else None)})
        clientes.append({
            "cnpj": cnpj,
            "nome": (conn.execute("SELECT nome FROM contrato_cliente WHERE cnpj=?", (cnpj,))
                     .fetchone() or [None])[0],
            "valores": sorted({r[7] for r in linhas if r[7]}),
            "contrato_sem_par": itens,
            "carteira_sem_contrato": [
                {"id": r[0], "numero": r[2], "placa_chave": r[3], "placa_texto": r[4],
                 "placa_tipo": r[5], "item": r[6], "valor": r[7], "situacao": r[8]} for r in soltas],
        })
    clientes.sort(key=lambda c: -len(c["contrato_sem_par"]))
    # As já casadas (para o Desfazer): a linha some de `clientes` quando casa.
    casadas = [dict(zip(["id", "cnpj", "placa_chave", "placa_texto", "valor", "por", "criado_em"], r))
               for r in conn.execute(
                   "SELECT id, cnpj, placa_chave, placa_texto, valor_vigente, por, criado_em "
                   "FROM carteira_placa WHERE fonte=? AND situacao=? ORDER BY id DESC",
                   (FONTE_PAREAMENTO, COBRAVEL))]
    return {"clientes": clientes, "casadas": casadas,
            "placas": sum(len(c["contrato_sem_par"]) for c in clientes)}


class Recusa(ValueError):
    """Pareamento recusado por regra: 400 com a frase."""


def casar(conn, cnpj: str, placa_contrato: str, carteira_placa_id: int, por: str) -> dict:
    garantir(conn)
    k = chave(placa_contrato)
    if _situacao_no_contrato(conn, cnpj, k) not in SUSTENTADA:
        raise Recusa(f"{placa_contrato} não está ativa no contrato deste cliente")
    if any(v not in (None, "") for *_x, v in _cobraveis(conn, cnpj, k)):
        raise Recusa(f"{placa_contrato} já tem valor no inventário")
    r = conn.execute("SELECT cnpj, numero, item, valor_vigente, placa_texto, pareada_placa "
                     "FROM carteira_placa WHERE id=?", (carteira_placa_id,)).fetchone()
    if not r or r[0] != cnpj:
        raise Recusa("a linha da carteira não é deste cliente")
    ocnpj, numero, item, valor, texto_planilha, pareada = r
    if pareada:
        raise Recusa(f"a linha da planilha ({texto_planilha}) já foi casada com {pareada}")
    if valor in (None, ""):
        raise Recusa("a linha da planilha não tem valor")
    texto = conn.execute("SELECT placa_texto FROM contrato_placa WHERE cnpj=? AND placa_chave=?",
                         (cnpj, k)).fetchone()[0]
    motivo = f"pareada com a linha {carteira_placa_id} da planilha ({texto_planilha})"
    conn.execute("DELETE FROM carteira_placa WHERE cnpj=? AND placa_chave=? AND situacao=? "
                 "AND (valor_vigente IS NULL OR trim(valor_vigente)='')", (cnpj, k, COBRAVEL))
    cur = conn.execute(
        """INSERT INTO carteira_placa (cnpj, numero, placa_chave, placa_texto, placa_tipo, item,
               valor_vigente, valor_motivo, vigente_desde, situacao, fonte, por, criado_em)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (cnpj, numero, k, texto, _tipo_da_placa(texto, k), item, valor, motivo,
         date.today().strftime("%Y-%m"), COBRAVEL, FONTE_PAREAMENTO, por, _agora()))
    conn.execute("UPDATE carteira_placa SET pareada_placa=? WHERE id=?", (k, carteira_placa_id))
    _ficha(conn, cnpj=cnpj, numero=numero, k=k, item=item, acao="ENTRA", de=None, para=valor,
           comp=date.today().strftime("%Y-%m"), fonte=FONTE_PAREAMENTO, motivo=motivo, por=por,
           termo_id=None)
    return {"cnpj": cnpj, "placa_chave": k, "valor": valor, "carteira_placa_id": cur.lastrowid}


def desfazer(conn, cnpj: str, placa_contrato: str, por: str) -> dict:
    garantir(conn)
    k = chave(placa_contrato)
    r = conn.execute("SELECT id, numero, item, valor_vigente FROM carteira_placa WHERE cnpj=? "
                     "AND placa_chave=? AND fonte=? AND situacao=?",
                     (cnpj, k, FONTE_PAREAMENTO, COBRAVEL)).fetchone()
    if not r:
        raise Recusa(f"{placa_contrato} não tem pareamento a desfazer")
    lid, numero, item, valor = r
    entra = conn.execute("SELECT id FROM carteira_ficha WHERE cnpj=? AND placa_chave=? AND "
                         "acao='ENTRA' AND fonte=? AND anula_id IS NULL ORDER BY id DESC LIMIT 1",
                         (cnpj, k, FONTE_PAREAMENTO)).fetchone()
    conn.execute("DELETE FROM carteira_placa WHERE id=?", (lid,))
    conn.execute("UPDATE carteira_placa SET pareada_placa=NULL WHERE cnpj=? AND pareada_placa=?",
                 (cnpj, k))
    conn.execute(
        """INSERT INTO carteira_ficha (cnpj, numero, placa_chave, item, acao, valor_de, valor_para,
               competencia, fonte, motivo, por, criado_em, anula_id)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (cnpj, numero, k, item or "", "ANULA", valor, None, date.today().strftime("%Y-%m"),
         FONTE_PAREAMENTO, "pareamento desfeito", por, _agora(), entra[0] if entra else None))
    return {"cnpj": cnpj, "placa_chave": k, "desfeito": True}
