#!/bin/bash
# Prévias LOCAIS dos builds novos do MoviZap (não publicam nada): o painel (dist_novo) em 5199 e a página pública (dist_publico_novo) em 5198.
# As duas encaminham /api ao painel no ar. Uso: previa2.sh subir | derrubar
cd ~/movizap_painel/frontend || exit 1
case "${1:-}" in
  subir)
    nohup npx vite preview --outDir dist_novo --port 5199 --strictPort --host 127.0.0.1 > /dev/shm/previa.log 2>&1 &
    nohup npx vite preview --config vite.publico.config.js --outDir ../dist_publico_novo --port 5198 --strictPort --host 127.0.0.1 > /dev/shm/previa_pub.log 2>&1 &
    sleep 7
    curl -s -m 5 -o /dev/null -w "previa do painel: %{http_code}\n" http://127.0.0.1:5199/
    curl -s -m 5 -o /dev/null -w "previa da pagina publica: %{http_code}\n" "http://127.0.0.1:5198/pub/f/checklist?c=x"
    ;;
  derrubar)
    for porta in 5199 5198; do
      P=$(ss -ltnp 2>/dev/null | grep ":$porta " | grep -o "pid=[0-9]*" | cut -d= -f2 | head -1)
      [ -n "$P" ] && ps -o cmd= -p "$P" | grep -q "vite preview" && kill "$P"
    done
    sleep 1
    for porta in 5199 5198; do curl -s -m 3 -o /dev/null "http://127.0.0.1:$porta/" && echo "porta $porta AINDA no ar" || echo "porta $porta fora do ar"; done
    ;;
  *) echo "uso: previa2.sh subir|derrubar"; exit 2 ;;
esac
