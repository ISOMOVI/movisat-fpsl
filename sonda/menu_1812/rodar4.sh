#!/bin/bash
# Prova em tela da CORRECAO, sem publicar: build da copia em /dev/shm, servido por `vite preview` na porta 4199
# (o /api vai por proxy ao 8008). Usuario efemero SEM foto criado e apagado na mesma chamada; o preview e morto no fim.
D=/home/claude/fpsl_interno/sonda/menu_1812
C=$D/copia; OUT=/dev/shm/sonda_menu_1812/dist_copia
cd $C
grep -n "target" vite.config.js | head -3
timeout 300 npx vite build --outDir $OUT --emptyOutDir 2>&1 | tail -1
nohup npx vite preview --outDir $OUT --port 4199 --strictPort --host 127.0.0.1 > /dev/shm/sonda_menu_1812/preview.log 2>&1 &
PV=$!
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:4199/ && break; sleep 1; done
cd /home/claude/movizap_painel
FOTO=0 venv/bin/python $D/usuario_sonda_menu.py
echo "== antes (publicado, 8008)"; node $D/sonda_menu3_1812.cjs
echo "== depois (copia corrigida, 4199)"; BASE=http://127.0.0.1:4199 node $D/sonda_menu3_1812.cjs
SONDA=apagar venv/bin/python $D/usuario_sonda_menu.py
kill $PV 2>/dev/null; pkill -f "vite preview --outDir $OUT" 2>/dev/null; sleep 1
curl -s -o /dev/null -w "preview depois de morto: %{http_code}\n" http://127.0.0.1:4199/ || true
