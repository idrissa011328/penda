# IA Réceptionniste Téléphonique — POC

**Penda** — Assistant virtuel qui répond aux appels téléphoniques en français.

## Architecture

```
Appelant → Twilio → FastAPI → STT (Whisper) → LLM (Mistral/GPT-4) → TTS (ElevenLabs) → Twilio → Appelant
```

## Installation

```bash
cd /home/dr-ssa/ai-receptionist
pip install -r requirements.txt
```

## Configuration

```bash
cp .env.example .env
# Éditer .env avec vos clés API
```

## Clés API nécessaires

| Service | Pourquoi | Lien inscription |
|---------|----------|-----------------|
| **Twilio** | Recevoir les appels | twilio.com (essai gratuit $15) |
| **Mistral** | LLM en français | console.mistral.ai (gratuit) |
| **OpenAI** | LLM alternative | platform.openai.com |
| **ElevenLabs** | TTS voix réaliste | elevenlabs.io (gratuit 10k caractères/mois) |

## Lancement

```bash
# Démarrer le serveur
python main.py

# Le serveur écoute sur http://localhost:8000
```

## Exposition locale (pour Twilio)

Twilio a besoin d'une URL publique. Options :

```bash
# Option 1: ngrok
ngrok http 8000

# Option 2: cloudflared
cloudflared tunnel --url http://localhost:8000
```

Mettre à jour `NGROK_URL` dans `.env` avec l'URL générée.

## Configuration Twilio

1. Créer un compte Twilio
2. Acheter un numéro de téléphone ($1/mois)
3. Dans la console Twilio → Numéro → Voice → A Webhook
4. Mettre : `https://votre-url/voice/incoming` (POST)
5. Mettre : `https://votre-url/voice/status` (POST) pour les statuts

## Endpoints

| Route | Méthode | Description |
|-------|---------|-------------|
| `/` | GET | Status du serveur |
| `/voice/incoming` | POST | Webhook d'appel entrant |
| `/voice/process` | POST | Traitement de la parole |
| `/voice/status` | POST | Statut de l'appel |
| `/health` | GET | Health check |

## Tester sans Twilio

Ouvrir dans le navigateur : `http://localhost:8000`

## Structure du projet

```
ai-receptionist/
├── main.py              # Serveur FastAPI + webhooks Twilio
├── requirements.txt     # Dépendances Python
├── .env.example         # Template de configuration
├── stt/
│   └── whisper_stt.py   # Speech-to-Text (Whisper local ou API)
├── llm/
│   └── chat.py          # Génération de réponse (Mistral / OpenAI)
├── tts/
│   └── elevenlabs_tts.py # Text-to-Speech (ElevenLabs)
└── sessions/
    └── call_manager.py  # Gestion des sessions d'appel
```
