#!/bin/bash
# Usuario efemero criado e apagado NA MESMA chamada; sonda 2 em duas larguras.
cd /home/claude/movizap_painel
D=/home/claude/fpsl_interno/sonda/menu_1812
venv/bin/python $D/usuario_sonda_menu.py
venv/bin/python $D/colegas.py
LARGURA=1600 node $D/sonda_menu2_1812.cjs
LARGURA=1280 node $D/sonda_menu2_1812.cjs
rc=$?
SONDA=apagar venv/bin/python $D/usuario_sonda_menu.py
exit $rc
