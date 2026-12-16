# -*- coding: utf-8 -*-
"""Cria no catálogo do MoviZap, como SERVIÇO mensal, os planos passados (os perfis da WESO). Idempotente.

    cd ~/movizap_painel && ./venv/bin/python <este arquivo> "PLANO FULL MANAGER + CHECKLIST" ["PLANO ..."]
    cd ~/movizap_painel && ./venv/bin/python <este arquivo> @/caminho/planos.txt      (um nome por linha)
🔵 Dele, 15/12: "certificar que todo produto ou serviço mapeado tenha um código" · "planos, central, etc tudo tem destino".
"""
import os
import sys

sys.path.insert(0, os.getcwd())
from movizap import banco, catalogo  # noqa: E402

nomes = []
for a in sys.argv[1:]:
    if a.startswith("@"):
        nomes += [l.strip() for l in open(a[1:], encoding="utf-8") if l.strip()]
    else:
        nomes.append(a)
banco.abrir()
for nome in nomes:
    ja = banco.um("SELECT codigo FROM catalogo_item WHERE tipo = 'servico' AND lower(btrim(nome)) = lower(btrim(%s))", (nome,))
    if ja:
        print("já existe:", ja["codigo"], nome)
        continue
    novo = catalogo.criar({"tipo": "servico", "nome": nome, "cobranca": "mensal", "unidade": "un"}, None, origem="weso_perfil")
    print("criado:", novo["codigo"], novo["nome"])
