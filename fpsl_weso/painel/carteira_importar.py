"""Importa as 286 planilhas para a carteira. UMA PASSADA (D26). 2026-12-02.

Spec: `Desktop\\Fin+Cont -Definitivo.md` §6.1 e §11.5. Tabelas:
`carteira_tabelas.py`.

🚨 NASCE EM MODO RELATÓRIO. Sem `--aplicar` ele **não grava nada** e imprime
quantas linhas entrariam e **quantas são recusadas, com o motivo de cada
recusa** -- nunca só "importado" (§6.1). A razão é a D6 levada a sério: a
planilha virou **lei**, e lei que entra sem ninguém ler o que ela diz é o
`car_evento` vazio pelo outro lado.

🚨 A PLANILHA É CARNÊ DE 12 PARCELAS, e é a coisa mais importante deste módulo.
📏 Medido em 02/12: dos 729 contratos que faturam em 10/2026, **171** não têm
linha em 12/2026 e só **14** por cancelamento; os outros **157 param exatamente
na parcela 12**, valendo **R$ 29.449,85**. Logo a planilha é **lei até o
`--ate`** (o último mês executado) e, depois dele, apenas a **cauda do carnê**:
guardada com `futura = 1`, para conferência, **nunca** como fato. Copiar o
futuro cobraria R$ 123.976 em 12/2026 onde o mês equivalente foi R$ 160.357.

🔵 D29, dele: *"o contrato deve nascer e subir com os dados do cliente e
planilha, placas e valores e dai ter uma ficha que vai receber essas
alterações"*. Então o importador produz **quatro coisas**, nesta ordem:
  1. `carteira_executado` -- a planilha, linha por linha, como veio;
  2. `carteira_contrato`  -- um por (cnpj, número), com o dia de vencimento;
  3. `carteira_placa`     -- a placa e o **valor vigente**, tirado da ÚLTIMA
                             competência executada de cada contrato;
  4. `carteira_ficha`     -- a movimentação derivada do histórico: `ENTRA`
                             quando a placa aparece, `VALOR` quando o valor
                             muda entre competências, `SAI` no cancelamento,
                             `FIM_CARNE` quando o carnê acaba e a planilha
                             não traz mais a placa, e `RESERVA` quando a CTR
                             assinada não sustenta.

🚨 D30, DELE, E É A REGRA QUE DECIDE DINHEIRO: *"é só seguir o que estiver na
planilha"* -- que é a D6 ao pé da letra (*"o que deverá ser cobrado no dia
05/12, por exemplo, + alterações − alterações"*). Logo **nada se cobra por
inferência**: placa cujo carnê terminou e que a planilha não lista mais fica
`CALADA`, e vai para auditoria, não para cobrança. 📏 A primeira versão deste
módulo a chamava de renovada e punha **R$ 29.541,57** de **310 placas** em
dezembro -- uma delas calada desde 03/2026.

⚠️ ONDE A COBRANÇA DE UM MÊS SE LÊ, depois disto: na `carteira_executado`
daquela competência, que é a palavra da planilha. O `valor_vigente` da
`carteira_placa` é o valor do contrato -- serve às alterações da ficha e aos
meses que a planilha não alcança, nunca para ressuscitar placa calada.

🚨 VALOR COMO VEIO (pendência 12, dele): `'81,9055'` entra inteiro. As 2 casas
da D5 acontecem na tela. 📏 Arredondar aqui derrubaria 774 conciliações.

🚨 PLACA COMO VEIO (D14), e a chave pela `chave()` de `contratos_eventos.py` --
**copiada, nunca reescrita**: em 02/12 eu reescrevi e a amarração deu 49% em
vez de 76%.

⚠️ AS LINHAS `CANCELADA` SÃO GRAVADAS NO EXECUTADO, e isto é uma escolha que
merece ser dita: o §6.1 diz *"CANCELADA não entra: não é cobrança"*, e ela
**não** vira placa cobrável nem valor vigente. Mas é ela que diz à ficha que a
placa **saiu** -- jogá-la fora faria o `SAI` desaparecer e o cancelamento
viraria silêncio. Ela entra como registro, com `marca = 'cancelada'`, e nenhum
caminho de cobrança a lê.
"""
import collections
import os
import re
import unicodedata
from datetime import datetime, timezone

try:                                   # dentro do painel
    from . import carteira_tabelas as ct
except ImportError:                    # exercitado solto, na cópia
    import carteira_tabelas as ct

CORTE = "2025-12"          # D9: de 12/2025 em diante
RE_COMP = re.compile(r"^\s*(\d{2})/(\d{4})\s*$")
RE_HCONTROL = re.compile(r"hControl\s*:\s*([\d\.,]+)", re.I)


