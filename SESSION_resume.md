# SESSION_resume.md — Penda AI

**Date** : 11/08/2026 (dernière MAJ)

---

## 🎯 Objectif
Assistant virtuel téléphonique (STT → LLM → TTS) répondant aux appels en français.

---

## ✅ Améliorations réalisées

### 1. Installation des dépendances
- **Whisper** (STT local) — `pip install openai-whisper`
- **ffmpeg** — `sudo apt install ffmpeg` (décodage audio)
- **mistralai** — Correction de l'import (`mistralai.client.sdk.Mistral`)

### 2. Sessions persistantes (SQLite)
- **Fichier** : `database.py`
- **Base** : `data/penda.db`
- **Tables** :
  - `sessions` — Infos d'appel (SID, numéro, durée, statut)
  - `messages` — Historique complet des échanges
  - `call_logs` — Événements tracés (début/fin session)
- **Avantage** : Les sessions survivent aux redémarrages

### 3. Logs structurés
- Chaque message enregistré avec timestamp
- Événements de session tracés
- Historique consultable via API

### 4. Endpoints d'administration
| Route | Description |
|-------|-------------|
| `GET /admin/stats` | Statistiques globales (appels, messages, durée moyenne) |
| `GET /admin/conversation/{call_sid}` | Conversation complète d'un appel |
| `GET /admin` | Dashboard (JSON) |

### 5. Accès distant (11/08/2026)
- **Cloudflare Tunnel** installé pour accès mobile
- URL publique temporaire via trycloudflare.com
- ngrok configuré mais nécessite auth + affiche page de warning

### 6. Correction audio mobile (11/08/2026)
- **TTS** : URL relative `/audio/...` au lieu de `file://` local
- **Autoplay** : AudioContext + fallback bouton 🔊 pour navigateurs mobiles
- **Cross-origin** : crossorigin="anonymous" ajouté

---

## 🔧 Fichiers modifiés/créés

| Fichier | Action | Description |
|---------|--------|-------------|
| `database.py` | **Créé** | Module SQLite + ConversationLogger |
| `sessions/call_manager.py` | **Modifié** | Sessions SQLite au lieu de mémoire |
| `llm/chat.py` | **Corrigé** | Import Mistral corrigé |
| `main.py` | **Modifié** | Init DB + endpoints admin + audio URL |
| `tts/elevenlabs_tts.py` | **Modifié** | URL audio relative au lieu de file:// |
| `templates/test.html` | **Modifié** | AudioContext + fallback playback mobile |

---

## 📊 Base de données

**Emplacement** : `/home/dr-ssa/penda ai/data/penda.db` (40 Ko)

```bash
# Voir les sessions
sqlite3 "/home/dr-ssa/penda ai/data/penda.db" "SELECT * FROM sessions;"

# Voir les messages
sqlite3 "/home/dr-ssa/penda ai/data/penda.db" "SELECT * FROM messages;"

# Stats rapides
sqlite3 "/home/dr-ssa/penda ai/data/penda.db" "SELECT COUNT(*) as appels FROM sessions;"
```

---

## 🚀 Commandes utiles

```bash
# Lancer Penda
screen -dmS penda bash -c 'cd "/home/dr-ssa/penda ai" && python3 main.py'

# Arrêter
screen -S penda -X quit

# Lancer tunnel Cloudflare (accès mobile)
/tmp/cloudflared tunnel --url http://localhost:8000

# Voir les logs
screen -r penda

# Tester l'API
python3 -c "import httpx; print(httpx.get('http://localhost:8000/admin/stats').json())"
```

---

## 🐛 Problèmes résolus

| Problème | Solution |
|----------|----------|
| `No module named 'whisper'` | Installation openai-whisper |
| `No such file or directory: 'ffmpeg'` | `sudo apt install ffmpeg` |
| `cannot import name 'Mistral' from 'mistralai'` | Import corrigé : `from mistralai.client.sdk import Mistral` |
| Sessions perdues au redémarrage | Migration vers SQLite |
| Audio TTS non accessible via tunnel | URL relative `/audio/...` au lieu de `file://` |
| Autoplay bloqué sur mobile | AudioContext + fallback bouton 🔊 |
| ngrok : page de warning + auth requise | Bascule vers Cloudflare Tunnel |

---

## 🎯 État actuel du projet

### Phase 1 — POC (complétée)
- [x] Structure du projet
- [x] Serveur FastAPI
- [x] Module STT (Whisper local)
- [x] Module LLM (Mistral + OpenAI)
- [x] Module TTS (Edge TTS)
- [x] Sessions d'appel (SQLite)
- [x] Page de test web
- [x] Endpoints d'administration
- [x] Accès distant via Cloudflare Tunnel
- [x] Audio mobile corrigé

### Décisions techniques
1. **Edge TTS** au lieu d'ElevenLabs (gratuit)
2. **Mistral** comme LLM principal (gratuit)
3. **Whisper local** pour le STT (gratuit)
4. **SQLite** pour la persistance des sessions
5. **Cloudflare Tunnel** pour l'accès mobile (pas ngrok)
6. **Test local web** d'abord, Twilio après

---

## ⚠️ Problèmes identifiés

| Problème | Détail |
|----------|--------|
| Whisper STT | Transcription imprécise sur CPU (FP16 non supporté) |
| Autoplay mobile | Nécessite fallback AudioContext + bouton |
| Tunnel temporaire | URL Cloudflare changée à chaque relance |

---

## 📝 Prochaines étapes possibles

### Immédiat
- [ ] Configurer Twilio (compte + numéro)
- [ ] Configurer ngrok pour exposer le serveur
- [ ] Tester Penda depuis la page web (http://localhost:8000/test)
- [ ] Premier appel test avec Twilio

### Phase 1 — POC (restant)
- [ ] Gestion des erreurs renforcée
- [ ] Fallback TTS (si Edge TTS échoue)
- [ ] Logs détaillés des appels

### Phase 2 — Intelligence
- [ ] Dashboard HTML pour `/admin`
- [ ] Export des conversations (CSV/JSON)
- [ ] Détection d'intention avancée
- [ ] Prise de rendez-vous
- [ ] Gestion des horaires
- [ ] Mémoire contextuelle améliorée

### Phase 3 — Production
- [ ] Transfert vers humain
- [ ] Alertes email pour appels manqués
- [ ] Authentification pour l'admin
- [ ] Monitoring & métriques

### Phase 4 — SaaS
- [ ] Multi-tenant
- [ ] CRM + calendrier
- [ ] Rappels SMS
- [ ] Landing page + facturation
