#!/bin/bash
# === Lancer Penda ===
# Double-clique sur ce fichier pour démarrer le bot

cd "/home/dr-ssa/penda ai"

# Arrouter l'ancien processus s'il existe
screen -X -S penda quit 2>/dev/null
pkill -f "python3 main.py" 2>/dev/null
sleep 1

# Lancer Penda
screen -dmS penda python3 main.py
sleep 2

# Vérifier que ça marche
if python3 -c "import httpx; httpx.get('http://localhost:8000/health')" 2>/dev/null; then
    xdg-open http://localhost:8000/test 2>/dev/null
    notify-send "Penda" "Bot démarré avec succès !" 2>/dev/null
    echo "✅ Penda est lancé !"
    echo "📱 Page de test : http://localhost:8000/test"
else
    echo "❌ Erreur au démarrage"
fi

echo ""
echo "Pour arrêter : screen -X -S penda quit"
read -p "Appuie sur Entrée pour quitter..."
