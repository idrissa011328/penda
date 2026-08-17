#!/bin/bash
# === Arrêter Penda ===
# Double-clique sur ce fichier pour arrêter le bot

screen -X -S penda quit 2>/dev/null
pkill -f "python3 main.py" 2>/dev/null

notify-send "Penda" "Bot arrêté." 2>/dev/null
echo "🛑 Penda est arrêté."

read -p "Appuie sur Entrée pour quitter..."
