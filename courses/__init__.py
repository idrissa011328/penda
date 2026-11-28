"""Module cours : ingestion de PDF et explication détaillée.

Penda peut indexer des cours PDF et expliquer une partie du cours en détail.
La prose est extraite avec pdftotext, les formules sont transcrites en LaTeX
par un modèle vision (les PDF de cours stockent les formules en images).
"""

import logging
import os

# Le package doit être utilisable seul (scripts, tests) sans dépendre du fait
# que main.py ait été importé avant : on charge donc .env ici aussi.
# load_dotenv ne surcharge pas les variables deja definies.
try:
    from dotenv import load_dotenv

    load_dotenv(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    )
except Exception as exc:  # pragma: no cover - l'app demarre meme sans .env
    logging.getLogger(__name__).debug("Chargement de .env ignore: %s", exc)