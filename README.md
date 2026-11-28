# Penda

**Penda** — Deux capacités :

1. **Partenaire de conversation anglaise** — assistant vocal qui répond en anglais.
2. **Tuteur de cours PDF** — indexe tes cours et t'explique un passage en détail.

> Le README historique décrivait un assistant téléphonique francophone.
> Le code a evolved vers un tuteur anglais (`llm/english_chat.py`, voix `en-US`),
> et le module cours est venu s'ajouter ensuite.

## Architecture conversation

```
Caller → Twilio → FastAPI → STT (Whisper) → LLM (Mistral/GPT) → TTS (Edge) → Twilio → Caller
```

## Installation

```bash
pip install -r requirements.txt
sudo apt install poppler-utils   # pour l'indexation des cours PDF
```

## Configuration

```bash
cp .env.example .env
# Éditer .env avec vos clés API
```

## Clés API nécessaires

| Service | Pourquoi | Lien inscription |
|---------|----------|-----------------|
| **Mistral** *(ou OpenAI)* | LLM : conversation et explication des cours | console.mistral.ai (gratuit) |
| **Twilio** | Recevoir les appels *(plus utilisé pour l'essai web)* | twilio.com (essai gratuit $15) |

Le TTS utilise **Edge TTS** (gratuit, sans clé). Le STT utilise **Whisper local**
(gratuit). Seul le LLM demande une clé — voir `.env.example`.

## Lancement

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # puis renseigner MISTRAL_API_KEY

python main.py             # http://localhost:8000
```

| Page | Usage |
|------|-------|
| `/` | État du serveur |
| `/accueil` | Page d'accueil avec les deux interfaces de cours |
| `/importer` | **Interface 1** : déposer des PDF de leçons à traiter |
| `/ecoute` | **Interface 2** : choisir un PDF indexé et écouter l'explication |
| `/test` | Test vocal (micro) |
| `/course` | Ancienne page cours (remplacée par `/importer` + `/ecoute`) |
| `/admin` | Statistiques et conversations |

### Lancer une interface depuis le Bureau

Deux lanceurs sont installés sur le Bureau :

- **1 - Importer des cours** → `http://localhost:8000/importer`
- **2 - Ecouter une lecon** → `http://localhost:8000/ecoute`

Double-clique sur l'un d'eux : le serveur Penda démarre automatiquement s'il est
arrêté, puis le navigateur s'ouvre sur la bonne interface. Le script utilisé est
`./ouvrir_interface.sh <chemin>` (il accepts `/accueil`, `/importer`, `/ecoute`).

L'import de PDF est **synchrone** : la requête HTTP reste ouverte pendant le
traitement (environ 1 à 2 minutes pour 30 pages avec transcription des formules).
Sans navigateur, l'upload reste utilisable en ligne de commande :

```bash
curl -X POST http://localhost:8000/courses/upload \
  -F "file=@/chemin/vers/lecon.pdf" \
  -F "subject=physique" -F "title=Ma leçon" -F "transcribe=true"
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
| `/voice/test` | POST | Essai local audio → STT → LLM → TTS |
| `/health` | GET | Health check |
| `/test` | GET | Page de test vocale |
| `/admin` | GET | Tableau de bord |
| `/admin/stats` | GET | Statistiques d'appels |

Les endpoints `/courses/*` sont documentés plus bas.

## Tester sans Twilio

Ouvrir `http://localhost:8000/test` dans le navigateur.

## Structure du projet

```
penda/
├── main.py              # Serveur FastAPI + webhooks Twilio + API cours
├── database.py          # SQLite : sessions d'appel
├── courses/             # Indexation et explication des cours PDF
│   ├── store.py         # Schéma SQLite + recherche FTS5
│   ├── ingest.py        # Extraction du texte et des formules
│   ├── vision.py        # Transcription des formules en LaTeX
│   └── explain.py       # RAG : question → explication détaillée
├── requirements.txt     # Dépendances Python
├── .env.example         # Template de configuration
├── stt/
│   └── whisper_stt.py   # Speech-to-Text (Whisper local ou API)
├── llm/
│   └── english_chat.py  # Génération de réponse (Mistral / OpenAI)
├── tts/
│   └── elevenlabs_tts.py # Text-to-Speech (Edge TTS)
├── templates/
│   ├── english_test.html # Page de test vocale
│   └── course.html      # Interface d'explication des cours
└── sessions/
    └── call_manager.py  # Gestion des sessions d'appel
```

---

# Explication des cours PDF

Penda peut indexer tes cours PDF et t'expliquer une partie du cours en détail,
en anglais, à partir de ton propre matériel.

## Le problème que ça résout

Dans un PDF de cours, **les formules ne sont pas du texte** : elles sont stockées
comme des images. `pdftotext` récupère la prose parfaitement mais perd les
formules, soit la moitié la plus importante d'un cours de physique.

```
Step 1 — the angle to use
The 35 km leg is 60° from north, so the angle between the two legs is
Step 2 — magnitude, law of cosines        ← la formule a disparu
```

Penda contourne ça en envoyant les images des formules à un **modèle vision**
qui les retranscrit en LaTeX.

## Prérequis

```bash
sudo apt install poppler-utils   # pdftotext, pdfimages, pdfinfo
```

## Indexer un cours

Depuis l'interface web (`http://localhost:8000/course`) ou en ligne de commande :

```bash
curl -X POST http://localhost:8000/courses/upload \
  -F "file=@Vectors_Course.pdf" \
  -F "subject=physics" \
  -F "title=Vectors" \
  -F "transcribe=true"
```

- `transcribe=true` transcrit les formules via le modèle vision. C'est **lent** :
  un cours de 30 pages fait ~20 appels API (lots de 8 images).
- `transcribe=false` indexe uniquement la prose : instantané, mais sans formules.

## Poser une question

```bash
curl -X POST http://localhost:8000/courses/physics-vectors/explain \
  -H "Content-Type: application/json" \
  -d '{"question": "Explain the dot product and why A·B is a projection", "depth": "deep"}'
```

`depth` : `quick` (~150 mots), `standard` (~400), `deep` (~900, avec dérivation
complète, deux exemples chiffrés et les erreurs classiques).

## Endpoints

| Route | Méthode | Description |
|-------|---------|-------------|
| `/course` | GET | Interface web |
| `/courses` | GET | Liste des cours indexés |
| `/courses/stats` | GET | Statistiques globales |
| `/courses/upload` | POST | Indexe un PDF |
| `/courses/{slug}` | GET | Plan du cours (sections, pages) |
| `/courses/{slug}/sections/{n}` | GET | Contu d'une section + ses formules |
| `/courses/{slug}/explain` | POST | Explication détaillée |

## Statut d'un cours

| Statut | Signification |
|--------|---------------|
| `ready` | Indexé, prose et formules transcrites |
| `degraded` | Indexé mais **formules manquantes** (clé vision invalide, quota). Le cours reste interrogeable, l'avertissement est renvoyé avec chaque explication |
| `error` | L'ingestion a échoué |

Un cours `degraded` n'est jamais marqué `ready` en silence : si toutes les
transcriptions échouent, le motif est enregistré et remonté à l'utilisateur.

## Limites connues

- La recherche utilise **BM25** (FTS5), pas des embeddings. Sur une question
  ambiguë, le classement peut être imparfait — passer aux embeddings si ça gêne.
- Les **figures et diagrammes** sont ignorés (seules les bandes de formules sont
  extraites). Le parallélogramme de la section 5 n'est donc pas décrit.
- La découpe en sections suppose des titres numérotés (`4.`, `4.1`). Un cours
  sans numérotation produit une seule section « Overview ».
- La transcription vision a un coût : elle est faite **une fois** à l'ingestion,
  pas à chaque question.
