#!/bin/bash
# Ouvre une interface Penda dans le navigateur, en demarrant le serveur
# si necessaire.
#
# Usage : ./ouvrir_interface.sh <chemin>   ex: ./ouvrir_interface.sh /importer

set -u

PROJET="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PORT=8000
URL="http://localhost:${PORT}"
CIBLE="${1:-/accueil}"

cd "$PROJET" || exit 1

if [ -x "venv/bin/python" ]; then
    PY="$PROJET/venv/bin/python"
else
    PY="python3"
fi

est_vif() {
    "$PY" - "$PORT" <<'EOF' 2>/dev/null
import socket, sys
s = socket.socket()
s.settimeout(1)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
    sys.exit(0)
except Exception:
    sys.exit(1)
finally:
    s.close()
EOF
}

previent() { command -v notify-send >/dev/null 2>&1 && notify-send "Penda" "$1"; }

if est_vif; then
    xdg-open "${URL}${CIBLE}" >/dev/null 2>&1
    exit 0
fi

# Serveur arrete : on le relance dans un screen detaché
screen -X -S penda quit >/dev/null 2>&1
pkill -f "venv/bin/python main.py" >/dev/null 2>&1
sleep 1

screen -dmS penda "$PY" main.py >/dev/null 2>&1

for _ in $(seq 1 30); do
    if est_vif; then
        sleep 1
        xdg-open "${URL}${CIBLE}" >/dev/null 2>&1
        exit 0
    fi
    sleep 1
done

previent "Le serveur Penda n'a pas demarre. Lance : bash $PROJET/lancer_penda.sh"
exit 1