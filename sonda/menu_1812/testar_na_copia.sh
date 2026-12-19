#!/bin/bash
# Roda o teste novo na COPIA (fora do src vivo): primeiro sem a correcao (tem de reprovar), depois com ela.
D=/home/claude/fpsl_interno/sonda/menu_1812
C=$D/copia; R=$D/raiz
# a copia volta a ser igual ao vivo antes de cada rodada
rsync -a --delete --exclude node_modules --exclude "dist*" --exclude "*.bak_*" /home/claude/movizap_painel/frontend/ $C/
ln -sfn /home/claude/movizap_painel/frontend/node_modules $C/node_modules
cp $D/foto_ao_vivo_1812.teste.js $C/src/
cd $C
echo "######## SEM a correcao (esperado: reprova)"
npx vitest run src/foto_ao_vivo_1812.teste.js 2>&1 | grep -E "^ +(✓|×)|Tests " | head -10
rm -rf $R; mkdir -p $R/movizap; ln -s $C $R/frontend; cp /home/claude/movizap_painel/movizap/main.py $R/movizap/main.py
echo "######## aplicando na copia"
python3 $D/editar_foto_ao_vivo_1812.py $R
echo "######## COM a correcao: o novo + os 23 vizinhos que montam menu, Inicio, Minha conta e chat"
npx vitest run src/foto_ao_vivo_1812.teste.js src/aparencia_0912.teste.js src/cores_1812.teste.js src/chat_recado_0912.teste.js \
  src/chatinterno_0912.teste.js src/chat_interno.teste.js src/chat_interno_imagens_1012.teste.js src/chat_mescla_0912.teste.js \
  src/aba_oculta_0912.teste.js src/equipe_2409.teste.js src/inicio_agenda_0912.teste.js src/inicio_pessoal_0912.teste.js \
  src/inicio_variante_0912.teste.js src/jornada_0912.teste.js src/menu_fase0_0912.teste.js src/menu_grupos_2110.teste.js \
  src/minhaconta_0912.teste.js src/notificacoes_2509.teste.js src/pausa_play_0912.teste.js src/permissao_paineis_0611.teste.js \
  src/presenca_2409.teste.js src/selos_menu_2210.teste.js src/telas_novas.teste.js src/ux_bloco_d_1512.teste.js 2>&1 \
  | grep -E "^ (✓|×|❯)|FAIL|Test Files|Tests " | head -60
echo "######## main.py corrigido"
python3 -m py_compile $R/movizap/main.py && echo main.py compila
diff /home/claude/movizap_painel/movizap/main.py $R/movizap/main.py; true
