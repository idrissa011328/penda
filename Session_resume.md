# Session Resume — 06 Août 2026

## Résumé de la session

### Sujet
Construction de **Penda** — IA Réceptionniste Téléphonique qui répond aux appels en français.

### Ce qui a été fait

#### 1. Structure du projet
- Création du dossier `/home/dr-ssa/penda ai/`
- Architecture Python avec FastAPI
- Modules : STT, LLM, TTS, Sessions

#### 2. Code créé
| Fichier | Description |
|---------|-------------|
| `main.py` | Serveur FastAPI + webhooks Twilio + endpoint test local |
| `stt/whisper_stt.py` | Speech-to-Text (Whisper local ou API OpenAI) |
| `llm/chat.py` | LLM (Mistral + OpenAI) avec system prompt "Tu es Penda" |
| `tts/elevenlabs_tts.py` | Text-to-Speech (Edge TTS, gratuit) |
| `sessions/call_manager.py` | Gestionnaire de sessions d'appel |
| `templates/test.html` | Page web de test avec micro |

#### 3. Dépendances installées
- `pip install --break-system-packages -r requirements.txt`
- Packages : fastapi, uvicorn, twilio, httpx, openai, mistralai, edge-tts, pydantic, python-multipart

#### 4. Configuration
- `.env` créé avec `MISTRAL_API_KEY` configuré
- TTS : Edge TTS (gratuit) remplace ElevenLabs (payant)
- STT : Whisper local (gratuit)
- LLM : Mistral (gratuit)

#### 5. Tests
- Serveur démarre : ✅ `{'status': 'healthy'}`
- Page test accessible : ✅ `http://localhost:8000/test`

### Configuration actuelle (.env)
```
MISTRAL_API_KEY=rqCPtudIFpMZ7ZIrw2342G1jQYxvxPKt
LLM_PROVIDER=mistral
STT_MODE=local
TWILIO_ACCOUNT_SID=your_sid        # À remplir
TWILIO_AUTH_TOKEN=your_token       # À remplir
TWILIO_PHONE_NUMBER=+1234567890    # À remplir
NGROK_URL=https://...              # À remplir
```

### Ce qui reste à faire

#### Immédiat
- [ ] Configurer Twilio (compte + numéro)
- [ ] Configurer ngrok
- [ ] Tester Penda depuis la page web
- [ ] Tester Penda avec un vrai appel téléphonique

#### Phase 1 — POC (complété)
- [x] Structure du projet
- [x] Serveur FastAPI
- [x] Module STT
- [x] Module LLM (Mistral + OpenAI)
- [x] Module TTS (Edge TTS)
- [x] Sessions d'appel
- [x] Page de test web

#### Phase 1 — POC (restant)
- [ ] Configurer Twilio
- [ ] Premier appel test
- [ ] Gestion des erreurs
- [ ] Fallback TTS
- [ ] Logs détaillés

#### Phase 2 — Intelligence (Semaine 3-4)
- [ ] Détection d'intention
- [ ] Prise de rendez-vous
- [ ] Gestion des horaires
- [ ] Mémoire avancée

#### Phase 3 — Production (Semaine 5-6)
- [ ] Transfert humain
- [ ] Dashboard admin
- [ ] Logging & monitoring
- [ ] Messages personnalisés

#### Phase 4 — SaaS (Semaine 7+)
- [ ] Multi-tenant
- [ ] CRM + calendrier
- [ ] Rappels SMS
- [ ] Landing page + facturation

### Décisions prises
1. **Bot nommé Penda** (pas "assistant virtuel")
2. **Edge TTS** au lieu d'ElevenLabs (gratuit)
3. **Mistral** comme LLM principal (gratuit)
4. **Whisper local** pour le STT (gratuit)
5. **Test local web** d'abord, Twilio après

### Liens utiles
- Twilio : https://www.twilio.com/try-twilio
- Mistral : https://console.mistral.ai
- Edge TTS : https://github.com/rany2/edge-tts
- Page de test : http://localhost:8000/test

### Commandes utiles
```bash
# Lancer Penda
cd "/home/dr-ssa/penda ai"
screen -dmS penda python3 main.py

# Voir les logs
screen -r penda
# Ctrl+A puis D pour quitter

# Arrêter Penda
screen -X -S penda quit

# Tester le serveur
python3 -c "import httpx; print(httpx.get('http://localhost:8000/health').json())"
```
