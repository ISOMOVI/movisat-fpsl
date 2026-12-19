#!/bin/bash
# Cria o usuario efemero, roda a sonda e apaga o usuario NA MESMA chamada (mesmo se a sonda falhar).
cd /home/claude/movizap_painel
D=/home/claude/fpsl_interno/sonda/menu_1812
venv/bin/python $D/usuario_sonda_menu.py
node $D/sonda_menu_1812.cjs
rc=$?
SONDA=apagar venv/bin/python $D/usuario_sonda_menu.py
exit $rc
