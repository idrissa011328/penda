#!/bin/bash
# Enregistre la cle API Mistral dans .env sans l'afficher a l'ecran
# et sans l'ecrire dans l'historique bash.
cd "$(dirname "$(readlink -f "$0")")" || exit 1

if [ ! -f .env ]; then
  cp .env.example .env
fi
chmod 600 .env

printf "Colle ta cle API Mistral puis Entrée.\n"
printf "(rien ne s'affiche, c'est normal)\n\n"

read -r -s KEY
echo

if [ -z "$KEY" ]; then
  echo "Aucune clé saisie, abandon."
  exit 1
fi

case "$KEY" in
  *" "*) echo "La clé contient un espace, elle est probablement mal copiée. Abandon."; exit 1 ;;
  sk-*) echo "Attention : cette clé ressemble à une clé OpenAI, pas Mistral." ;;
esac

ESCAPED=$(printf '%s' "$KEY" | sed -e 's/[\/&]/\\&/g')

if grep -q '^MISTRAL_API_KEY=' .env; then
  sed -i "s|^MISTRAL_API_KEY=.*|MISTRAL_API_KEY=${ESCAPED}|" .env
else
  printf '\n# === Cle API Mistral ===\nMISTRAL_API_KEY=%s\n' "$KEY" >> .env
fi

chmod 600 .env

echo
echo "Clé enregistrée dans $(pwd)/.env"
echo "Masquée ci-dessous pour la vérification (4 premiers caractères) :"
grep '^MISTRAL_API_KEY=' .env | sed -E 's/=(.{0,4}).*/=\1…/'
echo
echo "Le serveur doit redémarrer pour la prendre en compte."