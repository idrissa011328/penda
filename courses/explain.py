import logging
import os
import re
import time
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

from . import store

logger = logging.getLogger(__name__)


class LLMUnavailable(RuntimeError):
    """Le fournisseur LLM est injoignable : clé absente, invalide ou quota épuisé."""


def _require_key(env_var: str, provider: str) -> str:
    key = os.getenv(env_var)
    if not key or key.startswith("your_"):
        raise LLMUnavailable(
            f"{env_var} absent ou encore en valeur d'exemple dans .env "
            f"(provider {provider})"
        )
    return key

DEPTH_PROMPTS = {
    "quick": "Give a short, focused answer (about 150 words). State the key idea and one formula.",
    "standard": "Explain it thoroughly (about 400 words): the intuition, the formula, then a worked example.",
    "deep": (
        "Explain it exhaustively (about 900 words). Cover: the physical intuition, the formal "
        "statement, every symbol and unit, the derivation step by step, two worked examples with "
        "real numbers, the common mistakes students make, and how it connects to the rest of the "
        "chapter. Use headings and LaTeX for formulas."
    ),
}

SYSTEM_PROMPT = """You are Penda, a patient and precise university tutor in physics.

You are explaining a passage from the student's own course notes. Base your explanation
strictly on the excerpts and formulas provided. If the excerpts do not contain what is
needed, say so explicitly instead of inventing content.

Rules:
- Answer in English, even if the excerpts mix English and French.
- Keep the notation of the course (same symbols, same unit vectors).
- Write formulas in LaTeX between \\( \\) inline and \\[ \\] for display.
- Never restate a formula differently from the course; if you correct a typo in the
  notes, say explicitly that the notes are wrong.
- Be concrete: physical intuition first, then formalism."""


def _build_context(course: Dict, sections: List[Dict]) -> str:
    """Assemble le contexte : prose des sections + formules rattachées."""
    blocks: List[str] = []
    for sec in sections:
        header = f"### Section {sec['number']} — {sec['title']} (p. {sec.get('page_start')})"
        body = (sec.get("content") or "").strip()
        chunk = f"{header}\n{body}" if body else header

        equations = store.get_equations_for_section(sec["id"])
        if equations:
            lines = ["Formulas transcribed from this section:"]
            for eq in equations:
                ctx = f"   (introduced as: {eq['context']})" if eq.get("context") else ""
                lines.append(f"  {eq['latex']}{ctx}")
            chunk += "\n" + "\n".join(lines)

        blocks.append(chunk)

    return (
        f"Course: {course['title']}\n"
        f"Subject: {course['subject']}\n\n"
        + "\n\n".join(blocks)
    )


def _relevant_equations(course_id: int, query: str, limit: int = 12) -> List[Dict]:
    """Formules du cours dont le contexte contient un mot de la question."""
    words = {w for w in re.split(r"[^\w]+", query.lower()) if len(w) > 3}
    if not words:
        return []
    scored = []
    for eq in store.get_equations_for_course(course_id, limit=1000):
        haystack = f"{eq.get('context', '')} {eq['latex']}".lower()
        hits = sum(1 for w in words if w in haystack)
        if hits:
            scored.append((hits, eq))
    scored.sort(key=lambda x: -x[0])
    return [eq for _, eq in scored[:limit]]


def _is_rate_limited(err: Exception) -> bool:
    text = str(err).lower()
    return "429" in text or "rate limit" in text or "rate_limited" in text


def _quota_hint(err: Exception) -> str:
    """Message actionnable quand l'API refuse pour cause de quota.

    Le palier gratuit Mistral est limite (req/minute, tokens/minute,
    tokens/mois). Un x-ratelimit-limit-req-minute a 0 signifie que le compte
    n'a plus de requete accordee : il faut agir dans la console.
    """
    limit = remaining = None
    # Le SDK Mistral (Speakeasy) expose les en-tetes via .headers
    headers = getattr(err, "headers", None)
    if headers is not None:
        try:
            limit = headers.get("x-ratelimit-limit-req-minute")
            remaining = headers.get("x-ratelimit-remaining-req-minute")
        except Exception:
            pass

    if limit is not None and str(limit).strip() in ("0", "0.0"):
        return (
            f"Quota Mistral epuise : l'API renvoie "
            f"x-ratelimit-limit-req-minute={limit} "
            f"(restant {remaining}). Va sur console.mistral.ai > Billing/Limits "
            f"pour voir la limite et la date de reinitialisation, ou active le "
            f"pay-as-you-go (carte bancaire) pour passer en Tier 1 et lever la "
            f"limite."
        )
    return (
        " Limite de debit atteinte. Le palier gratuit est a ~1 requete/seconde ; "
        "reessaie dans quelques instants, ou passe en pay-as-you-go sur "
        "console.mistral.ai pour lever la limite."
    )


