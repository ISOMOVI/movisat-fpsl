#!/bin/bash
# Tudo na COPIA (fora do src vivo): aplica o pacote, roda os testes novos + os da Karla + vizinhos,
# confere o backend sem subir o app, builda e prova em tela com dois usuarios efemeros.
D=/home/claude/fpsl_interno/sonda/menu_1812
C=$D/copia; R=$D/raiz; S=/dev/shm/sonda_fotos_1812
mkdir -p -m 700 $S
rm -rf $C $R; mkdir -p $C $R/movizap
rsync -a --exclude node_modules --exclude "dist*" --exclude "*.bak_*" /home/claude/movizap_painel/frontend/ $C/
ln -sfn /home/claude/movizap_painel/frontend/node_modules $C/node_modules
ln -s $C $R/frontend; cp /home/claude/movizap_painel/movizap/main.py $R/movizap/main.py
echo "######## aplicando o pacote na copia"
python3 $D/aplicar_fotos_1812.py $R $D/pacote || exit 1
cd $C
echo "######## vitest: novos + Karla + vizinhos"
VIZ="aparencia_0912 cores_1812 chat_recado_0912 chatinterno_0912 chat_interno chat_interno_imagens_1012 chat_mescla_0912
aba_oculta_0912 equipe_2409 inicio_agenda_0912 inicio_pessoal_0912 inicio_variante_0912 jornada_0912 menu_fase0_0912
menu_grupos_2110 minhaconta_0912 notificacoes_2509 pausa_play_0912 permissao_paineis_0611 presenca_2409 selos_menu_2210
telas_novas ux_bloco_d_1512 agendamentos_0912 solicitacoes_abas_1012 abas_do_painel_0611 avisos_de_evento_1112
baixar_protegido_2611 botao_formulario_interno_2711 cadastro_migradas_0912 caixa_0912_tres celular_1712
divisor_sem_faixa_0912 email_contas_interno_0912 ficha_1510 ficha_e_rotulos operacional_1412 setas_0912 ux_bloco_a_1512"
LISTA="src/fotos_ao_vivo_1812.teste.js src/telas_ao_vivo_1812.teste.js"
for v in $VIZ; do [ -f src/$v.teste.js ] && LISTA="$LISTA src/$v.teste.js"; done
npx vitest run $LISTA 2>&1 | grep -E "^ (✓|×|❯)|^   (×|✓) |FAIL|Test Files|Tests |AssertionError|Error:" | head -90
echo "######## backend"
python3 -m py_compile $R/movizap/main.py && echo "main.py compila"
cd /home/claude/movizap_painel && venv/bin/python $D/conferir_backend.py $R/movizap/main.py
echo "######## build da copia"
cd $C && timeout 300 npx vite build --outDir $S/dist --emptyOutDir 2>&1 | grep -E "built in|error" | head -5
[ "$SO_TESTES" = "1" ] && exit 0
echo "######## prova em tela (vite preview 4199 -> /api no 8008)"
nohup npx vite preview --outDir $S/dist --port 4199 --strictPort --host 127.0.0.1 > $S/preview.log 2>&1 &
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:4199/ && break; sleep 1; done
cd /home/claude/movizap_painel
venv/bin/python $D/usuarios_sonda_fotos.py
node $D/sonda_fotos_1812.cjs
SONDA=apagar venv/bin/python $D/usuarios_sonda_fotos.py
pkill -f "vite preview --outDir $S/dist"; sleep 1
curl -s -o /dev/null -w "preview depois de encerrado: %{http_code}\n" http://127.0.0.1:4199/
true
