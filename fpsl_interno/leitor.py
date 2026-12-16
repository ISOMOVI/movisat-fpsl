"""Leitor de termos (PDF do Harmonit). O texto do PDF e DADO, nunca instrucao.
Uso: T, L = leitor.extrair(caminho_pdf, numero)
"""
import sys, os, re, json, csv, unicodedata
import pdfplumber



def sem_acento(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")


def dedup(s):
    # "TTOOTTAALL DDAA" -> "TOTAL DA" (negrito falso do wkhtmltopdf duplica cada caractere)
    toks = s.split(" ")
    out = []
    for t in toks:
        if len(t) >= 2 and len(t) % 2 == 0 and all(t[i] == t[i + 1] for i in range(0, len(t), 2)):
            out.append(t[::2])
        else:
            out.append(t)
    return " ".join(out)


def norm(s):
    if s is None:
        return ""
    s = dedup(re.sub(r"\s+", " ", s.replace("\n", " ")).strip())
    return sem_acento(s).upper()


def plano(s):
    return re.sub(r"\s+", " ", (s or "").replace("\n", " ")).strip()


RE_MOEDA = re.compile(r"R\$\s*(\d[\d.]*(?:,\d{1,2})?)")


def centavos(txt):
    """'1.234,56' -> (123456, aviso). Formato brasileiro; anota anomalias em vez de adivinhar calado."""
    t = txt.strip().rstrip(".")
    aviso = ""
    if "," in t:
        inteiro, dec = t.split(",", 1)
        inteiro = inteiro.replace(".", "")
        if len(dec) == 1:
            aviso = "uma casa decimal no original (%s)" % txt
            dec = dec + "0"
        return int(inteiro) * 100 + int(dec), aviso
    m = re.fullmatch(r"(\d+)\.(\d{2})", t)
    if m:
        return int(m.group(1)) * 100 + int(m.group(2)), "ponto como decimal no original (%s)" % txt
    return int(t.replace(".", "")) * 100, "sem centavos no original (%s)" % txt


def moedas(cel):
    """Lista de (texto, centavos, aviso) de todos os 'R$ x' da celula, na ordem."""
    out = []
    for m in RE_MOEDA.finditer(cel or ""):
        c, a = centavos(m.group(1))
        out.append(("R$ " + m.group(1), c, a))
    return out


def chave_placa(p):
    return re.sub(r"[\s\-]", "", (p or "").upper())


RE_PLACA = r"[A-Z]{3}\s?\d[A-Z0-9]\d{2}"
RE_CHASSI = re.compile(r"CHASSI\s*:?\s*([A-HJ-NPR-Z0-9]{17})", re.I)


def parte_veiculo(cel):
    """Celula 'descricao - PLACA' -> dict(veiculo, placa, chassi, vaga, obs, aviso)."""
    r = {"veiculo": "", "placa": "", "chassi": "", "vaga": False, "obs": "", "aviso": ""}
    bruto = (cel or "").strip()
    if not bruto:
        r["vaga"] = True
        r["aviso"] = "linha de veiculo em branco (vaga)"
        return r
    linhas = [l.strip() for l in bruto.split("\n") if l.strip()]
    mc = RE_CHASSI.search(bruto)
    # linha extra de observacao (ex.: 'Documento do veiculo encaminhado dia ... - Chassi: ...')
    obs = []
    princ = []
    for l in linhas:
        if princ and re.match(r"(?i)documento do ve[ií]culo|obs", l):
            obs.append(l)
        elif obs:
            obs.append(l)
        else:
            princ.append(l)
    # celula com DOIS veiculos (cada linha termina em '- PLACA'): mesmo padrao das celulas com dois valores -> o ultimo e o vigente
    com_placa = [l for l in princ if re.search(r"-\s*" + RE_PLACA + r"(?:\s*\(RD\))?\s*$", l)]
    if len(com_placa) >= 2 and len(com_placa) == len(princ):
        r2 = parte_veiculo(princ[-1])
        ant = "; ".join(princ[:-1])
        r2["obs"] = (" ".join(obs) + " " if obs else "") + "celula com dois veiculos: '%s' e '%s'; usei o ULTIMO como vigente (o texto nao mostra qual esta riscado)" % (ant, princ[-1])
        r2["aviso"] = "celula com dois veiculos (%s); usei o ultimo" % " / ".join(re.search(RE_PLACA + r"(?:\s*\(RD\))?\s*$", l).group(0).strip() for l in princ)
        if mc:
            r2["chassi"] = mc.group(1).upper()
        return r2
    txt = " ".join(princ)
    r["obs"] = " ".join(obs)
    if mc:
        r["chassi"] = mc.group(1).upper()
    if re.fullmatch(r"(?i)a\s+definir", txt):
        r["vaga"] = True
        r["placa"] = txt
        return r
    # 0) a celula traz so a placa, sem descricao do veiculo
    if re.fullmatch(RE_PLACA + r"(?:\s*\(RD\))?", txt):
        r["placa"] = txt
        r["aviso"] = "celula so com placa (sem descricao do veiculo)"
        return r
    # 1) placa de formato usual depois de um hifen
    ms = list(re.finditer(r"-\s*(" + RE_PLACA + r"(?:\s*\(RD\))?)\s*$", txt))
    if ms:
        m = ms[-1]
        r["placa"] = m.group(1).strip()
        r["veiculo"] = txt[: m.start()].strip(" -")
        return r
    # 2) depois do ultimo ' - ' e placa, qualquer formato
    ms = list(re.finditer(r"\s-\s*|-\s+", txt))
    if ms:
        m = ms[-1]
        cauda = txt[m.end():].strip()
        if cauda and not re.match(r"(?i)chassi", cauda) and len(cauda) <= 20:
            r["placa"] = cauda
            r["veiculo"] = txt[: m.start()].strip()
            if not re.fullmatch(RE_PLACA, cauda):
                r["aviso"] = "identificador depois do hifen fora do formato usual de placa"
            return r
    # 3) sem hifen: placa de formato usual no fim
    m = re.search(r"(" + RE_PLACA + r")\s*$", txt)
    if m:
        r["placa"] = m.group(1)
        r["veiculo"] = txt[: m.start()].strip(" -,")
        r["aviso"] = "placa sem hifen separador no original"
        return r
    r["veiculo"] = txt
    r["aviso"] = "sem placa nem chassi nesta linha" if not r["chassi"] else "so chassi"
    return r


# ---------------------------------------------------------------- leitura do PDF
def ler_pdf(caminho):
    paginas = []
    with pdfplumber.open(caminho) as pdf:
        for i, pg in enumerate(pdf.pages, 1):
            achadas = pg.find_tables()
            boxes = [t.bbox for t in achadas]

            def fora(obj, boxes=boxes):
                if obj.get("object_type") != "char":
                    return True
                cx = (obj["x0"] + obj["x1"]) / 2
                cy = (obj["top"] + obj["bottom"]) / 2
                return not any(x0 <= cx <= x1 and t0 <= cy <= b1 for (x0, t0, x1, b1) in boxes)

            paginas.append({
                "n": i,
                "texto": pg.extract_text() or "",
                "fora": pg.filter(fora).extract_text() or "",
                "tabelas": [{"top": t.bbox[1], "linhas": t.extract()} for t in achadas],
                "imagens": len(pg.images),
                "anots": len(pg.annots or []),
            })
    return paginas


def tipo_tabela(linhas):
    cab = [norm(c) for c in linhas[0]]
    j = " | ".join(cab)
    todas = " | ".join(norm(c) for l in linhas[:3] for c in l)
    if "QTD | DESCRICAO | VALOR UNITARIO | VALOR TOTAL | TIPO" in todas:
        return "SERVICOS"
    if j.startswith("TOTAL A VISTA") or "TOTAL MENSAL POR VEICULO" in todas and len(linhas[0]) == 1:
        return "TOTAIS"
    if "VEICULO E PLACA OU CHASSIS DO VEICULO" in j:
        return "VEICULOS"
    if j.startswith("VEICULO | PLACA | DOCUMENTO REFERENCIA"):
        return "RESC_VEIC"
    if j.startswith("VEICULO | PLACA | ORDEM DE SERVICO"):
        return "ADIT_OS"
    if j.startswith("QUANTIDADE | ACESSORIOS"):
        return "RESC_ACESS"
    if j.startswith("QTD | DESCRICAO | VALOR POR VEICULO"):
        return "RESC_VALORES"
    if j.startswith("VALOR TOTAL DA RESCISAO"):
        return "RESC_TOTAL"
    if j.startswith("VEICULOS QUE SAIRAO DO CONTRATO"):
        return "SUBST"
    if j.startswith("EQUIPAMENTOS E ACESSORIOS | TIPO"):
        return "EQUIP_ACAO"
    if j.startswith("QUANTIDADE | EQUIPAMENTOS E ACESSORIOS"):
        return "UPG_EQUIP"
    if "NOVO VALOR MENSAL" in j and ("VEICULOS A MIGRAR" in j or "VEICULO - PLACA" in j):
        return "UPG"
    if j.startswith("TOTAL DA MIGRACAO"):
        return "UPG_TOTAL"
    if "EQUIPAMENTO - ACESSORIOS - ID" in j:
        return "RESS_ITENS"
    if j.startswith("QTD | DESCRICAO | VALOR TOTAL UNITARIO"):
        return "RESS_VALORES"
    if j.startswith("VALOR TOTAL DO RESSARCIMENTO"):
        return "RESS_TOTAL"
    if j.startswith("RAZAO SOCIAL"):
        return "FICHA"
    if "NOME COMPLETO" in cab[0]:
        return "PESSOAS"
    if j.startswith("DE - ANTIGO TITULAR"):
        return "TRANSF_PARTES"
    if j.startswith("PLACA | MODELO | CONTRATO ATUAL"):
        return "TRANSF_VEIC"
    if j.startswith("QUANTIDADE | DESCRICAO | VALOR UNITARIO | VALOR TOTAL"):
        return "EMPR_ITENS"
    if j.startswith("VENCIMENTO | REFERENCIA"):
        return "DEBITOS"
    if j.startswith("CENTRAL EXCLUSIVA PARA"):
        return "ANEXO_CENTRAL"
    if j.startswith("FRANQUIA MENSAL"):
        return "ANEXO_PRONTA"
    return "?"


def juntar_tabelas(paginas):
    """Lista de (tipo, linhas, pagina). Tabela sem cabecalho reconhecido no topo da pagina = continuacao da anterior."""
    out = []
    for p in paginas:
        for k, t in enumerate(p["tabelas"]):
            linhas = [l for l in t["linhas"]]
            vazia = lambda l: all((c or "").strip() == "" for c in l)
            tp = tipo_tabela(linhas) if linhas else "?"
            if tp == "?" and out and k == 0:
                corpo = [l for l in linhas if not vazia(l)]
                ant = out[-1]
                if not corpo:
                    continue
                if len(corpo[0]) == len(ant[1][0]):
                    ant[1].extend(corpo)
                    ant[3].append("continua na pag %d" % p["n"])
                    continue
            # tira linhas totalmente vazias do fim (quebra de pagina)
            while linhas and vazia(linhas[-1]):
                linhas.pop()
            out.append([tp, linhas, p["n"], []])
    return out


# ---------------------------------------------------------------- interpretacao
def extrair(caminho, numero):
    pags = ler_pdf(caminho)
    tabs = juntar_tabelas(pags)
    texto = "\n".join(p["texto"] for p in pags)
    fora = "\n".join(p["fora"] for p in pags)
    fora_p1 = pags[0]["fora"]
    T = {
        "termo": numero, "arquivo": os.path.basename(caminho), "paginas": len(pags), "chars": len(texto),
        "tipo_escrito": "", "classe": "", "subclasse": "", "classe_como_decidi": "",
        "emissora": "", "emissora_evidencia": "",
        "cliente_nome": "", "cliente_doc_original": "", "cliente_doc_digitos": "", "cliente_doc_tipo": "",
        "cliente_doc_onde": "", "signatario": "",
        "outro_titular_papel": "", "outro_titular_nome": "", "outro_titular_doc": "", "outro_titular_contrato": "",
        "data_emissao": "", "data_inicio_vigencia": "", "data_assinatura": "", "outras_datas": "",
        "sinal_assinatura": "", "citados": "", "sistema_plano": "", "fidelidade_meses": "", "vigencia_contrato_meses": "",
        "dia_vencimento": "", "forma_pagamento": "", "n_veiculos": 0, "n_vagas": 0, "placas": "",
        "mensal_por_veiculo_txt": "", "mensal_por_veiculo_cent": "", "mensal_total_cent": "", "valor_por_placa": "",
        "mensal_como": "", "total_a_vista_txt": "", "total_a_vista_cent": "", "adesao_cent": "", "instalacao_cent": "",
        "aviso_previo_dias": "", "aviso_previo_cent": "", "multa_cent": "", "taxa_retirada_cent": "",
        "taxa_substituicao_txt": "", "taxa_migracao_cent": "", "ressarcimento_cent": "",
        "total_rescisao_txt": "", "total_rescisao_cent": "", "rescisao_isencao": "", "total_rescisao_devido_cent": "", "modalidade_rescisao": "",
        "mensal_anterior_por_veiculo_txt": "", "mensal_anterior_por_veiculo_cent": "", "diferenca_por_veiculo_cent": "", "diferenca_total_cent": "",
        "observacoes": "", "avisos_extrator": "",
    }
    L = []       # linhas
    avisos = []
    obs = []
    cit = []     # (numero, contexto)

    def linha(**kw):
        base = {"termo": numero, "seq": len(L) + 1, "tipo_linha": "", "papel": "", "papel_detalhe": "",
                "placa_original": "", "placa_chave": "", "vaga": "", "veiculo": "", "chassi": "", "equipamento": "",
                "item_servico": "", "quantidade": "", "valor_unit_txt": "", "valor_unit_cent": "",
                "valor_unit_original_txt": "", "valor_mensal_txt": "", "valor_mensal_cent": "",
                "valor_mensal_anterior_txt": "", "valor_mensal_anterior_cent": "", "diferenca_mensal_cent": "",
                "valor_total_txt": "", "valor_total_cent": "", "tipo_cobranca": "", "doc_referencia": "",
                "contrato_destino": "", "os_citada": "", "observacao": "", "pagina": ""}
        base.update(kw)
        base["placa_chave"] = chave_placa(base["placa_original"]) if base["placa_original"] and not base["vaga"] else ""
        L.append(base)
        return base

    tn = norm(texto)
    tem = lambda tp: [t for t in tabs if t[0] == tp]

    # ---- tipo escrito / classe
    if tem("FICHA") and "CONTRATO DE LOCACAO DE EQUIPAMENTO" in tn:
        T["tipo_escrito"] = "FICHA CADASTRAL + CONTRATO DE LOCAÇÃO DE EQUIPAMENTO E FORNECIMENTO DE SERVIÇO DE MONITORAMENTO (anexo: 'Contrato nº %s')" % numero
        T["classe"] = "CONTRATO"; T["classe_como_decidi"] = "titulo do documento"
    elif "TERMO DE EMPRESTIMO DE BENS MATERIAIS" in tn:
        T["tipo_escrito"] = "TERMO DE EMPRÉSTIMO DE BENS MATERIAIS PARA TESTE GRATUITO"
        T["classe"] = "OUTRO"; T["subclasse"] = "EMPRESTIMO_TESTE"; T["classe_como_decidi"] = "titulo do documento"
    elif "TERMO DE TRANSF. DE TIT.: RESCISAO" in tn:
        T["tipo_escrito"] = "TERMO DE TRANSF. DE TIT.: RESCISÃO — TRANSFERENCIA DE TITULARIDADE: ANTIGO TITULAR"
        T["classe"] = "TRANSFERENCIA"; T["subclasse"] = "ANTIGO_TITULAR"; T["classe_como_decidi"] = "titulo do documento"
    elif norm(fora_p1).startswith("ANTIGO TITULAR:") and "TERMO DE RESCISAO" in tn:
        T["tipo_escrito"] = "Antigo Titular: TERMO DE RESCISÃO (Distrato)"
        T["classe"] = "TRANSFERENCIA"; T["subclasse"] = "ANTIGO_TITULAR"; T["classe_como_decidi"] = "cabecalho 'Antigo Titular:' + titulo"
    elif norm(fora_p1).startswith("NOVO TITULAR:"):
        T["tipo_escrito"] = "Novo Titular: (sem título de termo) Descrição dos serviços e acessórios"
        T["classe"] = "TRANSFERENCIA"; T["subclasse"] = "NOVO_TITULAR"; T["classe_como_decidi"] = "cabecalho 'Novo Titular:'"
    elif "TERMO DE RESSARCIMENTO DE EQUIPAMENTOS" in tn:
        T["tipo_escrito"] = "TERMO DE RESSARCIMENTO DE EQUIPAMENTOS E RESCISÃO DE VEÍCULOS"
        T["classe"] = "RESSARCIMENTO"; T["classe_como_decidi"] = "titulo do documento"
    elif "TERMO DE RESCISAO" in tn and re.search(r"DISTRATO N", tn):
        T["tipo_escrito"] = "TERMO DE RESCISÃO (Distrato)"
        T["classe"] = "RESCISAO"; T["classe_como_decidi"] = "titulo do documento"
        if "ADITAMENTO AO TERMO DE RESCISAO" in tn:
            T["tipo_escrito"] += " + ADITAMENTO AO TERMO DE RESCISÃO"
    elif "TERMO DE SUBSTITUICAO DE VEICULOS" in tn:
        T["tipo_escrito"] = "TERMO DE SUBSTITUIÇÃO DE VEÍCULOS"
        T["classe"] = "SUBSTITUICAO"; T["classe_como_decidi"] = "titulo do documento"
    elif re.search(r"^UPGRADE", sem_acento(fora_p1).upper(), re.M):
        m = re.search(r"^(UPGRADE.*)$", fora_p1, re.M | re.I)
        T["tipo_escrito"] = m.group(1).strip() if m else "UPGRADE"
        T["classe"] = "UPGRADE"; T["classe_como_decidi"] = "titulo do documento"
    elif tem("SERVICOS"):
        T["tipo_escrito"] = "(sem título de termo) Documento nº %s — Descrição dos serviços e acessórios" % numero
        T["classe"] = "ADITIVO"
        T["classe_como_decidi"] = "INFERENCIA: anexo de servicos sem ficha cadastral nem contrato; o PDF nao escreve 'aditivo'"
        if re.search(r"TERMO DE ADITIVO N", tn):
            T["classe_como_decidi"] = "o proprio texto se chama 'Termo de Aditivo nº'"
    else:
        T["tipo_escrito"] = "?"; T["classe"] = "OUTRO"; avisos.append("tipo nao reconhecido")

    # ---- numero conferido
    mnum = re.search(r"(?:Documento|Distrato|Contrato)\s*n[ºo°]\s*:?\s*(\d+)", fora)
    achados_num = set(re.findall(r"(?:Documento|Distrato)\s*n[ºo°]\s*:?\s*(\d+)", fora))
    if str(numero) not in achados_num and not re.search(r"Contrato\s*n[ºo°]\s*:?\s*%s\b" % numero, fora):
        avisos.append("numero do arquivo (%s) nao encontrado no texto; achei %s" % (numero, sorted(achados_num)))

    # ---- emissora
    ev = []
    if re.search(r"MOVISAT SOLU[CÇ][OÕ]ES TECNOL[OÓ]GICAS", texto, re.I):
        ev.append("texto cita 'Movisat Soluções Tecnológicas'")
    if re.search(r"INSTITUTO", texto, re.I):
        ev.append("texto contem a palavra INSTITUTO")
    T["emissora_evidencia"] = "; ".join(ev) or "nenhuma mencao a emissora no texto"
    if ev and "INSTITUTO" not in " ".join(ev):
        T["emissora"] = "MOVISAT"
    elif ev:
        T["emissora"] = "VER (INSTITUTO citado)"

    # ---- cliente
    def poe_doc(original, onde):
        d = re.sub(r"\D", "", original or "")
        T["cliente_doc_original"] = original
        T["cliente_doc_digitos"] = d
        T["cliente_doc_tipo"] = "CNPJ" if len(d) == 14 else ("CPF" if len(d) == 11 else "?")
        T["cliente_doc_onde"] = onde
        if not d or set(d) == {"0"}:
            avisos.append("documento vazio ou zerado nao e chave de cliente")

    ficha = tem("FICHA")
    if ficha:
        for l in ficha[0][1]:
            c0 = norm(l[0])
            if c0 == "RAZAO SOCIAL":
                T["cliente_nome"] = plano(l[1])
            if c0 == "CNPJ":
                poe_doc(plano(l[1]), "ficha cadastral (campo CNPJ)")
            if c0.startswith("RESPONSAVEL ASSINATURA") or c0.startswith("RESPONSAVEL PELO TESTE") or c0.startswith("RESPONSAVEL P ELO TESTE"):
                T["signatario"] = plano(l[1])
            if "PRAZO" in " ".join(norm(c) for c in l):
                for a, b in zip(l, l[1:]):
                    if norm(a).replace(" ", "").startswith("PRAZOEMPRESTI") and b:
                        obs.append("Prazo do empréstimo: " + plano(b))
    else:
        linhas_f = [x.strip() for x in fora_p1.split("\n") if x.strip()]
        idx = next((i for i, x in enumerate(linhas_f) if re.search(r"CNPJ\s*:.*\|\s*Documento n", x)), None)
        if idx is not None:
            nome = [x for x in linhas_f[:idx] if not re.match(r"(?i)^(novo|antigo) titular:?$", x)]
            T["cliente_nome"] = " ".join(nome)
            m = re.search(r"CNPJ\s*:\s*([\d./-]+)", linhas_f[idx])
            poe_doc(m.group(1), "cabecalho")
        else:
            flat = plano(fora)
            papeis = r"respons[áa]vel pela empresa|[Ss][óo]cio da|[Pp]ropriet[aá]ri[oa] da|da"
            m = re.search(r"Eu\s+(.+?)\s*,\s*(?:%s)\s+(.+?)\s*,\s*conforme" % papeis, flat) or \
                re.search(r"Eu\s+(.+?)\s+(?:%s)\s+(.+?)\s*,\s*conforme" % papeis, flat)
            if m:
                T["signatario"] = m.group(1).strip()
                T["cliente_nome"] = m.group(2).strip()
            else:
                avisos.append("nome do cliente nao localizado")
            m = re.search(r"CNPJ\s*:\s*([\d./-]+)", fora_p1)
            if m:
                poe_doc(m.group(1), "cabecalho do distrato")
            else:
                T["cliente_doc_onde"] = "o PDF nao traz CNPJ/CPF do cliente"
    if not T["signatario"]:
        m = re.search(r"Eu\s+(.+?)\s*,?\s+(?:respons[áa]vel|[Ss][óo]cio|[Pp]ropriet[aá]ri[oa]|da)\b", plano(fora))
        if m:
            T["signatario"] = m.group(1).strip(" ,")

    # ---- transferencia: o outro titular
    flat1 = plano(fora_p1)
    ma = re.search(r"ANTIGO TITULAR:\s*(.+?)\s*CNPJ:\s*([\d./-]+)\s*Contrato n[ºo]\s*(\d+)", flat1)
    mn = re.search(r"NOVO TITULAR:\s*(.+?)\s*CNPJ:\s*([\d./-]+)\s*Contrato n[ºo]\s*(\d+)", flat1)
    if T["subclasse"] == "NOVO_TITULAR" and ma:
        T["outro_titular_papel"] = "antigo titular"; T["outro_titular_nome"] = ma.group(1)
        T["outro_titular_doc"] = re.sub(r"\D", "", ma.group(2)); T["outro_titular_contrato"] = ma.group(3)
        cit.append((ma.group(3), "contrato do antigo titular"))
    if T["subclasse"] == "ANTIGO_TITULAR":
        if ma and mn:
            T["cliente_nome"] = ma.group(1); poe_doc(ma.group(2), "bloco ANTIGO TITULAR")
            cit.append((ma.group(3), "contrato do antigo titular"))
            T["outro_titular_papel"] = "novo titular"; T["outro_titular_nome"] = mn.group(1)
            T["outro_titular_doc"] = re.sub(r"\D", "", mn.group(2)); T["outro_titular_contrato"] = mn.group(3)
            cit.append((mn.group(3), "contrato do novo titular"))
        for t in tem("TRANSF_PARTES"):
            l = t[1][1]
            T["cliente_nome"] = plano(l[0]); poe_doc(plano(l[1]), "tabela DE/PARA (antigo titular)")
            T["outro_titular_papel"] = "novo titular"; T["outro_titular_nome"] = plano(l[2])
            T["outro_titular_doc"] = re.sub(r"\D", "", l[3] or "")

    if T["cliente_nome"] and "nome do cliente nao localizado" in avisos:
        avisos.remove("nome do cliente nao localizado")

    # ---- tabelas
    n_serv_veic = None
    mensal_itens = []     # (qtd, unit_cent, total_cent, desc)
    avisos_previos = []   # (qtd, mensal_cent, cobrado_total_cent)
    for tp, linhas, pg, notas in tabs:
        if tp == "SERVICOS":
            for l in linhas:
                c = [x or "" for x in l]
                n0 = norm(c[0])
                if n0.startswith("SISTEMA:"):
                    T["sistema_plano"] = plano(c[0])[len("SISTEMA:"):].strip()
                    m = re.search(r"FIDELIDADE\s+(\d+)\s+MESES", n0)
                    if m:
                        T["fidelidade_meses"] = m.group(1)
                    continue
                if n0 == "QTD":
                    continue
                desc = plano(c[1]); tipo = plano(c[4]) if len(c) > 4 else ""
                vu = moedas(c[2]); vt = moedas(c[3])
                nao_contr = "NAO CONTRATADO" in norm(tipo) and not norm(tipo).endswith("CONTRATADO CONTRATADO")
                if norm(tipo).endswith("NAO CONTRATADO CONTRATADO"):
                    avisos.append("item '%s': celula Tipo traz 'NÃO CONTRATADO' e 'CONTRATADO' juntos (um deles deve estar riscado; o texto nao mostra qual)" % desc)
                qtd = c[0].strip()
                nd = norm(desc)
                eh_mensal = ("MENSAL" in norm(tipo) or nd.startswith("ADICIONAL MENSAL") or nd.startswith("PLANO ")
                             or nd.startswith("PLATAFORMA") or (nd.startswith("CENTRAL 24") and not nao_contr))
                ln = linha(tipo_linha="ITEM", papel="", item_servico=desc, quantidade=qtd,
                           tipo_cobranca=tipo, pagina=pg)
                if vu:
                    ln["valor_unit_txt"], ln["valor_unit_cent"] = vu[-1][0], vu[-1][1]
                    if len(vu) > 1:
                        ln["valor_unit_original_txt"] = vu[0][0]
                        ln["observacao"] = "celula com dois valores (%s -> %s): usei o ultimo como vigente" % (vu[0][0], vu[-1][0])
                    for v in vu + vt:
                        if v[2]:
                            avisos.append("item '%s': %s" % (desc, v[2]))
                else:
                    ln["valor_unit_txt"] = plano(c[2])
                if vt:
                    ln["valor_total_txt"], ln["valor_total_cent"] = vt[-1][0], vt[-1][1]
                else:
                    ln["valor_total_txt"] = plano(c[3])
                if nao_contr:
                    ln["papel_detalhe"] = "não contratado"
                elif eh_mensal and vu:
                    ln["papel_detalhe"] = "mensal"
                    ln["valor_mensal_txt"], ln["valor_mensal_cent"] = vu[-1][0], vu[-1][1]
                    q = int(qtd) if qtd.isdigit() else None
                    mensal_itens.append((q, vu[-1][1], vt[-1][1] if vt else None, desc))
                elif "COMODATO" in norm(tipo):
                    ln["papel_detalhe"] = "equipamento em comodato"; ln["equipamento"] = desc
                elif "BOLETO" in norm(tipo) or nd.startswith("ADESAO") or nd.startswith("INSTALA"):
                    ln["papel_detalhe"] = "cobrança única"
                for m in re.finditer(r"(?:TERMOS?|CONTRATO)\s*(?:N[ºO°]\s*)?((?:\d{2,5}(?:\s*,\s*|\s+E\s+)?)+)", norm(tipo)):
                    for n_ in re.findall(r"\d{2,5}", m.group(1)):
                        cit.append((n_, "coluna Tipo do item '%s'" % desc))
        elif tp == "TOTAIS":
            for l in linhas:
                s = plano(l[0]); v = moedas(s)
                if norm(s).startswith("TOTAL A VISTA") and v:
                    T["total_a_vista_txt"], T["total_a_vista_cent"] = v[0][0], v[0][1]
                if norm(s).startswith("TOTAL MENSAL POR VEICULO") and v:
                    T["mensal_por_veiculo_txt"], T["mensal_por_veiculo_cent"] = v[0][0], v[0][1]
        elif tp == "VEICULOS":
            for l in linhas:
                cels = [x for x in l]
                if norm(cels[0]) == "#":
                    continue
                pares = [(cels[i], cels[i + 1] if i + 1 < len(cels) else None) for i in range(0, len(cels), 2)]
                # linha de observacao solta dentro da tabela (texto longo na 1a coluna)
                if cels[0] and len(cels[0]) > 25 and not re.fullmatch(r"\d+", cels[0].strip()):
                    obs.append(plano(cels[0]))
                    continue
                for num, cel in pares:
                    if (num or "").strip() == "" and (cel or "").strip() == "":
                        continue
                    pv = parte_veiculo(cel)
                    ln = linha(tipo_linha="VEICULO", papel="entra", placa_original=pv["placa"], vaga="SIM" if pv["vaga"] else "",
                               veiculo=pv["veiculo"], chassi=pv["chassi"], observacao="; ".join(x for x in [pv["obs"], pv["aviso"]] if x),
                               quantidade=(num or "").strip(), pagina=pg)
        elif tp == "RESC_VEIC":
            for l in linhas[1:]:
                c = [x or "" for x in l]
                if not any(x.strip() for x in c):
                    continue
                placa = plano(c[1]); ref = c[2].strip().split("\n")
                o = plano(" ".join(ref[1:])) if len(ref) > 1 else ""
                ch = RE_CHASSI.search(placa)
                ln = linha(tipo_linha="VEICULO", papel="sai", veiculo=plano(c[0]),
                           placa_original="" if ch else placa, chassi=ch.group(1).upper() if ch else "",
                           doc_referencia=ref[0].strip(), observacao=o, pagina=pg)
                if ch:
                    ln["observacao"] = (o + "; " if o else "") + "coluna PLACA traz chassi"
                if ref[0].strip():
                    cit.append((ref[0].strip(), "documento referência da placa %s" % placa))
        elif tp == "ADIT_OS":
            pass  # tratado depois (precisa da ordem no texto)
        elif tp == "RESC_ACESS":
            for l in linhas[1:]:
                c = [x or "" for x in l]
                vu = moedas(c[2])
                linha(tipo_linha="ITEM", papel_detalhe="acessório na rescisão", equipamento=plano(c[1]), quantidade=c[0].strip(),
                      valor_unit_txt=vu[-1][0] if vu else plano(c[2]), valor_unit_cent=vu[-1][1] if vu else "",
                      tipo_cobranca=plano(c[3]), observacao="será devolvido: " + plano(c[4]), pagina=pg)
        elif tp == "RESC_VALORES":
            ultima_cond = ""
            for l in linhas[1:]:
                c = [(x or "") for x in l]
                desc = plano(c[1]); nd = norm(desc)
                vpv = moedas(c[2]); vtv = moedas(c[3]); vg = moedas(c[4]) if len(c) > 4 else []
                cond = plano(c[5]) if len(c) > 5 and c[5] else ultima_cond
                if len(c) > 5 and c[5]:
                    ultima_cond = cond
                qtd = c[0].strip()
                ln = linha(tipo_linha="ITEM", papel_detalhe="valor da rescisão", item_servico=desc, quantidade=qtd,
                           tipo_cobranca=cond, pagina=pg)
                if vpv:
                    ln["valor_unit_txt"], ln["valor_unit_cent"] = vpv[-1][0], vpv[-1][1]
                    if len(vpv) > 1:
                        ln["valor_unit_original_txt"] = vpv[0][0]
                if vg:
                    ln["valor_total_txt"], ln["valor_total_cent"] = vg[-1][0], vg[-1][1]
                    if len(vg) > 1:
                        ln["observacao"] = "total geral com dois valores (%s -> %s): usei o ultimo como cobrado" % (vg[0][0], vg[-1][0])
                elif vpv and not vtv and len(c) > 4 and not c[4]:
                    # celula mesclada (ex.: multa): o unico valor e o total
                    ln["valor_total_txt"], ln["valor_total_cent"] = vpv[-1][0], vpv[-1][1]
                for v in vpv + vtv + vg:
                    if v[2]:
                        avisos.append("rescisao '%s': %s" % (desc, v[2]))
                if "AVISO" in nd:
                    m = re.search(r"(\d+)\s*(?:\((\d+)\))?\s*DIAS", nd)
                    if m:
                        T["aviso_previo_dias"] = (T["aviso_previo_dias"] + " / " if T["aviso_previo_dias"] and T["aviso_previo_dias"] != m.group(0) else "") + (m.group(1) + (" (%s)" % m.group(2) if m.group(2) else "")) if T["aviso_previo_dias"] != m.group(1) else T["aviso_previo_dias"]
                    q = int(qtd) if qtd.isdigit() else None
                    # a mensalidade por veiculo e o PRIMEIRO valor da celula 'valor por veiculo' (o segundo e o cobrado apos negociacao)
                    if vpv:
                        ln["valor_mensal_txt"], ln["valor_mensal_cent"] = vpv[0][0], vpv[0][1]
                        avisos_previos.append((q, vpv[0][1], vg[-1][1] if vg else None))
                    if re.search(r"VALOR DA MENSALIDADE", norm(c[3])):
                        avisos.append("aviso previo: celulas trazem o texto-modelo ('Valor da mensalidade x quantidade...') em vez de numero")
                elif "MULTA" in nd:
                    if ln["valor_total_cent"] != "":
                        T["multa_cent"] = (T["multa_cent"] or 0) + ln["valor_total_cent"]
                elif "RETIRADA" in nd:
                    if ln["valor_total_cent"] != "":
                        T["taxa_retirada_cent"] = (T["taxa_retirada_cent"] or 0) + ln["valor_total_cent"]
        elif tp == "RESC_TOTAL":
            c = linhas[0][1] or ""
            v = moedas(c)
            if v:
                T["total_rescisao_txt"] = " -> ".join(x[0] for x in v)
                T["total_rescisao_cent"] = v[-1][1]
                for x in v:
                    if x[2]:
                        avisos.append("total da rescisao: " + x[2])
            resto = plano(RE_MOEDA.sub("", c)).strip("* ")
            if resto:
                obs.append("Total da rescisão: " + plano(c))
        elif tp == "SUBST":
            for l in linhas[2:]:
                c = [plano(x) for x in l]
                if not any(c):
                    continue
                if c[2]:
                    cit.append((c[2], "contrato do veículo que sai (%s)" % c[0]))
                linha(tipo_linha="VEICULO", papel="troca-sai", placa_original=c[0], veiculo=c[1], doc_referencia=c[2], pagina=pg,
                      observacao="par: entra %s" % (c[3] or "?"))
                vaga = bool(re.fullmatch(r"(?i)a\s+definir", c[3])) or c[3] == ""
                o = "par: sai %s" % c[0]
                if not vaga and chave_placa(c[4]) == chave_placa(c[3]):
                    o += "; coluna Modelo repete a placa"
                linha(tipo_linha="VEICULO", papel="troca-entra", placa_original=c[3], vaga="SIM" if vaga else "",
                      veiculo="" if vaga or chave_placa(c[4]) == chave_placa(c[3]) else c[4], contrato_destino=c[5], pagina=pg, observacao=o)
        elif tp in ("EQUIP_ACAO",):
            for l in linhas[1:]:
                c = [plano(x) for x in l]
                linha(tipo_linha="ITEM", papel_detalhe="equipamento/acessório: " + c[2], equipamento=c[0], tipo_cobranca=c[1], pagina=pg)
                for n_ in re.findall(r"CONTRATO\s+(\d{2,5})", norm(c[2])):
                    cit.append((n_, "ação do equipamento"))
        elif tp == "UPG_EQUIP":
            for l in linhas[1:]:
                c = [plano(x) for x in l]
                vu = moedas(c[2])
                ln = linha(tipo_linha="ITEM", papel_detalhe="equipamento/acessório: " + c[4], equipamento=c[1], quantidade=c[0],
                           valor_unit_txt=vu[-1][0] if vu else c[2], valor_unit_cent=vu[-1][1] if vu else "", tipo_cobranca=c[3], pagina=pg)
                for v in vu:
                    if v[2]:
                        avisos.append("upgrade '%s': %s" % (c[1], v[2]))
        elif tp == "UPG":
            cab = [norm(x) for x in linhas[0]]
            iv = next(i for i, x in enumerate(cab) if x.startswith("VEICULO"))
            ir = next(i for i, x in enumerate(cab) if x.startswith("DOCUMENTO REFERENCIA"))
            it = next(i for i, x in enumerate(cab) if x.startswith("TAXA DE MIGRACAO") or x == "ADESAO")
            im = next(i for i, x in enumerate(cab) if x.startswith("NOVO VALOR MENSAL"))
            m = re.search(r"A PARTIR DA COBRANCA DE (\d{2}/\d{2}/\d{4}|\d{2}/\d{4})", cab[im])
            if m:
                T["data_inicio_vigencia"] = m.group(1)
                obs.append("Novo valor mensal a partir da cobrança de " + m.group(1))
            for i, x in enumerate(cab):
                if x.startswith("PLANO ATUAL:") or "APOS A MIGRACAO" in x:
                    obs.append("Cabeçalho: " + plano(linhas[0][i]))
            pac = [plano(l[-1]) for l in linhas[1:] if l[-1]]
            if pac:
                obs.append("Pacote após a migração: " + " / ".join(pac))
            for l in linhas[1:]:
                c = [x or "" for x in l]
                pv = parte_veiculo(c[iv])
                tx = moedas(c[it]); nv = moedas(c[im])
                ln = linha(tipo_linha="VEICULO", papel="altera-valor", papel_detalhe="upgrade: placa já existente muda de tecnologia/valor",
                           placa_original=pv["placa"], veiculo=pv["veiculo"], doc_referencia=plano(c[ir]), pagina=pg,
                           observacao=pv["aviso"])
                if plano(c[ir]):
                    cit.append((plano(c[ir]), "documento referência da placa %s" % pv["placa"]))
                if nv:
                    ln["valor_mensal_txt"], ln["valor_mensal_cent"] = nv[-1][0], nv[-1][1]
                if tx:
                    ln["valor_unit_txt"], ln["valor_unit_cent"] = tx[-1][0], tx[-1][1]
                    ln["item_servico"] = "taxa de migração/adesão do upgrade"
                    if len(tx) > 1:
                        ln["valor_unit_original_txt"] = tx[0][0]
        elif tp == "UPG_TOTAL":
            v = moedas(linhas[0][1])
            if v:
                T["taxa_migracao_cent"] = v[-1][1]
                obs.append("Total da migração: " + plano(linhas[0][1]))
        elif tp == "RESS_ITENS":
            for l in linhas[1:]:
                c = [x or "" for x in l]
                pv = parte_veiculo(c[3])
                ln = linha(tipo_linha="VEICULO", papel="sai", papel_detalhe="ressarcimento de equipamento (termo se chama 'ressarcimento e rescisão de veículos')",
                           placa_original=pv["placa"], veiculo=pv["veiculo"], doc_referencia=plano(c[0]), quantidade=plano(c[1]),
                           equipamento=plano(c[2]), valor_unit_txt=plano(c[4]), observacao=pv["aviso"], pagina=pg)
                if plano(c[0]):
                    cit.append((plano(c[0]), "documento referência da placa %s" % pv["placa"]))
        elif tp == "RESS_VALORES":
            for l in linhas[1:]:
                c = [x or "" for x in l]
                vu = moedas(c[2]); vt = moedas(c[3])
                ln = linha(tipo_linha="ITEM", papel_detalhe="valor do ressarcimento", item_servico=plano(c[1]), quantidade=c[0].strip(), pagina=pg)
                if vu:
                    ln["valor_unit_txt"], ln["valor_unit_cent"] = vu[-1][0], vu[-1][1]
                    if len(vu) > 1:
                        ln["valor_unit_original_txt"] = vu[0][0]
                if vt:
                    ln["valor_total_txt"], ln["valor_total_cent"] = vt[-1][0], vt[-1][1]
                for v in vu + vt:
                    if v[2]:
                        avisos.append("ressarcimento '%s': %s" % (plano(c[1]), v[2]))
        elif tp == "RESS_TOTAL":
            v = moedas(linhas[0][1])
            if v:
                T["ressarcimento_cent"] = v[-1][1]
        elif tp == "TRANSF_VEIC":
            for l in linhas[1:]:
                c = [plano(x) for x in l]
                linha(tipo_linha="VEICULO", papel="sai", papel_detalhe="transferência de titularidade: sai do antigo titular",
                      placa_original=c[0], veiculo=c[1], doc_referencia=c[2], contrato_destino=c[3], pagina=pg)
                cit.append((c[2], "contrato atual da placa %s" % c[0]))
                cit.append((c[3], "novo contrato (destino)"))
        elif tp == "EMPR_ITENS":
            for l in linhas[1:]:
                c = [x or "" for x in l]
                vu = moedas(c[2]); vt = moedas(c[3])
                linha(tipo_linha="ITEM", papel_detalhe="bem emprestado para teste", equipamento=plano(c[1]), quantidade=c[0].strip(),
                      valor_unit_txt=vu[-1][0] if vu else "", valor_unit_cent=vu[-1][1] if vu else "",
                      valor_total_txt=vt[-1][0] if vt else "", valor_total_cent=vt[-1][1] if vt else "", pagina=pg)
        elif tp == "DEBITOS":
            obs.append("Débitos em aberto listados: " + "; ".join(plano(l[0]) + " " + plano(l[1]) for l in linhas[1:]))
        elif tp in ("FICHA", "PESSOAS", "TRANSF_PARTES", "ANEXO_CENTRAL", "ANEXO_PRONTA"):
            pass
        else:
            avisos.append("tabela nao reconhecida na pag %d: %s" % (pg, " | ".join(plano(x) for x in linhas[0])[:120]))

    # ---- aditamento da rescisao (8937): quem fica e quem sai
    adit = tem("ADIT_OS")
    if adit:
        pos_fica = tn.find("VEICULOS QUE PERMANECERAO ATIVOS")
        pos_sai = tn.find("VEICULOS QUE TERAO OS SERVICOS RESCINDIDOS")
        if len(adit) == 2 and 0 <= pos_fica < pos_sai:
            papeis = ["mantido", "sai"]
            for t, pp in zip(adit, papeis):
                for l in t[1][1:]:
                    k = chave_placa(plano(l[1]))
                    alvo = [x for x in L if x["tipo_linha"] == "VEICULO" and x["placa_chave"] == k]
                    if not alvo:
                        avisos.append("aditamento cita placa %s que nao esta na tabela principal" % k)
                    for x in alvo:
                        x["os_citada"] = plano(l[2])
                        if pp == "mantido":
                            x["papel"] = "mantido"
                            x["papel_detalhe"] = "estava na rescisão; o ADITAMENTO diz que permanece ativo"
                        else:
                            x["papel_detalhe"] = "rescindido (confirmado pelo aditamento)"
            obs.append("ADITAMENTO: rescisão parcial — só as placas marcadas 'sai' são rescindidas; valores de rescisão isentos integralmente.")
        else:
            avisos.append("aditamento com tabelas 'ORDEM DE SERVIÇO' em ordem inesperada: papeis NAO ajustados")
        mi = re.search(r"isen[cç][aã]o integral dos valores apresentados no Termo de Rescis[aã]o n[ºo°]\s*\d+,\s*totalizando (R\$\s*[\d.,]+)", plano(texto))
        if mi:
            v_is = moedas(mi.group(1))
            T["rescisao_isencao"] = "SIM: o ADITAMENTO (cláusula 2ª) isenta integralmente o total de %s (aviso prévio + taxas de retirada)" % v_is[0][0]
            T["total_rescisao_devido_cent"] = 0
            if T["total_rescisao_cent"] != "" and v_is[0][1] != T["total_rescisao_cent"]:
                avisos.append("valor isento no aditamento (%s) difere do total da rescisao" % v_is[0][0])
            for x in L:
                if x["papel_detalhe"] == "valor da rescisão":
                    x["observacao"] = (x["observacao"] + "; " if x["observacao"] else "") + "ISENTO pelo aditamento (cláusula 2ª)"
        else:
            avisos.append("aditamento sem clausula de isencao reconhecida")

    # ---- papeis especiais por classe
    veics = [x for x in L if x["tipo_linha"] == "VEICULO"]
    if T["subclasse"] == "NOVO_TITULAR":
        for x in veics:
            x["papel_detalhe"] = "transferência de titularidade: entra no novo titular"
    if T["subclasse"] == "EMPRESTIMO_TESTE":
        for x in veics:
            x["papel"] = "não dá para saber"; x["papel_detalhe"] = "empréstimo para teste gratuito (não é contratação)"
    if T["classe"] == "TRANSFERENCIA" and T["subclasse"] == "ANTIGO_TITULAR":
        for x in veics:
            if not x["papel_detalhe"]:
                x["papel_detalhe"] = "transferência de titularidade: sai do antigo titular"
                x["contrato_destino"] = T["outro_titular_contrato"]

    # ---- grade em branco do modelo: vaga se conta pela quantidade dos itens, nao pelas linhas vazias
    if tem("SERVICOS"):
        qs0 = set(q for (q, u, t, d) in mensal_itens)
        brancas = [x for x in veics if x["vaga"] and not x["placa_original"]]
        if qs0 and None not in qs0 and brancas and len(veics) > max(qs0):
            manter = max(0, max(qs0) - (len(veics) - len(brancas)))
            sobra = brancas[manter:]
            if sobra:
                for x in sobra:
                    L.remove(x)
                for i, x in enumerate(L, 1):
                    x["seq"] = i
                for x in brancas[:manter]:
                    x["observacao"] = "vaga (sem veiculo informado); o PDF traz %d linhas em branco da grade do modelo, a quantidade dos itens e %d" % (len(brancas), max(qs0))
                avisos.append("tabela de veiculos com %d linhas em branco (grade do modelo); vagas contadas pela quantidade dos itens (%d), nao pelas linhas" % (len(brancas), max(qs0)))
                veics = [x for x in L if x["tipo_linha"] == "VEICULO"]

    # ---- valores mensais
    T["n_veiculos"] = len(veics)
    T["n_vagas"] = sum(1 for x in veics if x["vaga"])
    if tem("SERVICOS"):
        soma_unit = sum(u for (q, u, t, d) in mensal_itens)
        qs = set(q for (q, u, t, d) in mensal_itens if u)
        soma_tot = sum((q or 0) * u for (q, u, t, d) in mensal_itens)
        T["mensal_total_cent"] = soma_tot
        mpv = T["mensal_por_veiculo_cent"]
        qtd_ref = max(qs) if qs and None not in qs else None
        if mpv != "" and soma_unit == mpv and len(qs) == 1:
            T["valor_por_placa"] = "SIM"
            T["mensal_como"] = "soma dos itens mensais vigentes = TOTAL MENSAL POR VEÍCULO declarado; todos os itens mensais com a mesma quantidade (%s)" % qtd_ref
            for x in veics:
                x["valor_mensal_txt"], x["valor_mensal_cent"] = T["mensal_por_veiculo_txt"], mpv
        elif mpv == "" and len(qs) == 1 and soma_unit > 0 and qtd_ref == len(veics):
            T["valor_por_placa"] = "SIM"
            T["mensal_por_veiculo_cent"] = soma_unit
            T["mensal_por_veiculo_txt"] = "R$ %d,%02d" % (soma_unit // 100, soma_unit % 100)
            T["mensal_como"] = "total por veículo NÃO declarado no PDF (não há linha 'TOTAL MENSAL POR VEÍCULO'); somado dos itens mensais (%s), todos com a mesma quantidade (%s) = número de veículos" % (" + ".join("%s %d,%02d" % (d, u // 100, u % 100) for (q, u, t, d) in mensal_itens), qtd_ref)
            for x in veics:
                x["valor_mensal_txt"], x["valor_mensal_cent"] = T["mensal_por_veiculo_txt"], soma_unit
        else:
            T["valor_por_placa"] = "NÃO: valor não é por placa"
            T["mensal_como"] = "itens mensais somam %s por unidade e %s no total; declarado por veículo %s; quantidades dos itens mensais %s — não rateado" % (soma_unit, soma_tot, mpv, sorted(q for q in qs if q is not None))
        if qtd_ref is not None and len(veics) != qtd_ref:
            avisos.append("quantidade dos itens (%s) difere do numero de linhas de veiculo (%s, sendo %s vagas)" % (qtd_ref, len(veics), T["n_vagas"]))
        ad = [x for x in L if x["tipo_linha"] == "ITEM" and norm(x["item_servico"]).startswith("ADESAO") and x["valor_total_cent"] != ""]
        T["adesao_cent"] = sum(x["valor_total_cent"] for x in ad) if ad else ""
        ins = [x for x in L if x["tipo_linha"] == "ITEM" and re.match(r"INS[A]?TALA", norm(x["item_servico"])) and x["valor_total_cent"] != ""]
        T["instalacao_cent"] = sum(x["valor_total_cent"] for x in ins) if ins else ""
    elif T["classe"] in ("RESCISAO",) or (T["classe"] == "TRANSFERENCIA" and avisos_previos):
        saem = [x for x in veics if x["papel"] == "sai"]
        if len(avisos_previos) == 1 and avisos_previos[0][0] is not None:
            q, mens, cobr = avisos_previos[0]
            T["mensal_por_veiculo_cent"] = mens
            T["mensal_por_veiculo_txt"] = "R$ %d,%02d" % (mens // 100, mens % 100)
            T["mensal_total_cent"] = mens * len(saem)
            T["valor_por_placa"] = "SIM"
            T["mensal_como"] = "INFERENCIA: 'valor por veículo' da linha de aviso prévio tomado como a mensalidade por veículo (1º valor da célula); total = x %d placas que saem" % len(saem)
            for x in saem:
                x["valor_mensal_txt"], x["valor_mensal_cent"] = T["mensal_por_veiculo_txt"], mens
            if q != len(veics):
                avisos.append("quantidade na linha de aviso previo (%s) difere do numero de veiculos listados (%s)" % (q, len(veics)))
            T["aviso_previo_cent"] = cobr if cobr is not None else ""
        elif len(avisos_previos) > 1:
            tot = sum((q or 0) * m for (q, m, c) in avisos_previos)
            T["mensal_total_cent"] = tot
            T["valor_por_placa"] = "NÃO: valor não é por placa"
            T["mensal_como"] = "INFERENCIA: mais de uma linha de aviso prévio (%s); o termo não diz qual placa tem qual valor — não rateado" % "; ".join("%s x %s" % (q, m) for (q, m, c) in avisos_previos)
            cs = [c for (q, m, c) in avisos_previos if c is not None]
            T["aviso_previo_cent"] = sum(cs) if cs else ""
            if sum(q or 0 for (q, m, c) in avisos_previos) != len(veics):
                avisos.append("soma das quantidades de aviso previo difere do numero de veiculos")
        else:
            T["valor_por_placa"] = "termo não traz valor mensal"
    elif T["classe"] == "UPGRADE":
        vs = [x["valor_mensal_cent"] for x in veics if x["valor_mensal_cent"] != ""]
        if vs and len(vs) == len(veics):
            T["mensal_total_cent"] = sum(vs)
            T["valor_por_placa"] = "SIM"
            if len(set(vs)) == 1:
                T["mensal_por_veiculo_cent"] = vs[0]; T["mensal_por_veiculo_txt"] = veics[0]["valor_mensal_txt"]
            T["mensal_como"] = "NOVO VALOR MENSAL por placa (o termo não é entrada: a placa já era cobrada; o efeito na cobrança é a diferença)"
        ma_ = re.search(r"Mensalidade atual:\s*R\$\s*([\d.,]+)\s*\+\s*([^:]+):\s*R\$\s*([\d.,]+)\s*=\s*R\$\s*([\d.,]+)", fora)
        if ma_:
            ant, _a = centavos(ma_.group(1)); dif, _b = centavos(ma_.group(3)); novo, _c = centavos(ma_.group(4))
            T["mensal_anterior_por_veiculo_txt"] = "R$ " + ma_.group(1)
            T["mensal_anterior_por_veiculo_cent"] = ant
            T["diferenca_por_veiculo_cent"] = dif
            T["diferenca_total_cent"] = dif * len(veics)
            if ant + dif != novo:
                avisos.append("upgrade: anterior + adicional (%d) difere do novo declarado (%d)" % (ant + dif, novo))
            for x in veics:
                x["valor_mensal_anterior_txt"] = "R$ " + ma_.group(1); x["valor_mensal_anterior_cent"] = ant
                if x["valor_mensal_cent"] != "":
                    x["diferenca_mensal_cent"] = x["valor_mensal_cent"] - ant
                    if x["valor_mensal_cent"] != novo:
                        avisos.append("upgrade: placa %s com novo valor diferente da linha 'Mensalidade atual'" % x["placa_original"])
            T["mensal_como"] += " | anterior %s + %s %s = novo; diferença por placa em centavos: %d (o termo não diz a regra de cobrança da diferença)" % ("R$ " + ma_.group(1), ma_.group(2).strip(), "R$ " + ma_.group(3), dif)
        else:
            T["mensal_anterior_por_veiculo_txt"] = "não consta no PDF"
            for x in veics:
                x["valor_mensal_anterior_txt"] = "não consta no PDF"
            T["mensal_como"] += " | valor anterior NÃO consta no PDF: diferença não calculável pelo termo"
    else:
        T["valor_por_placa"] = "termo não traz valor mensal"

    # ---- observacoes soltas fora das tabelas
    flatf = fora
    for pat in [r"^\*\s*VE[IÍ]CULOS DEVER[AÃ]O.*$", r"^Ades[aã]o e Instala[cç][aã]o - negocia.*$", r"^Instala[cç][aã]o do rastreador j[aá].*$",
                r"^Placa \S+ \S+ poss.*$", r"^Ve[ií]culos .* possuem .*$", r"^A placa correta [eé]:.*$", r"^N[aã]o haver[aã]o cobran[cç]as.*$",
                r"^Valor do equipamento .*$", r"^\*Conforme previamente negociado.*$", r"^ADES[AÃ]O ISENTADA.*$", r"^Mensalidade atual:.*$",
                r"^SE FOR CONTRATADO O BLOQUEIO.*$", r"^Taxa unit[aá]ria de substitui[cç][aã]o.*$"]:
        for m in re.finditer(pat, flatf, re.M | re.I):
            obs.append(m.group(0).strip())
    m = re.search(r"Valor da retirada foi realizado.*?substituir\.", plano(flatf))
    if m:
        obs.append(m.group(0))
    m = re.search(r"Existem pagamentos em abertos.*?estabelecidas\.", plano(flatf))
    if m:
        obs.append(m.group(0))
    m = re.search(r"EFEITOS DA TRANSFERENCIA\s*(.*?)Declaro", plano(flatf))
    if m:
        obs.append("Efeitos da transferência: " + m.group(1).strip())
    m = re.search(r"op[cç][aã]o selecionada abaixo:\s*(.*?)\s*TABELA INFORMATIVA", plano(flatf))
    if m:
        T["modalidade_rescisao"] = m.group(1).strip()
    tx = re.findall(r"Taxa unit[aá]ria de substitui[cç][aã]o ([^:]+):\s*(R\$\s*[\d.,]+)", flatf)
    if tx:
        T["taxa_substituicao_txt"] = "; ".join("%s: %s" % (a.strip(), b) for a, b in tx)
    if "SE FOR CONTRATADO O BLOQUEIO" in tn:
        avisos.append("o PDF traz instrucao interna do modelo ('SE FOR CONTRATADO O BLOQUEIO DEIXA ESTA INFORMAÇÃO, DO CONTRARIO APAGUE'): documento com cara de rascunho")

    # ---- pagamento
    pg_ = []
    for m in re.finditer(r"^Pagamento:\s*(.+)$", fora, re.M):
        pg_.append(m.group(1).strip())
    for x in L:
        t = norm(x["tipo_cobranca"])
        for k in ("BOLETO A VISTA", "ISENTO CONFORME NEGOCIADO"):
            if k in t:
                pg_.append(k.title() if k != "BOLETO A VISTA" else "Boleto a vista")
        if x["papel_detalhe"] == "valor da rescisão" and t == "MENSAL":
            pg_.append("aviso prévio pago como mensalidade (MENSAL)")
    for t in tem("UPG_TOTAL"):
        if "BOLETO A VISTA" in norm(t[1][0][1]):
            pg_.append("Boleto a vista")
    vistos = []
    for p in pg_:
        if p.lower() not in [v.lower() for v in vistos]:
            vistos.append(p)
    T["forma_pagamento"] = "; ".join(vistos)

    # ---- vigencia / vencimento (so contratos trazem clausula)
    m = re.search(r"prazo de vig[eê]ncia do presente contrato [eé] de (\d+)", plano(texto))
    if m:
        T["vigencia_contrato_meses"] = m.group(1)
    m = re.search(r"4\.1\. O vencimento dos valores.*?ser[aá] no (.+?),", plano(texto))
    if m:
        T["dia_vencimento"] = "cláusula 4.1: " + m.group(1)

    # ---- datas
    datas = re.findall(r"\b\d{1,2}/\d{1,2}/\d{4}\b|\b\d{1,2} de [A-Za-zçÇ]+ de \d{4}\b|(?<=de )\d{2}/\d{4}\b", texto)
    datas = [d for d in datas if "1998" not in d]
    outras = []
    for d in datas:
        if d not in outras:
            outras.append(d)
    m = re.search(r"Campinas,\s*(\d{1,2} de \w+ de \d{4})", texto)
    if m:
        T["data_emissao"] = m.group(1) + " (linha 'Campinas, ...' do rodapé; é a data em que o PDF foi gerado/baixado — ver relatório)"
    T["outras_datas"] = "; ".join(outras)

    # ---- assinatura
    sinais = []
    for pal in ["CLICKSIGN", "ASSINADO ELETRONICAMENTE", "ASSINADO DIGITALMENTE POR", "ASSINADO POR", "HASH", "SHA256", "SHA-256", "CARIMBO", "LOG DE ASSINATURA", "IP:"]:
        if pal in tn and not (pal == "ASSINADO DIGITALMENTE POR"):
            sinais.append(pal)
    n_img = sum(p["imagens"] for p in pags)
    n_anot = sum(p["anots"] for p in pags)
    if sinais:
        T["sinal_assinatura"] = "VER: texto contém %s" % sinais
    else:
        T["sinal_assinatura"] = ("não dá para saber pelo PDF — nenhuma marca de assinatura (sem Clicksign, hash, 'assinado por' ou carimbo); "
                                 "é a impressão do Harmonit gerada em 14/12/2026 (wkhtmltopdf); %d imagem(ns), todas o logotipo; %d anotação(ões) (link de e-mail)" % (n_img, n_anot))
    if re.search(r"ap[oó]s a assinatura do cliente", texto, re.I):
        T["sinal_assinatura"] += " | o texto menciona correção 'após a assinatura do cliente' (indício de que foi assinado)"

    # ---- citados no texto corrido
    corr = plano(texto)
    for m in re.finditer(r"(?i)\b(termos?|contratos?|aditivo|upgrade)\s+(?:anterior\s+|de upgrade\s+|de aditivo\s+|de rescis[aã]o\s+)?(?:n[ºo°]s?\.?\s*:?\s*)((?:\d{2,5})(?:\s*(?:,|e)\s*(?:n[ºo°]\s*)?\d{2,5})*)", corr):
        for n_ in re.findall(r"\d{2,5}", m.group(2)):
            cit.append((n_, "texto: '%s'" % m.group(0)[:60]))
    for m in re.finditer(r"(?i)termo anterior (\d{3,5})", corr):
        cit.append((m.group(1), "texto: 'termo anterior'"))
    for m in re.finditer(r"(?i)ORDEM DE SERVI[CÇ]O N[ºo°]\s*(\d+)", corr):
        obs.append("Cita OS nº " + m.group(1))
    vis = {}
    for n_, ctx in cit:
        n_ = n_.strip()
        if not n_.isdigit() or int(n_) == numero:
            continue
        vis.setdefault(n_, ctx)
    T["citados"] = ", ".join(sorted(vis, key=int))
    T["citados_contexto"] = "; ".join("%s (%s)" % (k, v) for k, v in sorted(vis.items(), key=lambda kv: int(kv[0])))

    T["placas"] = ", ".join((x["placa_original"] or ("[chassi %s]" % x["chassi"] if x["chassi"] else "[sem placa]")) + ("(" + x["papel"] + ")" if x["papel"] else "") for x in veics)
    od = []
    for o in obs:
        if o and o not in od:
            od.append(o)
    T["observacoes"] = " || ".join(od)
    av = []
    for a in avisos:
        if a not in av:
            av.append(a)
    for x in veics:
        if x["observacao"] and ("fora do formato" in x["observacao"] or "sem hifen" in x["observacao"] or "sem placa" in x["observacao"] or "so com placa" in x["observacao"] or "dois veiculos" in x["observacao"]):
            av.append("linha %d: %s" % (x["seq"], x["observacao"]))
    T["avisos_extrator"] = " || ".join(av)
    if len(texto.strip()) < 200:
        T["avisos_extrator"] += " || PDF SEM TEXTO (imagem?)"
    return T, L


def numero_no_pdf(caminho):
    """O numero do termo como o documento o escreve: 'Documento nº: 8984', 'Contrato nº: 8918'
    (que no contrato novo so aparece no anexo, paginas adiante) ou 'Distrato nº 8930'. None se nao achar."""
    with pdfplumber.open(caminho) as pdf:
        texto = "\n".join((p.extract_text() or "") for p in pdf.pages)
    for padrao in (r"^\s*(?:CNPJ|CPF)[^\n|]*\|\s*(?:Documento|Contrato)\s*n[ºo°.]*\s*:?\s*(\d{1,6})", r"\bDistrato\s*n[ºo°.]*\s*:?\s*(\d{1,6})",
                   r"\b(?:Documento|Contrato)\s*n[ºo°.]*\s*:\s*(\d{1,6})"):
        m = re.search(padrao, texto, flags=re.I | re.M)
        if m:
            return int(m.group(1))
    return None
