"""Narration audio d'un cours entier, sans poser de question.

Deux modes de rédaction du script :

- ``direct`` : reconstruit le texte depuis l'index. Aucun appel LLM, donc
  aucun quota consommé et réponse immédiate.
- ``ai``      : fait reformuler chaque section par le modèle, en regroupant
  les sections courtes pour tenir sous la limite de tokens. Plus naturel,
  mais consomme le quota Mistral.

Dans les deux cas la narration est en anglais, puisque c'est la langue du
tuteur. Le rendu audio est produit ensuite par Edge TTS, gratuit.
"""

import logging
import os
import re
from typing import Dict, List, Optional

from . import store
from .explain import DEPTH_PROMPTS, LLMUnavailable, _call_mistral, _call_openai

logger = logging.getLogger(__name__)

# Au-dela, Edge TTS echoue ou tronque : on rend chaque section separement.
EDGE_TTS_LIMIT = 3500

# Chaque groupe de sections doit rester sous ce nombre de caracteres pour que
# la reformulation tienne dans la fenetre du modele.
GROUP_CHARS = 9000

MAX_SECTIONS = 120

SYMBOL_NAMES = {
    r"\arcsin": " arcsine ",
    r"\arccos": " arccosine ",
    r"\arctan": " arctangent ",
    r"\sinh": " hyperbolic sine ",
    r"\cosh": " hyperbolic cosine ",
    r"\tanh": " hyperbolic tangent ",
    r"\cdot": " times ",
    r"\times": " times ",
    r"\div": " divided by ",
    r"\pm": " plus or minus ",
    r"\mp": " minus or plus ",
    r"\approx": " is approximately ",
    r"\neq": " is not equal to ",
    r"\ne": " is not equal to ",
    r"\equiv": " is identical to ",
    r"\leq": " is less than or equal to ",
    r"\le": " is less than or equal to ",
    r"\geq": " is greater than or equal to ",
    r"\ge": " is greater than or equal to ",
    r"\to": " tends to ",
    r"\infty": " infinity ",
    r"\vec": " vector ",
    r"\hat": " hat ",
    r"\bar": " bar ",
    r"\tilde": " tilde ",
    r"\dot": " dot ",
    r"\sum": " the sum ",
    r"\prod": " the product ",
    r"\int": " the integral ",
    r"\lim": " the limit ",
    r"\sin": " sine ",
    r"\cos": " cosine ",
    r"\tan": " tangent ",
    r"\log": " log ",
    r"\ln": " natural log ",
    r"\lg": " log base ten ",
    r"\exp": " exponential of ",
    r"\det": " the determinant of ",
    r"\dim": " the dimension of ",
    r"\quad": " , ",
    r"\qquad": " , ",
    r"\,": " , ",
    r"\;": " , ",
    r"\!": " ",
    r"\=": " equals ",
}

SYMBOL_ORDER = sorted(
    SYMBOL_NAMES.items(), key=lambda kv: len(kv[0]), reverse=True
)

RELATIONS = [
    (r"\approx", " is approximately "),
    (r"\neq", " is not equal to "),
    (r"\ne", " is not equal to "),
    (r"\equiv", " is identical to "),
    (r"\leq", " is less than or equal to "),
    (r"\geq", " is greater than or equal to "),
    (r"\le", " is less than or equal to "),
    (r"\ge", " is greater than or equal to "),
]

GREEK = {
    "alpha": " alpha ",
    "beta": " beta ",
    "gamma": " gamma ",
    "delta": " delta ",
    "epsilon": " epsilon ",
    "varepsilon": " epsilon ",
    "zeta": " zeta ",
    "eta": " eta ",
    "theta": " theta ",
    "vartheta": " theta ",
    "iota": " iota ",
    "kappa": " kappa ",
    "lambda": " lambda ",
    "mu": " mu ",
    "nu": " nu ",
    "xi": " xi ",
    "pi": " pi ",
    "rho": " rho ",
    "sigma": " sigma ",
    "tau": " tau ",
    "upsilon": " upsilon ",
    "phi": " phi ",
    "varphi": " phi ",
    "chi": " chi ",
    "psi": " psi ",
    "omega": " omega ",
}

GREEK_ORDER = sorted(GREEK, key=len, reverse=True)

SPOKEN_NUMBERS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
    ".": " point ",
}

INTRO = "Here is the full lesson, {title}. Let's go."
OUTRO = "This is the end of the lesson. Keep practising."


