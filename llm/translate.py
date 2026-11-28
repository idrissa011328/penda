import os
import time
import logging
from typing import Tuple

logger = logging.getLogger(__name__)

LANG_NAMES = {
    "fr": "French",
    "en": "English",
}


async def translate(text: str, source: str, target: str) -> str:
    """Traduit un mot ou une courte phrase. Renvoie '' en cas d'échec."""
    text = (text or "").strip()
    if not text:
        return ""

    source_name = LANG_NAMES.get(source, source)
    target_name = LANG_NAMES.get(target, target)

    prompt = (
        f"Translate this {source_name} word or short phrase to {target_name} "
        f"for a language learner.\n"
        f"Reply with exactly two lines and NO markdown (no ** , no * , no _ , no quotes):\n"
        f"line 1: the translation only\n"
        f"line 2: the pronunciation in /slashes/ if it is a word, otherwise a short example sentence\n\n"
        f"Text: {text}"
    )

    # Mistral en premier (rapide, gratuit)
    api_key = os.getenv("MISTRAL_API_KEY")
    if api_key:
        try:
            from mistralai.client.sdk import Mistral

            client = Mistral(api_key=api_key)
            for model in ("mistral-tiny", "mistral-small-latest"):
                for attempt in range(2):
                    try:
                        response = client.chat.complete(
                            model=model,
                            messages=[{"role": "system", "content": "You are a precise, concise translator."}, {"role": "user", "content": prompt}],
                            max_tokens=120,
                            temperature=0.2,
                        )
                        result = response.choices[0].message.content.strip()
                        if result:
                            logger.info(f"translate {source}->{target} via {model}: '{text[:30]}' -> '{result[:40]}'")
                            return result
                        break
                    except Exception as e:
                        logger.warning(f"translate {model} (essai {attempt + 1}/2) failed: {str(e)[:100]}")
                        if attempt == 0:
                            time.sleep(1.5)
        except Exception as e:
            logger.error(f"translate error: {e}")

    # Repli gratuit sans clé (MyMemory) — Mistral est parfois en rate-limit
    try:
        import httpx

        resp = httpx.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text, "langpair": f"{source}|{target}"},
            timeout=8,
        )
        if resp.status_code == 200:
            translated = ((resp.json().get("responseData") or {}).get("translatedText") or "").strip()
            translated = translated.strip("\"'«»").strip()
            # MyMemory renvoie souvent une majuscule sur les mots simples
            if translated and text[:1].islower() and translated[:1].isupper():
                translated = translated[0].lower() + translated[1:]
            if translated and translated.lower() != text.lower():
                logger.info(f"translate {source}->{target} via mymemory: -> '{translated[:40]}'")
                return translated
    except Exception as e:
        logger.error(f"translate mymemory error: {e}")

    # Repli OpenAI si disponible
    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=openai_key)
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "system", "content": "You are a precise, concise translator."}, {"role": "user", "content": prompt}],
                max_tokens=120,
                temperature=0.2,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"translate openai error: {e}")

    return ""