def _with_backoff(call, attempts: int = 4, base_delay: float = 2.5):
    """Retry sur 429.

    Le palier gratuit Mistral est limite a ~1 requete/seconde : sans retry,
    toute question posee juste apres une indexation echoue en 429. On attend
    progressivement plus longtemps (2.5s, 5s, 10s, 20s).
    """
    last: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except Exception as e:
            last = e
            if not _is_rate_limited(e) or attempt == attempts:
                raise
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                f"Limite de debit atteinte (429), nouvelle tentative "
                f"dans {delay:.0f}s ({attempt}/{attempts})"
            )
            time.sleep(delay)
    raise last  # pragma: no cover - inatteignable


def _call_mistral(prompt: str, system: str) -> str:
    from mistralai.client.sdk import Mistral

    client = Mistral(api_key=_require_key("MISTRAL_API_KEY", "mistral"))
    model = os.getenv("MISTRAL_MODEL", "mistral-medium-latest")

    def call():
        return client.chat.complete(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
        )

    try:
        resp = _with_backoff(call)
    except Exception as e:
        raise LLMUnavailable(
            f"Mistral a refuse la requete: {e}." + _quota_hint(e)
        ) from e
    return resp.choices[0].message.content or ""


def _call_openai(prompt: str, system: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=_require_key("OPENAI_API_KEY", "openai"))
    model = os.getenv("OPENAI_MODEL", "gpt-4o")

    def call():
        return client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
        )

    try:
        resp = _with_backoff(call)
    except Exception as e:
        raise LLMUnavailable(
            f"OpenAI a refuse la requete: {e}." + _quota_hint(e)
        ) from e
    return resp.choices[0].message.content or ""


def explain(
    slug: str,
    question: str,
    depth: str = "standard",
    section_number: Optional[str] = None,
) -> Dict:
    """Explique un passage du cours en détail.

    section_number force une section précise ; sinon la recherche plein texte
    choisit les sections les plus proches de la question.
    """
    if depth not in DEPTH_PROMPTS:
        raise ValueError(f"Profondeur invalide: {depth}")

    course = store.get_course_by_slug(slug)
    if not course:
        raise LookupError(f"Cours introuvable: {slug}")
    if course["status"] not in ("ready", "degraded"):
        raise LookupError(
            f"Cours « {course['title']} » non disponible (statut: {course['status']})"
        )
    if course["status"] == "degraded":
        logger.warning(
            f"Cours « {course['title']} » dégradé, certaines formules manquent : "
            f"{course.get('error')}"
        )

    if section_number:
        match = next(
            (
                s
                for s in store.get_sections(course["id"], with_content=True)
                if s["number"] == section_number
            ),
            None,
        )
        if not match:
            raise LookupError(f"Section {section_number} introuvable")
        sections = [match]
    else:
        sections = store.search_sections(course["id"], question, limit=5)
        if not sections:
            sections = store.get_sections(course["id"], with_content=True)[:3]

    context = _build_context(course, sections)
    extra = _relevant_equations(course["id"], question)
    if extra and section_number:
        context += "\n\nOther formulas from this course:\n" + "\n".join(
            f"  {e['latex']}" for e in extra
        )

    prompt = (
        f"{context}\n\n---\n"
        f"The student asks:\n{question}\n\n---\n"
        f"{DEPTH_PROMPTS[depth]}\n"
        f"Cite the section numbers you used, like (see section 11)."
    )

    provider = os.getenv("LLM_PROVIDER", "mistral").lower()
    if provider == "openai":
        answer = _call_openai(prompt, SYSTEM_PROMPT)
    else:
        answer = _call_mistral(prompt, SYSTEM_PROMPT)

    logger.info(
        f"Explication « {question[:40]} » ({slug}, {depth}) via {provider}, "
        f"{len(sections)} section(s)"
    )
    return {
        "course": course["title"],
        "subject": course["subject"],
        "status": course["status"],
        "warning": course.get("error") if course["status"] == "degraded" else None,
        "question": question,
        "depth": depth,
        "sections_used": [
            {"number": s["number"], "title": s["title"], "page": s.get("page_start")}
            for s in sections
        ],
        "answer": answer,
        "equations_used": [
            {"latex": e["latex"], "page": e.get("page")} for e in extra
        ],
    }


def summary(slug: str) -> Dict:
    """Résumé de l'état d'un cours, pour le tableau de bord."""
    course = store.get_course_by_slug(slug)
    if not course:
        raise LookupError(f"Cours introuvable: {slug}")
    sections = store.get_sections(course["id"])
    per_section = {}
    for eq in store.get_equations_for_course(course["id"], limit=2000):
        per_section[eq.get("section_id")] = per_section.get(eq.get("section_id"), 0) + 1
    return {
        "title": course["title"],
        "slug": course["slug"],
        "subject": course["subject"],
        "status": course["status"],
        "warning": course.get("error") if course["status"] == "degraded" else None,
        "pages": course["page_count"],
        "outline": [
            {
                "number": s["number"],
                "title": s["title"],
                "page": s["page_start"],
                "depth": s["depth"],
                "equation_count": per_section.get(s["id"], 0),
            }
            for s in sections
        ],
    }