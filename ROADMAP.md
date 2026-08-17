# ROADMAP DÉTAILLÉE — PENDA

## 🎯 Objectif final
Penda = assistant téléphonique IA en français, capable de :
- Répondre aux appels 24/7
- Comprendre et répondre en français naturel
- Prendre des messages
- Prendre des rendez-vous
- Transférer vers un humain
- Fonctionner pour plusieurs clients (SaaS)

---

## PHASE 1 — POC FONCTIONNEL (Semaine 1-2) 🔴 EN COURS

### Étape 1.1 : Setup environnement
- [ ] Installer Python 3.11+ si absent
- [ ] `cd /home/dr-ssa/ai-receptionist`
- [ ] `pip install -r requirements.txt`
- [ ] `cp .env.example .env`
- [ ] Tester que le serveur démarre : `python main.py`

### Étape 1.2 : Configuration Twilio
- [ ] Créer compte Twilio (gratuit $15 de crédit)
- [ ] Acheter un numéro français (+33)
- [ ] Récupérer SID Account + Auth Token
- [ ] Mettre dans `.env`
- [ ] Installer ngrok : `snap install ngrok`
- [ ] Lancer ngrok : `ngrok http 8000`
- [ ] Copier l'URL ngrok dans `.env` → `NGROK_URL`
- [ ] Configurer webhook Twilio :
  - Voice → A Call Comes In → `https://votre-ngrok/voice/incoming` (HTTP POST)
  - Voice → A Call Status Changes → `https://votre-ngrok/voice/status` (HTTP POST)

### Étape 1.3 : Configuration LLM
- [ ] Créer compte Mistral AI (gratuit)
- [ ] Générer API Key
- [ ] Mettre `MISTRAL_API_KEY` dans `.env`
- [ ] Tester la génération de réponse seul

### Étape 1.4 : Configuration TTS
- [ ] Créer compte ElevenLabs (gratuit 10k car/mois)
- [ ] Générer API Key
- [ ] Choisir une voix française (voice_id)
- [ ] Mettre dans `.env`

### Étape 1.5 : Premier test complet
- [ ] Lancer `python main.py`
- [ ] Lancer ngrok
- [ ] Appeler le numéro Twilio depuis ton téléphone
- [ ] Vérifier : accueil → parole → réponse audio
- [ ] Débugger si besoin

### Étape 1.6 : Améliorations POC
- [ ] Ajouter la gestion des erreurs (si Twilio est down, si LLM timeout)
- [ ] Ajouter un fallback TTS (si ElevenLabs plante → Twilio TTS)
- [ ] Limiter les appels à 2 minutes max
- [ ] Ajouter des logs plus détaillés
- [ ] Sauvegarder les conversations en JSON

---

## PHASE 2 — INTELLIGENCE CONVERSATIONNELLE (Semaine 3-4) 🟡

### Étape 2.1 : Détection d'intention
- [ ] Créer un module `intent/classifier.py`
- [ ] Intents à détecter :
  - `prendre_rdv` → demander nom, date, heure
  - `info_entreprise` → horaires, adresse, services
  - `laisser_message` → prendre un message pour quelqu'un
  - `transfert` → transférer vers un humain
  - `generique` → conversation libre
- [ ] Utiliser le LLM pour classifier les intentions
- [ ] Router vers le bon handler

### Étape 2.2 : Prise de rendez-vous
- [ ] Créer un module `features/rendezvous.py`
- [ ] Stocker les RDV en JSON (puis SQLite)
- [ ] Demander : nom, téléphone, date, heure, motif
- [ ] Confirmer le RDV à l'utilisateur
- [ ] Envoyer une notification (email/SMS) → plus tard

### Étape 2.3 : Gestion des horaires
- [ ] Créer un module `features/horaires.py`
- [ ] Configurer les horaires d'ouverture par défaut
- [ ] Si hors horaires → message automatique
- [ ] Permettre au client de personnaliser ses horaires

### Étape 2.4 : Mémoire avancée
- [ ] Historique par numéro de téléphone
- [ ] Si l'appelant est un client fidèle → le reconnaître
- [ ] Contexte de la conversation (pas juste les 5 derniers messages)
- [ ] Résumé automatique de chaque appel