# ─────────────────────────────────────────────────────────────────────────────
# Leitura
# ─────────────────────────────────────────────────────────────────────────────
def chave(identificador) -> str:
    """🚨 CÓPIA LITERAL de `contratos_eventos.chave()` (equivalência Mercosul).

    Copiada, e não importada, porque este módulo roda também solto contra uma
    cópia do banco, sem o pacote. Se a de lá mudar, esta tem de mudar junto --
    e é por isso que o teste compara as duas.
    """
    t = unicodedata.normalize("NFKD", str(identificador or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).upper()
    t = re.sub(r"^\s*CH(ASSI|SS)\s*:?\s*", "", t)
    t = re.sub(r"^\(RD\)\s*", "", t)
    t = re.sub(r"[^A-Z0-9]", "", t)
    if re.fullmatch(r"[A-Z]{3}\d[A-J0-9]\d{2}", t) and t[4].isdigit():
        return t[:4] + "ABCDEFGHIJ"[int(t[4])] + t[5:]
    return t


def tipo_da_placa(texto: str, k: str) -> str:
    if str(texto).strip() == "(em branco)" or not k:
        return ct.EM_BRANCO
    if len(k) >= 15:
        return ct.CHASSI
    if re.match(r"^\s*COD\s*:", str(texto), re.I):
        return ct.CODIGO
    if re.fullmatch(r"[A-Z]{3}\d[A-J0-9]\d{2}", k):
        return ct.PLACA_BR
    return ct.OUTRO


def texto_do_valor(v):
    """O valor da célula no formato da CASA: `'81,9055'`, vírgula decimal.

    🚨 ESTE FOI UM DEFEITO MEU, EM PRODUÇÃO, E A LIÇÃO VALE MAIS QUE O
    CONSERTO. A célula vem do `openpyxl` como **float**, e eu gravei `str(v)` --
    `'89.9'`, com ponto. O somador da casa (`car_prefatura._centavos`) trata
    ponto como **separador de milhar**: ele lê `'89.9'` como `899` e devolve
    R$ 899,00. 📏 O efeito medido na pré-fatura de 12/2026 foi um total de
    **R$ 654.172.070,00** no lugar de R$ 141.274,08 -- e quem pegou foi a
    conferência de **estado** depois da carga (`M17` linha 5), não a suíte:
    nenhum teste olhava o formato do texto que eu escrevia.

    ⚠️ Guardar "como veio" (pendência 12, dele) é guardar **o valor**, não o
    `repr` do float: os 4 decimais ficam todos, sem arredondar, e o
    arredondamento continua acontecendo só ao somar e ao mostrar.
    """
    from decimal import Decimal, InvalidOperation
    if v in (None, ""):
        return None
    if isinstance(v, str):
        s = v.strip()
        # Já no formato da casa (`1.234,56` ou `89,9`): não se mexe.
        if "," in s:
            return s
        if not s:
            return None
    else:
        s = str(v)
    try:
        d = Decimal(s)
    except InvalidOperation:
        return str(v).strip()        # não numérico: vai como veio, e a soma
                                     # o põe em `nao_somados` com o motivo
    texto = format(d.normalize(), "f")    # sem notação científica
    return texto.replace(".", ",")


def competencia(valor):
    m = RE_COMP.match(str(valor or ""))
    return "%s-%s" % (m.group(2), m.group(1)) if m else None


def dia_do_vencimento(valor):
    if valor in (None, ""):
        return None
    if hasattr(valor, "day"):
        return valor.day
    m = re.search(r"^(\d{4})-(\d{2})-(\d{2})", str(valor))
    if m:
        return int(m.group(3))
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", str(valor))
    return int(m.group(1)) if m else None


def ler_pasta(pasta: str):
    """Lê as planilhas e devolve as linhas já normalizadas. Nada de banco."""
    import openpyxl
    for nome in sorted(os.listdir(pasta)):
        if not nome.lower().endswith(".xlsx"):
            continue
        m = re.search(r"-\s*([\dA-Za-z]+)\s*\.xlsx$", nome)
        doc = re.sub(r"\D", "", m.group(1)) if m else ""
        wb = openpyxl.load_workbook(os.path.join(pasta, nome),
                                    read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        for linha in ws.iter_rows(values_only=True):
            if not linha or len(linha) < 8:
                continue
            comp, parcela, venc, numero, item, placa, valor, situacao = linha[:8]
            texto_placa = str(placa or "")
            if "TOTAL DO MES" in texto_placa.upper():
                continue
            c = competencia(comp)
            if not c or c < CORTE:
                continue
            su = str(situacao or "").upper()
            k = chave(texto_placa) if texto_placa.strip() != "(em branco)" else ""
            yield {
                "arquivo": nome, "cnpj": doc,
                "numero": str(numero).strip() if numero not in (None, "") else "",
                "item": str(item).strip() if item not in (None, "") else "",
                "placa_chave": k, "placa_texto": texto_placa,
                "placa_tipo": tipo_da_placa(texto_placa, k),
                "competencia": c,
                "parcela": str(parcela).strip() if parcela not in (None, "") else None,
                "vencimento": str(venc) if venc not in (None, "") else None,
                "dia": dia_do_vencimento(venc),
                "valor": texto_do_valor(valor),
                "situacao": str(situacao or ""),
                "cancelada": "CANCELADA" in su,
                "nao_gerou": "GEROU" in su,
                "em_branco": "PLACA EM BRANCO" in su or k == "",
            }
        wb.close()


def escrever_dump(linhas, caminho: str) -> int:
    """Grava as linhas já normalizadas em JSONL, uma por linha.

    🚨 EXISTE PORQUE O VENV DA PRODUÇÃO NÃO TEM `openpyxl`, e instalar pacote
    em produção é mudança de ambiente -- decisão dele, não minha. Então a
    leitura do `.xlsx` acontece onde o pacote existe, e o que sobe é o dump
    mais as 286 planilhas originais (3,3 MB), para a procedência continuar na
    VPS: *"tudo mora na VPS"*.

    ⚠️ Cada linha carrega o `arquivo` de onde saiu. Sem isso o dump seria uma
    segunda verdade sem origem, e origem é o que esta frente inteira cobra.
    """
    import json
    n = 0
    with open(caminho, "w", encoding="utf-8") as f:
        for l in linhas:
            f.write(json.dumps(l, ensure_ascii=False) + chr(10))
            n += 1
    return n


def ler_dump(caminho: str):
    """Lê o JSONL do `escrever_dump`. Mesma forma de linha do `ler_pasta`."""
    import json
    with open(caminho, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if linha:
                yield json.loads(linha)


# ─────────────────────────────────────────────────────────────────────────────
# A CTR, só para carimbar o reservado (D24). Leitura, nunca escrita (D28).
# ─────────────────────────────────────────────────────────────────────────────
def situacao_na_ctr(conn) -> dict:
    return {(re.sub(r"\D", "", c), p): s for c, p, s in conn.execute(
        "SELECT cnpj, placa_chave, situacao FROM contrato_placa")}


def termos_da_base(conn) -> dict:
    d = {}
    for c, n, i in conn.execute("SELECT cnpj, numero, id FROM contrato_termo"):
        d.setdefault((re.sub(r"\D", "", c), str(n).strip()), i)
    return d


def motivo_da_reserva(tipo: str, sit) -> str:
    if tipo == ct.EM_BRANCO:
        return ct.RESERVA_SEM_PLACA
    if tipo == ct.CHASSI:
        return ct.RESERVA_CHASSI
    if sit is None:
        return ct.RESERVA_SEM_CTR
    return {"RESCINDIDA": ct.RESERVA_RESCINDIDA,
            "SUBSTITUIDA": ct.RESERVA_SUBSTITUIDA,
            "EM_AVISO_PREVIO": ct.RESERVA_AVISO}.get(sit, "")


# ─────────────────────────────────────────────────────────────────────────────
# O trabalho
# ─────────────────────────────────────────────────────────────────────────────
def montar(linhas, ate: str, ctr: dict, termos: dict) -> dict:
    """Transforma as linhas nas quatro tabelas. Puro: não toca banco."""
    recusas = collections.Counter()
    exemplos = collections.defaultdict(list)
    vistos = set()
    executado, por_contrato = [], collections.defaultdict(list)
    dias = collections.defaultdict(collections.Counter)

    for l in linhas:
        if not l["cnpj"] or not l["numero"]:
            recusas["sem cnpj ou sem numero de contrato"] += 1
            if len(exemplos["sem cnpj ou sem numero de contrato"]) < 3:
                exemplos["sem cnpj ou sem numero de contrato"].append(
                    "%s %s %s" % (l["arquivo"][:28], l["competencia"], l["placa_texto"]))
            continue
        k = (l["cnpj"], l["numero"], l["placa_chave"], l["item"], l["competencia"])
        if k in vistos:
            # 🚨 A colisão medida: 1 em 24.933 (PARTY TO GO, 8038, TMG9D15,
            # item 2, 07/2026). Recusada com motivo, NUNCA somada: somar
            # duplicata é inventar dinheiro.
            recusas["linha repetida na propria planilha"] += 1
            if len(exemplos["linha repetida na propria planilha"]) < 3:
                exemplos["linha repetida na propria planilha"].append(
                    "%s contrato %s placa %s item %s %s"
                    % (l["arquivo"][:24], l["numero"], l["placa_texto"],
                       l["item"], l["competencia"]))
            continue
        vistos.add(k)
        l["futura"] = 1 if l["competencia"] > ate else 0
        executado.append(l)
        por_contrato[(l["cnpj"], l["numero"])].append(l)
        if l["dia"] and not l["cancelada"]:
            dias[l["cnpj"]][l["dia"]] += 1

    contratos, placas, ficha = [], [], []
    for (cnpj, numero), ls in sorted(por_contrato.items()):
        executadas = [x for x in ls if not x["futura"]]
        # 🚨 Contrato que só existe no futuro é CAUDA DE CARNÊ, não contrato
        # novo: ele nasce sem valor vigente, e dizer isso é melhor que
        # inventar um.
        base = executadas or []
        ult = max((x["competencia"] for x in base), default=None)
        cancel = [x for x in ls if x["cancelada"]]
        encerrado = bool(cancel) and (
            ult is None or max(x["competencia"] for x in cancel) >= ult)
        conta = dias.get(cnpj) or collections.Counter()
        mais_comum = conta.most_common(1)[0][0] if conta else None
        contratos.append({
            "cnpj": cnpj, "numero": numero,
            "termo_id": termos.get((cnpj, numero)),
            "dia_vencimento": mais_comum, "dias_distintos": len(conta),
            "situacao": "ENCERRADO" if encerrado else "ATIVO",
            "vigente_desde": ult,
        })

        # ── o valor vigente: a ÚLTIMA competência executada de cada placa
        por_placa = collections.defaultdict(list)
        for x in ls:
            if not x["cancelada"]:
                por_placa[(x["placa_chave"], x["item"])].append(x)
        for (pk, item), xs in sorted(por_placa.items()):
            xs.sort(key=lambda x: x["competencia"])
            execs = [x for x in xs if not x["futura"]]
            fonte_valor = execs[-1] if execs else None
            saiu = any(c["placa_chave"] == pk and c["item"] == item for c in cancel)
            # 🚨 D30, dele: *"é só seguir o que estiver na planilha"*. Uma placa
            # cujo carnê terminou e que a planilha não lista mais **não é
            # cobrável por inferência**: ela fica `CALADA`, que é lista de
            # auditoria. Antes disto a situação dela era `COBRAVEL`, e isso
            # punha R$ 29.541,57 de 310 placas em dezembro -- uma calada desde
            # 03/2026 -- afirmando uma renovação que ninguém assinou.
            futuras = [x for x in xs if x["futura"]]
            calada = (not saiu and not futuras
                      and bool(execs) and execs[-1]["competencia"] < ate)
            sit_ctr = ctr.get((cnpj, pk)) if pk else None
            motivo = motivo_da_reserva(xs[-1]["placa_tipo"], sit_ctr)
            placas.append({
                "cnpj": cnpj, "numero": numero, "placa_chave": pk,
                "placa_texto": xs[-1]["placa_texto"],
                "placa_tipo": xs[-1]["placa_tipo"], "item": item,
                "valor_vigente": fonte_valor["valor"] if fonte_valor else None,
                "valor_motivo": None if fonte_valor else
                    "a planilha só traz esta placa em competência futura "
                    "(cauda do carnê): nenhum mês executado deu valor",
                "vigente_desde": fonte_valor["competencia"] if fonte_valor else None,
                "parcela_fim": _int(fonte_valor["parcela"]) if fonte_valor else None,
                "reservado": 1 if motivo else 0,
                "reservado_motivo": motivo or None,
                "situacao": "ENCERRADA" if saiu else ("CALADA" if calada
                                                      else "COBRAVEL"),
            })

            # ── a ficha: ENTRA, VALOR, SAI, FIM_CARNE, RESERVA
            comum = dict(cnpj=cnpj, numero=numero, placa_chave=pk, item=item,
                         fonte=ct.PLANILHA)
            ficha.append(dict(comum, acao=ct.ENTRA, valor_de=None,
                              valor_para=xs[0]["valor"],
                              competencia=xs[0]["competencia"], motivo=None))
            anterior = xs[0]["valor"]
            for x in xs[1:]:
                if x["valor"] != anterior:
                    ficha.append(dict(comum, acao=ct.VALOR, valor_de=anterior,
                                      valor_para=x["valor"],
                                      competencia=x["competencia"], motivo=None))
                    anterior = x["valor"]
            if saiu:
                # 🚨 A PRIMEIRA competência cancelada, nunca a última. Com
                # `max()` a ficha da `GHH 9D61` (Micro Cervejaria, contrato
                # 206) dizia que a placa saiu em **02/2027**, quando a própria
                # planilha escreve *"CANCELADA em 27/10/2026"* e o valor dela
                # já é 0 desde **10/2026**: quatro meses de mentira numa linha
                # do tempo. Achado olhando UM caso real, não pela suíte --
                # contagem certa com data errada passa verde.
                c = min(x["competencia"] for x in cancel
                        if x["placa_chave"] == pk and x["item"] == item)
                ficha.append(dict(comum, acao=ct.SAI, valor_de=anterior,
                                  valor_para=None, competencia=c,
                                  motivo="cancelada na planilha"))
            elif calada and fonte_valor:
                # 🚨 FATO, NÃO VEREDITO (D30). A linha diz o que aconteceu --
                # o carnê terminou e a planilha não traz mais esta placa -- e
                # **não conclui** que segue cobrando. 📏 155 de 157 param na
                # parcela 12; são 310 placas e R$ 29.541,57, e elas saem em
                # lista de auditoria, não em boleto.
                ficha.append(dict(comum, acao=ct.FIM_CARNE, valor_de=anterior,
                                  valor_para=None,
                                  competencia=fonte_valor["competencia"],
                                  motivo="carnê terminou na parcela %s em %s "
                                         "e a planilha não traz esta placa "
                                         "depois disso; sem cancelamento"
                                         % (fonte_valor["parcela"] or "?",
                                            fonte_valor["competencia"])))
            if motivo:
                ficha.append(dict(comum, acao=ct.RESERVA, valor_de=None,
                                  valor_para=None,
                                  competencia=ult or xs[-1]["competencia"],
                                  motivo=motivo))

    return {"executado": executado, "contratos": contratos, "placas": placas,
            "ficha": ficha, "recusas": dict(recusas),
            "exemplos_de_recusa": {k: v for k, v in exemplos.items()}}


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def gravar(conn, m: dict, por: str) -> dict:
    """Grava as quatro tabelas. Só é chamada com `--aplicar`."""
    agora = datetime.now(timezone.utc).isoformat()
    n = collections.Counter()
    for l in m["executado"]:
        conn.execute(
            """INSERT INTO carteira_executado
               (cnpj, numero, placa_chave, placa_texto, item, competencia,
                parcela, vencimento, valor, situacao_planilha, futura,
                importado_em, por)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (l["cnpj"], l["numero"], l["placa_chave"], l["placa_texto"],
             l["item"], l["competencia"], l["parcela"], l["vencimento"],
             l["valor"], l["situacao"], l["futura"], agora, por))
        n["executado"] += 1
    for c in m["contratos"]:
        conn.execute(
            """INSERT INTO carteira_contrato
               (cnpj, numero, termo_id, dia_vencimento, dias_distintos,
                situacao, vigente_desde, fonte, por, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (c["cnpj"], c["numero"], c["termo_id"], c["dia_vencimento"],
             c["dias_distintos"], c["situacao"], c["vigente_desde"],
             ct.PLANILHA, por, agora))
        n["contratos"] += 1
    for p in m["placas"]:
        conn.execute(
            """INSERT INTO carteira_placa
               (cnpj, numero, placa_chave, placa_texto, placa_tipo, item,
                valor_vigente, valor_motivo, vigente_desde, parcela_fim,
                reservado, reservado_motivo, situacao, fonte, por, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (p["cnpj"], p["numero"], p["placa_chave"], p["placa_texto"],
             p["placa_tipo"], p["item"], p["valor_vigente"], p["valor_motivo"],
             p["vigente_desde"], p["parcela_fim"], p["reservado"],
             p["reservado_motivo"], p["situacao"], ct.PLANILHA, por, agora))
        n["placas"] += 1
    for f in m["ficha"]:
        conn.execute(
            """INSERT INTO carteira_ficha
               (cnpj, numero, placa_chave, item, acao, valor_de, valor_para,
                competencia, fonte, motivo, por, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f["cnpj"], f["numero"], f["placa_chave"], f["item"], f["acao"],
             f["valor_de"], f["valor_para"], f["competencia"], f["fonte"],
             f["motivo"], por, agora))
        n["ficha"] += 1
    return dict(n)
