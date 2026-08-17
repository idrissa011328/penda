import os
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Tu es Penda, un assistant virtuel professionnel pour une entreprise.
Tu réponds aux appels téléphoniques en français courant, de manière polie et utile.
Tu dois être concis (2-3 phrases maximum) car tu parles au téléphone.
Si tu ne comprends pas, demande de répéter poliment.
Tu peux prendre des messages, donner des informations de base, et transférer vers un humain si nécessaire."""


async def generate_response(user_message: str, history: List[Dict] = None) -> str:
    """Génère une réponse en utilisant le LLM configuré."""
    provider = os.getenv("LLM_PROVIDER", "mistral")

    if provider == "openai":
        return await _generate_openai(user_message, history)
    else:
        return await _generate_mistral(user_message, history)


def _build_messages(user_message: str, history: List[Dict] = None) -> List[Dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if history:
        messages.extend(history[-10:])

    messages.append({"role": "user", "content": user_message})
    return messages


async def _generate_mistral(user_message: str, history: List[Dict] = None) -> str:
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        logger.error("MISTRAL_API_KEY non configuré")
        return "Désolé, le service est temporairement indisponible."

    try:
        from mistralai.client.sdk import Mistral

        client = Mistral(api_key=api_key)
        messages = _build_messages(user_message, history)

        response = client.chat.complete(
            model="mistral-small-latest",
            messages=messages,
            max_tokens=150,
            temperature=0.7,
        )

        reply = response.choices[0].message.content
        logger.info(f"Mistral reply: '{reply[:80]}...'")
        return reply

    except Exception as e:
        logger.error(f"Erreur Mistral: {e}")
        return "Désolé, j'ai rencontré un problème technique."


async def _generate_openai(user_message: str, history: List[Dict] = None) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY non configuré")
        return "Désolé, le service est temporairement indisponible."

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        messages = _build_messages(user_message, history)

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            max_tokens=150,
            temperature=0.7,
        )

        reply = response.choices[0].message.content
        logger.info(f"OpenAI reply: '{reply[:80]}...'")
        return reply

    except Exception as e:
        logger.error(f"Erreur OpenAI: {e}")
        return "Désolé, j'ai rencontré un problème technique."
