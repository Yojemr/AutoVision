#!/usr/bin/env bash
# Levanta AutoVision completo en local: backend (FastAPI) + frontend (Django).
#
#   ./dev.sh start    # inicia ambos servicios en segundo plano
#   ./dev.sh stop     # detiene ambos
#   ./dev.sh status   # muestra el estado y las URLs
#   ./dev.sh logs     # sigue los registros de los dos servicios
#
# Variables opcionales: BACKEND_PORT (8000), FRONTEND_PORT (8001).
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-8001}"
DIR_ESTADO="$RAIZ/.dev"
LOG_BACKEND="$DIR_ESTADO/backend.log"
LOG_FRONTEND="$DIR_ESTADO/frontend.log"
PID_BACKEND="$DIR_ESTADO/backend.pid"
PID_FRONTEND="$DIR_ESTADO/frontend.pid"
PY_BACKEND="$RAIZ/backend/.venv/bin/python"
PY_FRONTEND="$RAIZ/frontend/.venv/bin/python"

mkdir -p "$DIR_ESTADO"

puerto_ocupado() {
    ss -ltn 2>/dev/null | grep -q ":$1 "
}

esperar() {
    local url=$1 nombre=$2
    for _ in $(seq 1 40); do
        if curl -fsS -o /dev/null "$url" 2>/dev/null; then
            echo "  $nombre listo: $url"
            return 0
        fi
        sleep 0.5
    done
    echo "  $nombre NO respondió en $url (revisa los registros)" >&2
    return 1
}

iniciar() {
    if [[ ! -x "$PY_BACKEND" ]]; then
        echo "Falta backend/.venv. Créalo con: python3.12 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt" >&2
        exit 1
    fi
    if [[ ! -x "$PY_FRONTEND" ]]; then
        echo "Falta frontend/.venv. Créalo con: python3.12 -m venv frontend/.venv && frontend/.venv/bin/pip install -r frontend/requirements.txt" >&2
        exit 1
    fi
    if puerto_ocupado "$BACKEND_PORT"; then
        echo "El puerto $BACKEND_PORT ya está ocupado. Ejecuta ./dev.sh stop o usa BACKEND_PORT=..." >&2
        exit 1
    fi
    if puerto_ocupado "$FRONTEND_PORT"; then
        echo "El puerto $FRONTEND_PORT ya está ocupado. Ejecuta ./dev.sh stop o usa FRONTEND_PORT=..." >&2
        exit 1
    fi

    echo "Iniciando backend en el puerto $BACKEND_PORT..."
    (
        cd "$RAIZ/backend"
        nohup "$PY_BACKEND" -m uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" >"$LOG_BACKEND" 2>&1 &
        echo "$!" >"$PID_BACKEND"
    )

    echo "Iniciando frontend en el puerto $FRONTEND_PORT..."
    (
        cd "$RAIZ/frontend"
        AUTOVISION_API_URL="${AUTOVISION_API_URL:-http://127.0.0.1:$BACKEND_PORT}" \
            nohup "$PY_FRONTEND" manage.py runserver "127.0.0.1:$FRONTEND_PORT" --noreload >"$LOG_FRONTEND" 2>&1 &
        echo "$!" >"$PID_FRONTEND"
    )

    echo "Esperando servicios..."
    esperar "http://127.0.0.1:$BACKEND_PORT/health" "backend "
    esperar "http://127.0.0.1:$FRONTEND_PORT/" "frontend"
    echo
    echo "Backend:  http://127.0.0.1:$BACKEND_PORT"
    echo "Swagger:  http://127.0.0.1:$BACKEND_PORT/docs"
    echo "Frontend: http://127.0.0.1:$FRONTEND_PORT"
}

detener() {
    local pidfile pid resultado=0
    for pidfile in "$PID_BACKEND" "$PID_FRONTEND"; do
        [[ -f "$pidfile" ]] || continue
        read -r pid <"$pidfile" || pid=""
        if [[ ! "$pid" =~ ^[1-9][0-9]*$ ]] || ! kill -0 "$pid" 2>/dev/null; then
            rm -f "$pidfile"
            continue
        fi
        kill "$pid" 2>/dev/null || true
        for _ in {1..40}; do
            kill -0 "$pid" 2>/dev/null || break
            sleep 0.25
        done
        if kill -0 "$pid" 2>/dev/null; then
            echo "El proceso $pid sigue activo ($(basename "$pidfile" .pid))." >&2
            resultado=1
            continue
        fi
        rm -f "$pidfile"
        echo "Detenido PID $pid ($(basename "$pidfile" .pid))"
    done
    return "$resultado"
}

estado() {
    local ok=0
    if curl -fsS -o /dev/null "http://127.0.0.1:$BACKEND_PORT/health" 2>/dev/null; then
        echo "backend  ACTIVO   http://127.0.0.1:$BACKEND_PORT"
    else
        echo "backend  DETENIDO (puerto $BACKEND_PORT)"
        ok=1
    fi
    if curl -fsS -o /dev/null "http://127.0.0.1:$FRONTEND_PORT/" 2>/dev/null; then
        echo "frontend ACTIVO   http://127.0.0.1:$FRONTEND_PORT"
    else
        echo "frontend DETENIDO (puerto $FRONTEND_PORT)"
        ok=1
    fi
    return $ok
}

case "${1:-start}" in
    start) iniciar ;;
    stop) detener ;;
    restart) detener; iniciar ;;
    status) estado ;;
    logs) tail -n 40 -f "$LOG_BACKEND" "$LOG_FRONTEND" ;;
    *)
        echo "Uso: $0 {start|stop|restart|status|logs}" >&2
        exit 2
        ;;
esac
