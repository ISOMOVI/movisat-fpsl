"""ENSAIO (só leitura): o que o leitor da OPERAÇÕES entrega de cada termo × o que a regra do inventário (nucleo) recebe do leitor antigo.
Serve para decidir se dá para ligar o "Gerar do termo" ao inventário sem perder nem trocar nada.
Uso: cd ~/fpsl_interno && ./venv/bin/python tests/ensaio_adaptador.py [pasta_de_pdfs] [detalhe]
"""
import glob, io, json, os, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(AQUI))
from fpsl_interno import leitor, nucleo
from fpsl_interno.operacoes import pdf_extractor, operacoes_extracao as ext, operacoes_config as cfg, operacoes_os as oos

pasta = sys.argv[1] if len(sys.argv) > 1 else os.path.join(AQUI, "fixtures", "pdf")
detalhe = len(sys.argv) > 2
PERFIL = {"CONTRATO": "contrato_novo", "ADITIVO": "aditivo", "RESCISAO": "rescisao", "SUBSTITUICAO": "substituicao", "UPGRADE": "upgrade"}
tipos = {}; resumo = {"termos": 0, "itens_iguais": 0, "itens_diferentes": 0, "veiculos_iguais": 0, "veiculos_diferentes": 0, "sem_perfil": 0, "erro": 0}
classes = {}
for caminho in sorted(glob.glob(os.path.join(pasta, "*.pdf"))):
    nome = os.path.basename(caminho); dados = open(caminho, "rb").read()
    try:
        n = leitor.numero_no_pdf(caminho); T, L = leitor.extrair(caminho, n)
    except Exception as e:
        resumo["erro"] += 1; print(nome, "· leitor antigo falhou:", type(e).__name__); continue
    classe = T.get("classe"); classes[classe] = classes.get(classe, 0) + 1
    papeis = sorted({l.get("papel") for l in L if l["tipo_linha"] == "VEICULO"})
    perfil = PERFIL.get(classe)
    if ext.eh_termo_transf_novo(io.BytesIO(dados)): perfil = next(k for k, v in cfg.PERFIS.items() if v.get("leitor_proprio"))
    if any(str(p).startswith("troca") for p in papeis): perfil = "substituicao"
    if not perfil or perfil not in cfg.PERFIS:
        resumo["sem_perfil"] += 1; print(nome, "· classe", classe, "· papéis", papeis, "· sem perfil da Operações para comparar"); continue
    try:
        if cfg.PERFIS[perfil].get("leitor_proprio"): campos = ext.ler_termo_transf_novo(io.BytesIO(dados))
        else: campos = pdf_extractor.extrair_campos(io.BytesIO(dados), perfil)
        extras, _ = ext.itens_extras(io.BytesIO(dados), perfil)
    except Exception as e:
        resumo["erro"] += 1; print(nome, "· Operações falhou no perfil", perfil, ":", type(e).__name__, str(e)[:80]); continue
    resumo["termos"] += 1
    # veículos
    va = sorted(nucleo.chave_placa(l.get("placa_chave") or l.get("chassi") or "") for l in L if l["tipo_linha"] == "VEICULO")
    linhas = campos.get("placas") or [x for par in (campos.get("pares") or []) for x in ({"placa": par.get("placa_saida")}, {"placa": par.get("placa_entrada")})]
    vb = sorted(nucleo.chave_placa(x.get("placa") or "") for x in linhas)
    igual_v = [x for x in va if x] == [x for x in vb if x]
    resumo["veiculos_iguais" if igual_v else "veiculos_diferentes"] += 1
    # itens
    ia = [(oos.norm_desc((l.get("item_servico") or l.get("equipamento") or "")), nucleo.inteiro(l.get("quantidade")), (l.get("tipo_cobranca") or "").upper().strip(), nucleo.natureza(l),
           nucleo.cent(l.get("valor_mensal_cent")), nucleo.cent(l.get("valor_total_cent"))) for l in L if l["tipo_linha"] == "ITEM"]
    ib = []
    for i in (campos.get("itens") or []) + extras:
        tc = (i.get("comodato_ou_aquisicao") or "").upper().strip(); desc = i.get("descricao") or ""
        nat = nucleo.natureza({"tipo_cobranca": i.get("comodato_ou_aquisicao") or "", "item_servico": desc})
        ib.append((oos.norm_desc(desc), oos.parse_qtd(i.get("quantidade")), tc, nat, round(oos.parse_valor(i.get("valor_unitario")) * 100)))
        tipos[tc] = tipos.get(tc, 0) + 1
    na = sorted((x[0], x[1], x[3]) for x in ia); nb = sorted((x[0], x[1], x[3]) for x in ib)
    igual_i = na == nb
    resumo["itens_iguais" if igual_i else "itens_diferentes"] += 1
    print(f"{nome} · {classe} → {perfil} · veículos {'=' if igual_v else 'DIFEREM ' + str(va) + ' × ' + str(vb)} · itens {len(ia)} × {len(ib)} {'=' if igual_i else 'DIFEREM'}")
    if detalhe or not igual_i:
        so_a = [x for x in na if x not in nb]; so_b = [x for x in nb if x not in na]
        if so_a: print("     só no leitor antigo  (nome, qtd, natureza):", so_a[:8])
        if so_b: print("     só no da Operações   (nome, qtd, natureza):", so_b[:8])
    if detalhe:
        for x in sorted(ia): print("     antigo   :", x)
        for x in sorted(ib): print("     operações:", x)
print("\nclasses lidas pelo leitor antigo:", classes)
print("valores da coluna de cobrança na Operações:", dict(sorted(tipos.items(), key=lambda kv: -kv[1])))
print("RESUMO:", resumo)