### Étape 2.5 : Musique d'attente / silence
- [ ] Ajouter une musique d'attente pendant le traitement
- [ ] Gérer les silences (relance après 5s)
- [ ] Gérer les interruptions (l'utilisateur coupe la parole)

---

## PHASE 3 — PRODUCTION (Semaine 5-6) 🟢

### Étape 3.1 : Transfert humain
- [ ] Créer un module `features/transfer.py`
- [ ] Détecter quand l'utilisateur veut parler à un humain
- [ ] Transférer vers un numéro configuré
- [ ] Si indisponible → laisser un message

### Étape 3.2 : Dashboard admin
- [ ] Créer une page web `/admin`
- [ ] Liste des appels (date, durée, statut, résumé)
- [ ] Statistiques (nombre d'appels, pics d'activité)
- [ ] Configuration (horaires, messages d'accueil, etc.)
- [ ] Techno : HTMX + Jinja2 (simple) ou React (plus complexe)

### Étape 3.3 : Logging & monitoring
- [ ] Logger chaque appel en base SQLite
- [ ] Métriques : durée moyenne, nombre de messages, erreurs
- [ ] Alerte si le taux d'erreur dépasse un seuil
- [ ] Dashboard Grafana (optionnel)

### Étape 3.4 : Messages personnalisés
- [ ] Chaque entreprise configure :
  - Nom de l'entreprise
  - Message d'accueil personnalisé
  - Réponses aux questions fréquentes
  - Numéro de transfert
- [ ] Stockage en base de données (SQLite → PostgreSQL)

### Étape 3.5 : Détection de langue
- [ ] Détecter la langue de l'appelant
- [ ] Répondre dans la même langue
- [ ] Français par défaut

---

## PHASE 4 — AVANCÉ / SaaS (Semaine 7+) 🔵

### Étape 4.1 : Multi-tenant
- [ ] Base de données par client (ou shared DB)
- [ ] Authentification (login/mot de passe)
- [ ] Chaque client configure son propre Penda
- [ ] API keys par client

### Étape 4.2 : Intégration CRM
- [ ] HubSpot API
- [ ] Salesforce API
- [ ] Google Contacts
- [ ] Créer un contact automatiquement après appel

### Étape 4.3 : Intégration calendrier
- [ ] Google Calendar API
- [ ] Outlook Calendar API
- [ ] Vérifier disponibilité en temps réel
- [ ] Créer/annuler/modifier des RDV

### Étape 4.4 : Rappels automatiques
- [ ] Rappel SMS 24h avant RDV
- [ ] Rappel SMS 1h avant RDV
- [ ] Confirmation de RDV par SMS

### Étape 4.5 : Multilingue
- [ ] Anglais
- [ ] Espagnol
- [ ] Arabe
- [ ] Détection automatique de la langue

### Étape 4.6 : Mode SaaS
- [ ] Landing page (Next.js ou autre)
- [ ] Page de pricing
- [ ] Système de facturation (Stripe)
- [ ] Onboarding automatique
- [ ] Support client

---

## 📁 ARCHITECTURE CIBLE

```
ai-receptionist/
├── main.py                    # Entrée FastAPI
├── config.py                  # Configuration centralisée
├── database.py                # Connexion DB
├── models.py                  # Modèles Pydantic
│
├── stt/
│   ├── __init__.py
│   ├── whisper_stt.py         # Whisper local
│   └── openai_stt.py          # Whisper API
│
├── llm/
│   ├── __init__.py
│   ├── chat.py                # Routeur LLM
│   ├── mistral.py             # Mistral client
│   └── openai_llm.py          # OpenAI client
│
├── tts/
│   ├── __init__.py
│   ├── elevenlabs_tts.py      # ElevenLabs
│   └── fallback.py            # TTS de fallback
│
├── intent/
│   ├── __init__.py
│   ├── classifier.py          # Détection d'intention
│   └── handlers.py            # Handlers par intention
│
├── features/
│   ├── __init__.py
│   ├── rendezvous.py          # Prise de RDV
│   ├── message.py             # Prise de message
│   ├── transfer.py            # Transfert humain
│   └── horaires.py            # Gestion horaires
│
├── sessions/
│   ├── __init__.py
│   └── call_manager.py        # Sessions en mémoire
│
├── web/
│   ├── admin/                 # Dashboard admin
│   │   ├── routes.py
│   │   ├── templates/
│   │   └── static/
│   └── api/                   # API REST
│       └── routes.py
│
├── data/
│   ├── rendezvous.json        # RDV (puis SQLite)
│   └── conversations/         # Logs d'appels
│
├── tests/
│   ├── test_llm.py
│   ├── test_stt.py
│   ├── test_intent.py
│   └── test_api.py
│
├── .env                       # Clés API (NE PAS COMMITER)
├── .env.example               # Template
├── requirements.txt           # Dépendances
├── README.md
├── penda                      # Suivi projet
└── ROADMAP.md
```

---

## ⏱️ ESTIMATION TEMPS

| Phase | Durée estimée | Difficulté |
|-------|---------------|------------|
| Phase 1 (POC) | 3-5 jours | ⭐⭐ Facile |
| Phase 2 (Intelligence) | 5-7 jours | ⭐⭐⭐ Moyen |
| Phase 3 (Production) | 7-10 jours | ⭐⭐⭐⭐ Difficile |
| Phase 4 (SaaS) | 14-21 jours | ⭐⭐⭐⭐⭐ Expert |

---

## 🎯 PROCHAINE ACTION IMMÉDIATE

```
→ Installer les dépendances : pip install -r requirements.txt
→ Configurer .env avec les clés API
→ Tester : python main.py
→ Appeler depuis un téléphone
```