def _read_group(text: str, i: int):
    """Lit un groupe {...} equilibre. i pointe sur l'accolade ouvrante.

    Retourne (contenu, index juste apres l'accolade fermante). Indispensable
    car \\frac{d\\vec{v}}{dt} imbrique des accolades.
    """
    depth = 0
    start = i + 1
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[start:j], j + 1
    return text[start:], len(text)


def _skip_spaces(text: str, i: int) -> int:
    while i < len(text) and text[i] == " ":
        i += 1
    return i


def _read_operand(text: str, i: int):
    """Lit l'argument d'une commande : {...} equilibre ou un caractere."""
    i = _skip_spaces(text, i)
    if i >= len(text):
        return "", i
    if text[i] == "{":
        return _read_group(text, i)
    return text[i], i + 1


def _next_is_operand(text: str, i: int) -> bool:
    j = _skip_spaces(text, i)
    return j < len(text) and text[j] in "{_"


def _read_bound(text: str, i: int):
    """Lit une borne _{...} ou ^{...} eventuellement precedee d'espaces."""
    j = _skip_spaces(text, i)
    if j < len(text) and text[j] in "_^":
        return _read_operand(text, j + 1)
    return "", i


def _rewrite_big_ops(text: str) -> str:
    """Traite \\sum_{i=1}^{n} et \\int_a^b avant les regles generiques, sans
    quoi la borne haute serait lue comme une puissance."""
    out = text
    for cmd, opener, closer in (
        (r"\sum", " the sum from ", " to "),
        (r"\prod", " the product from ", " to "),
        (r"\int", " the integral from ", " to "),
    ):
        idx = 0
        while True:
            k = out.find(cmd, idx)
            if k == -1:
                break
            j = k + len(cmd)
            low, j = _read_bound(out, j)
            high, j = _read_bound(out, j)
            out = out[:k] + f"{opener}{low}{closer}{high} " + out[j:]
            idx = k + 1
    return out


def _rewrite_lims(text: str) -> str:
    out = text
    idx = 0
    while True:
        k = out.find(r"\lim", idx)
        if k == -1:
            break
        j = k + 4
        low = ""
        if _next_is_operand(out, j) and out[j] == "_":
            low, j = _read_operand(out, j + 1)
        out = out[:k] + f" the limit as {low} " + out[j:]
        idx = k + 1
    return out


def _rewrite_frac(text: str) -> str:
    out = text.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    idx = 0
    while True:
        k = out.find(r"\frac", idx)
        if k == -1:
            break
        num, j = _read_operand(out, k + 5)
        den, j = _read_operand(out, j)
        out = out[:k] + f" {num} divided by {den} " + out[j:]
        idx = k + 1
    return out


def _rewrite_sqrt(text: str) -> str:
    out = text.replace(r"\sqrt", " \x00SQRT\x00 ")
    idx = 0
    while True:
        k = out.find("\x00SQRT\x00", idx)
        if k == -1:
            break
        j = k + 6  # longueur du marqueur \x00SQRT\x00
        degree = ""
        j = _skip_spaces(out, j)
        if j < len(out) and out[j] == "[":
            close = out.find("]", j)
            degree = out[j + 1: close if close != -1 else len(out)].strip()
            j = (close + 1) if close != -1 else len(out)
        radicand, j = _read_operand(out, j)
        spoken_degree = {"2": "square", "3": "cube", "4": "fourth"}.get(
            degree, degree
        )
        word = (
            f" the {spoken_degree} root of " if spoken_degree
            else " the square root of "
        )
        out = out[:k] + word + radicand + " " + out[j:]
        idx = k + 1
    return out


def _rewrite_scripts(text: str) -> str:
    """Traite ^{...} et _{...} avec accolades imbriquees."""
    out = text
    for marker, word in (("^", " to the power of "), ("_", " sub ")):
        idx = 0
        while True:
            k = out.find(marker, idx)
            if k == -1 or k + 1 >= len(out):
                break
            nxt = out[k + 1]
            if nxt == "_" and marker == "^":
                idx = k + 1  # un indice n'est pas une puissance
                continue
            if nxt == "{":
                arg, j = _read_operand(out, k + 1)
            elif nxt.isalnum():
                # x^2 et v_x : l'argument tient dans un seul caractere
                arg, j = nxt, k + 2
            else:
                idx = k + 1
                continue
            if not arg.strip():
                idx = k + 1
                continue
            out = out[:k] + word + arg + " " + out[j:]
            idx = k + 1
    return out


