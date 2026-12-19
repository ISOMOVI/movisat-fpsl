#!/bin/bash
# Usuario efemero SEM foto, criado e apagado NA MESMA chamada; sonda 3 (subir foto na Minha conta).
cd /home/claude/movizap_painel
D=/home/claude/fpsl_interno/sonda/menu_1812
FOTO=0 venv/bin/python $D/usuario_sonda_menu.py
node $D/sonda_menu3_1812.cjs
rc=$?
SONDA=apagar venv/bin/python $D/usuario_sonda_menu.py
exit $rc
