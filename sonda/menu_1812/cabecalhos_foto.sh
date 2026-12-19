#!/bin/bash
# Cabecalhos da rota de foto (GET, so leitura) com o token do usuario efemero, lido do arquivo (nunca em argv).
cd /home/claude/movizap_painel
D=/home/claude/fpsl_interno/sonda/menu_1812
venv/bin/python $D/usuario_sonda_menu.py
P=/dev/shm/sonda_menu_1812
printf 'header = "Authorization: Bearer %s"\n' "$(cat $P/a.token)" > $P/curl.cfg; chmod 600 $P/curl.cfg
for id in 124 123 121; do echo "== foto $id"; curl -s -o /dev/null -D - -K $P/curl.cfg http://127.0.0.1:8008/api/atendentes/$id/foto | grep -iv "^date\|^server"; done
echo "== sessao/eu tem_foto"; curl -s -K $P/curl.cfg http://127.0.0.1:8008/api/sessao/eu | head -c 300 | tr ',' '\n' | grep -i "foto\|atendente_id"
rm -f $P/curl.cfg
SONDA=apagar venv/bin/python $D/usuario_sonda_menu.py