def latex_to_speech(latex: str) -> str:
    """Transforme une formule LaTeX en anglais oral.

    Edge TTS lit des caracteres, pas du LaTeX : sans cette conversion il
    prononcerait « backslash sqrt » lettre par lettre.
    """
    if not latex:
        return ""

    # tan^{-1} se dit « arc tangente », pas « tangente puissance -1 ».
    pre = re.sub(
        r"\\(sin|cos|tan|sec|csc|cot)\s*\^\s*\{?\s*-\s*1\s*\}?",
        lambda m: {"sin": " arcsine ", "cos": " arccosine ",
                   "tan": " arctangent ", "sec": " arcsecant ",
                   "csc": " arccosecant ", "cot": " arccotangent "}[m.group(1)],
        str(latex).strip(),
    )

    out = pre
    out = re.sub(r"\\begin\{[a-z*]+\}|\\end\{[a-z*]+\}", " ", out)
    out = re.sub(
        r"\\(?:left|right|displaystyle|limits|mathrm|mathbf|text|operatorname)\b",
        " ",
        out,
    )

    out = _rewrite_lims(out)
    out = _rewrite_big_ops(out)
    out = _rewrite_frac(out)
    out = _rewrite_sqrt(out)
    out = _rewrite_scripts(out)

    for sym, name in SYMBOL_ORDER:
        out = out.replace(sym, name)

    # Relations : on ecarte les formes deja traduites ci-dessus.
    for sym, name in RELATIONS:
        out = out.replace(sym, name)

    for name in GREEK_ORDER:
        out = re.sub(r"\\" + re.escape(name) + r"(?![A-Za-z])", GREEK[name], out)

    out = out.replace("{", " ").replace("}", " ")

    # Modules : |v| se dit « the magnitude of ».
    for _ in range(3):
        new = re.sub(r"\|([^|]{1,40})\|", r" the magnitude of \1 ", out)
        if new == out:
            break
        out = new
    out = out.replace("|", " ")

    out = out.replace("=", " equals ").replace("<", " is less than ")
    out = out.replace(">", " is greater than ")

    # Filet de securite : plus aucun backslash ne doit subsister.
    out = re.sub(r"\\([A-Za-z]+)", r" \1 ", out)
    out = out.replace("\\", " ")

    out = re.sub(r"\s+", " ", out).strip()

    # Nombres isoles : « x = 2 » doit devenir « x equals two ».
    def digits(m):
        return " " + " ".join(SPOKEN_NUMBERS.get(c, c) for c in m.group(0)) + " "

    out = re.sub(r"\d+(?:\.\d+)?", digits, out)
    out = re.sub(r"\s+", " ", out).strip()
    return out


def _sentences(text: str) -> List[str]:
    """Decoupe un texte en phrases prononables."""
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(])", text)
    return [p.strip() for p in parts if len(p.strip()) > 3]


