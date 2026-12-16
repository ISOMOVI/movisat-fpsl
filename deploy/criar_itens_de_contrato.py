# -*- coding: utf-8 -*-
"""Cria no catálogo do MoviZap os itens de contrato listados em um arquivo `tipo|cobranca|nome`. Idempotente.

    cd ~/movizap_painel && ./venv/bin/python ~/fpsl_interno/deploy/criar_itens_de_contrato.py ~/fpsl_interno/entrada/itens_contrato_sem_codigo.txt
🔵 Dele, 15/12: "certificar que todo produto ou serviço mapeado tenha um código" · sobre os 34 sem código: "crie como fez dos demais".
O nome fica EXATAMENTE como está no vínculo do contrato (é por ele que a linha do termo acha o código).
"""
import os
import sys

sys.path.insert(0, os.getcwd())
from movizap import banco, catalogo  # noqa: E402

banco.abrir()
criados = existentes = 0
for linha in open(sys.argv[1], encoding="utf-8"):
    linha = linha.rstrip("\n")
    if not linha.strip():
        continue
    tipo, cobranca, nome = linha.split("|", 2)
    ja = banco.um("SELECT codigo FROM catalogo_item WHERE tipo = %s AND lower(btrim(nome)) = lower(btrim(%s))", (tipo, nome))
    if ja:
        existentes += 1
        print("já existe:", ja["codigo"], nome)
        continue
    novo = catalogo.criar({"tipo": tipo, "nome": nome, "cobranca": cobranca or None, "unidade": "un"}, None, origem="contrato_vinculo")
    criados += 1
    print("criado:", novo["codigo"], novo["nome"])
print("criados:", criados, "· já existiam:", existentes)
