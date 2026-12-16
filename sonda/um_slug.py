"""Imprime o slug de UM formulário público ativo do MoviZap (só leitura). Uso: cd ~/movizap_painel && ./venv/bin/python este.py"""
import os, sys
sys.path.insert(0, os.getcwd())
from movizap import banco
banco.abrir()
try:
    print(banco.um("SELECT slug FROM formulario WHERE ativo ORDER BY id LIMIT 1")["slug"])
finally:
    banco.fechar()