def _clean_prose(text: str) -> str:
    """Enleve les artefacts de pdftote : pages, titres orphelins, numeros."""
    text = re.sub(r"\n?\s*Page\s+\d+(\s+of\s+\d+)?\s*", " ", text or "")
    text = re.sub(r"\n{2,}", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _speakable(text: str, limit: int = EDGE_TTS_LIMIT) -> str:
    """Reduit un texte a une longueur que la TTS accepte, phrase entiere."""
    text = _clean_prose(text)
    if len(text) <= limit:
        return text
    kept = []
    total = 0
    for sentence in _sentences(text):
        if total + len(sentence) + 1 > limit:
            break
        kept.append(sentence)
        total += len(sentence) + 1
    if not kept:
        return text[:limit].rsplit(" ", 1)[0]
    return " ".join(kept)


def _section_body(section: Dict, equations: List[Dict]) -> str:
    """Redige le texte oral d'une section, sans le LLM."""
    parts: List[str] = []

    if section.get("title"):
        parts.append(f"This section is about {section['title'].strip().rstrip('.')}.")

    body = _clean_prose(section.get("content") or "")
    sentences = _sentences(body)
    # On garde les phrases qui portent l'explication, on jette les blocs
    # de bibliographie et les listes de references.
    kept = [s for s in sentences if len(s) > 40][:6]
    if kept:
        parts.append(" ".join(kept))
    else:
        fallback = " ".join(sentences[:3])
        if fallback:
            parts.append(fallback)

    spoken = []
    for eq in equations[:4]:
        formula = latex_to_speech(eq.get("latex", ""))
        if formula:
            spoken.append(f"The formula is: {formula}.")
    if spoken:
        parts.append(" ".join(spoken))

    return _speakable(" ".join(p for p in parts if p))


def _group(sections: List[Dict]) -> List[List[Dict]]:
    """Regroupe les sections courtes pour limiter le nombre d'appels LLM."""
    groups: List[List[Dict]] = []
    current: List[Dict] = []
    size = 0
    for sec in sections:
        length = len(sec.get("content") or "")
        if current and size + length > GROUP_CHARS:
            groups.append(current)
            current, size = [], 0
        current.append(sec)
        size += length
    if current:
        groups.append(current)
    return groups


def _ai_group(sections: List[Dict], title: str, depth: str) -> Optional[str]:
    """Fait reformuler un groupe de sections par le modele."""
    blocks = []
    for sec in sections:
        content = _clean_prose(sec.get("content") or "")[:2500]
        blocks.append(f"Section {sec['number']} - {sec['title']}\n{content}")
    if not "".join(blocks).strip():
        return None

    prompt = (
        f"Course: {title}\n\n"
        + "\n\n".join(blocks)
        + "\n\n---\n"
        "Turn the lesson above into a spoken English narration for a student "
        "listening on headphones. Rules: no markdown, no headings, no bullet "
        "points, no LaTeX, no references or citations, no \"as shown in the "
        "text\". Explain the ideas in plain English as if teaching a friend, "
        "keep the section order, and keep it under 900 words."
    )
    prompt += "\n\n" + DEPTH_PROMPTS.get(depth, "")

    provider = os.getenv("LLM_PROVIDER", "mistral").lower()
    if provider == "openai":
        return _call_openai(prompt, "You are a teacher narrating a lesson aloud.")
    return _call_mistral(prompt, "You are a teacher narrating a lesson aloud.")


def lesson_script(
    slug: str,
    mode: str = "direct",
    depth: str = "standard",
    section_number: Optional[str] = None,
) -> Dict:
    """Construit le script audio d'une lecon, section par section.

    ``mode='direct'`` n'appelle aucun modele. ``mode='ai'`` en appelle un par
    groupe de sections ; si le quota est epuise on bascule automatiquement sur
    la version directe plutot que d'echouer.
    """
    if mode not in ("direct", "ai"):
        raise ValueError(f"Mode invalide: {mode}")
    if depth not in DEPTH_PROMPTS:
        raise ValueError(f"Profondeur invalide: {depth}")

    course = store.get_course_by_slug(slug)
    if not course:
        raise LookupError(f"Cours introuvable: {slug}")
    if course["status"] not in ("ready", "degraded"):
        raise LookupError(
            f"Cours « {course['title']} » non disponible (statut: {course['status']})"
        )

    sections = store.get_sections(course["id"], with_content=True)
    if section_number:
        sections = [s for s in sections if s["number"] == section_number]
        if not sections:
            raise LookupError(f"Section {section_number} introuvable")
    if len(sections) > MAX_SECTIONS:
        logger.warning(
            "Lecon tronquee a %d sections pour la narration", MAX_SECTIONS
        )
        sections = sections[:MAX_SECTIONS]

    fallback_used = False
    narration: Dict[str, str] = {}

    if mode == "ai":
        for group in _group(sections):
            numbers = [s["number"] for s in group]
            try:
                text = _ai_group(group, course["title"], depth)
                if text:
                    for number in numbers:
                        narration[number] = text
                    continue
            except LLMUnavailable as e:
                logger.warning("Narration IA indisponible, repli direct: %s", e)
            except Exception as e:
                logger.warning("Groupe %s échoué, repli direct: %s", numbers, e)
            break  # quota epuise : on ne retente pas

        if len(narration) != len(sections):
            fallback_used = True
            narration = {}

    chunks: List[Dict] = []
    used_mode = mode
    for sec in sections:
        if narration:
            body = _speakable(narration.get(sec["number"], ""))
        else:
            body = _section_body(
                sec, store.get_equations_for_section(sec["id"])
            )
        if not body:
            continue
        chunks.append(
            {
                "number": sec["number"],
                "title": sec["title"],
                "page": sec.get("page_start"),
                "text": f"Section {sec['number']}. {body}",
            }
        )

    if mode == "ai" and not narration:
        used_mode = "direct"

    intro = INTRO.format(title=course["title"])
    chunks.insert(
        0,
        {"number": "", "title": course["title"], "page": None, "text": intro},
    )
    chunks.append({"number": "", "title": "", "page": None, "text": OUTRO})

    total_chars = sum(len(c["text"]) for c in chunks)
    logger.info(
        "Script « %s » (%s) : %d blocs, %d caracteres, repli=%s",
        course["title"], used_mode, len(chunks), total_chars, fallback_used,
    )
    return {
        "course": course["title"],
        "slug": slug,
        "mode": used_mode,
        "requested_mode": mode,
        "fallback": fallback_used,
        "status": course["status"],
        "chunk_count": len(chunks),
        "total_chars": total_chars,
        "chunks": chunks,
    }