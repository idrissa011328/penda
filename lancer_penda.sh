#!/bin/bash
# === Lancer Penda ===
# Double-clique sur ce fichier pour démarrer le bot

cd "$(dirname "$(readlink -f "$0")")" || exit 1

NGROK="$HOME/.local/bin/ngrok"
DEFAULT_URL="https://onyx-sandpit-cloud.ngrok-free.dev"

# Préférer le venv : le python système n'a pas les dépendances
if [ -x "venv/bin/python" ]; then
    PY="venv/bin/python"
else
    PY="python3"
    echo "⚠️  venv introuvable — lancement avec le python système"
fi

# 1) Tunnel public : démarrer ngrok s'il n'est pas déjà là
if ! curl -s -m 3 http://127.0.0.1:4040/api/tunnels >/dev/null 2>&1; then
    echo "🌐 Démarrage du tunnel ngrok..."
    setsid nohup "$NGROK" http 8000 --log /tmp/ngrok_penda.log >/dev/null 2>&1 < /dev/null &
    sleep 7
fi

# 2) Récupérer l'URL publique réelle
URL=$(curl -s -m 4 http://127.0.0.1:4040/api/tunnels 2>/dev/null \
      | grep -o '"public_url":"https://[^"]*"' | head -1 | cut -d'"' -f4)
[ -z "$URL" ] && URL="$DEFAULT_URL"

# 3) Mettre à jour .env (webhooks vocaux)
sed -i "s|^NGROK_URL=.*|NGROK_URL=$URL|" .env

# 4) Arrêter l'ancien processus s'il existe
screen -S penda -X quit 2>/dev/null
pkill -f "python.*main\.py" 2>/dev/null
sleep 1

# 5) Lancer Penda
screen -dmS penda "$PY" main.py
sleep 5

# 6) Vérifier que ça marche
if curl -s -m 5 http://localhost:8000/health >/dev/null 2>&1; then
    xdg-open "$URL/test" 2>/dev/null
    notify-send "Penda" "Bot démarré !" 2>/dev/null
    echo "✅ Penda est lancé !"
    echo "🌐 Lien public : $URL/test"
    echo "🎤 Test vocal  : http://localhost:8000/test"
    echo "📚 Cours      : $URL/course"
else
    echo "❌ Erreur au démarrage — voir les logs : screen -r penda"
fi

echo ""
echo "Pour arrêter : screen -X -S penda quit"
read -p "Appuie sur Entrée pour quitter..."
