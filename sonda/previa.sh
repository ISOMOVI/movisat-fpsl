#!/bin/bash
# Prévia LOCAL do build novo do MoviZap (não publica nada): serve `dist_novo` em 127.0.0.1:5199 e encaminha /api ao painel.
# Uso: previa.sh subir | derrubar
set -u
PID=/dev/shm/previa.pid
case "${1:-}" in
  subir)
    cd ~/movizap_painel/frontend || exit 1
    nohup npx vite preview --outDir dist_novo --port 5199 --strictPort --host 127.0.0.1 > /dev/shm/previa.log 2>&1 &
    echo $! > "$PID"
    sleep 6
    curl -s -m 5 -o /dev/null -w "previa: %{http_code}\n" http://127.0.0.1:5199/
    curl -s -m 5 -o /dev/null -w "api pela previa, sem login: %{http_code}\n" http://127.0.0.1:5199/api/fpsl-interno/os
    ;;
  derrubar)
    [ -f "$PID" ] && pkill -P "$(cat "$PID")" 2>/dev/null; [ -f "$PID" ] && kill "$(cat "$PID")" 2>/dev/null; rm -f "$PID"
    sleep 1; curl -s -m 3 -o /dev/null -w "previa depois de derrubar: %{http_code}\n" http://127.0.0.1:5199/ || echo "previa fora do ar"
    ;;
  *) echo "uso: previa.sh subir|derrubar"; exit 2 ;;
esac
