import base64
import json
import logging
import mimetypes
import os
from typing import List, Optional

logger = logging.getLogger(__name__)

# Note: pixtral-12b-2409 a ete retire par Mistral le 31/12/2025.
# Ministral 3 14B est le successeur officiel (multimodal, 10 images/prompt).
MATH_MODEL_MISTRAL = os.getenv("MATH_MODEL_MISTRAL", "ministral-14b-2512")
MATH_MODEL_OPENAI = os.getenv("MATH_MODEL_OPENAI", "gpt-4o")

PROMPT = """You are transcribing the mathematical formulas from images cropped from a physics course page.

Return ONLY a JSON array. Each element must be an object with exactly two keys:
  "latex": the formula in LaTeX, using \\frac, \\sqrt, ^{}, _{}, \\vec, \\cdot, \\times, \\hat as needed
  "context": the caption or figure label attached to the image, copied verbatim (max 200 chars), or "" if none

Rules:
- One entry per displayed formula, in reading order. The images are given in that order.
- Use \\[ ... \\] only if the formula is multi-line; otherwise bare LaTeX.
- Do not invent formulas. If an image contains no formula (a photograph, a logo, a blank
  separator), return an empty string for that image's latex and skip the entry.
- Do not include page numbers, headers or footers.
- If no image contains a displayed formula, return [].

Return the JSON array and nothing else."""

MAX_IMAGES_PER_REQUEST = 8


def _chunks(items: List[str], size: int) -> List[List[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _encode_image(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def _data_url(path: str) -> str:
    mime = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{mime};base64,{_encode_image(path)}"


def _parse_response(text: str) -> List[dict]:
    """Extrait le tableau JSON d'une réponse, même enchâssée dans du texte."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.lower().startswith("json"):
            text = text[4:]
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1:
        return []
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        logger.warning(f"JSON invalide du modèle vision: {e}")
        return []
    if not isinstance(data, list):
        return []
    return [d for d in data if isinstance(d, dict) and d.get("latex")]


def _mistral_model_candidates() -> List[str]:
    """Alias connus pour le modèle vision. L'ID canonique a changé avec le
    retrait de pixtral-12b-2409 (31/12/2025) : le premier qui répond gagne."""
    configured = os.getenv("MATH_MODEL_MISTRAL", "").strip()
    candidates = [configured] if configured else []
    for name in (
        MATH_MODEL_MISTRAL,
        "ministral-3-14b",
        "ministral-3-14b-latest",
        "mistral-medium-latest",
        "mistral-small-latest",
    ):
        if name and name not in candidates:
            candidates.append(name)
    return candidates


def _is_unknown_model(err: Exception) -> bool:
    text = str(err).lower()
    return "model_not_found" in text or "not found" in text or "unknown model" in text


def transcribe_images_mistral(image_paths: List[str]) -> List[dict]:
    """Transcrit les formules avec un modèle vision Mistral (multimodal)."""
    from mistralai.client.sdk import Mistral

    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise RuntimeError("MISTRAL_API_KEY absent pour la transcription vision")

    client = Mistral(api_key=api_key)
    results: List[dict] = []
    batches = _chunks(image_paths, MAX_IMAGES_PER_REQUEST)

    for n, batch in enumerate(batches, start=1):
        content: List[dict] = [{"type": "text", "text": PROMPT}]
        content += [
            {"type": "image_url", "image_url": _data_url(p)} for p in batch
        ]
        for model in _mistral_model_candidates():
            try:
                resp = client.chat.complete(
                    model=model,
                    messages=[{"role": "user", "content": content}],
                    temperature=0.0,
                )
                parsed = _parse_response(resp.choices[0].message.content or "")
                results.extend(parsed)
                if model != MATH_MODEL_MISTRAL:
                    logger.warning(
                        f"Modèle vision {MATH_MODEL_MISTRAL} indisponible, "
                        f"repli sur {model}. Définit MATH_MODEL_MISTRAL={model} "
                        f"dans .env pour rendre ce choix définitif."
                    )
                logger.info(
                    f"Lot vision {n}/{len(batches)} ({len(batch)} image(s), "
                    f"{model}): {len(parsed)} formule(s)"
                )
                break
            except Exception as e:
                if _is_unknown_model(e):
                    logger.warning(f"Modèle vision '{model}' inconnu")
                    continue
                logger.error(f"Lot vision Mistral {n} ({model}) a échoué: {e}")
                break

    return results


def transcribe_images_openai(image_paths: List[str]) -> List[dict]:
    """Transcrit les formules avec OpenAI GPT-4o (vision)."""
    from openai import OpenAI

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY absent pour la transcription vision")

    client = OpenAI(api_key=api_key)
    results: List[dict] = []
    batches = _chunks(image_paths, MAX_IMAGES_PER_REQUEST)

    for n, batch in enumerate(batches, start=1):
        content: List[dict] = [{"type": "text", "text": PROMPT}]
        content += [
            {"type": "image_url", "image_url": {"url": _data_url(p)}}
            for p in batch
        ]
        try:
            resp = client.chat.completions.create(
                model=MATH_MODEL_OPENAI,
                messages=[{"role": "user", "content": content}],
                temperature=0.0,
            )
            parsed = _parse_response(resp.choices[0].message.content or "")
            results.extend(parsed)
            logger.info(
                f"Lot vision {n}/{len(batches)} ({len(batch)} image(s)): "
                f"{len(parsed)} formule(s)"
            )
        except Exception as e:
            logger.error(f"Lot vision OpenAI {n} a échoué: {e}")

    return results


def transcribe_images(image_paths: List[str], provider: Optional[str] = None) -> List[dict]:
    """Dispatch vers le provider vision configuré.

    provider = None → VISION_PROVIDER, sinon LLM_PROVIDER, sinon Mistral.
    """
    provider = (
        provider
        or os.getenv("VISION_PROVIDER")
        or os.getenv("LLM_PROVIDER", "mistral")
    ).lower()
    if provider == "openai":
        return transcribe_images_openai(image_paths)
    if provider == "mistral":
        return transcribe_images_mistral(image_paths)
    raise RuntimeError(f"Provider vision non supporté: {provider}")