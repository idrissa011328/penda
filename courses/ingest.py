import logging
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import store

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "courses"

FOOTER_RE = re.compile(
    r"^(.*?(?:Serway|Beichner|Jewett|ed\.|chapter\s+\d+).*?)\s+page\s+(\d+)\s*$",
    re.IGNORECASE,
)
SECTION_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+(\S.*)$")

# Un titre commence par une majuscule et jamais par un opérateur : sans cette
# garde, une ligne de calcul qui wrappe (« … = −7.74 + / 12.22 = 4.48 m² ») est
# prise pour une section « 12.22 ».
NOT_A_TITLE = "=+−-×·<>≈±*/^"


def _looks_like_heading(number: str, title: str) -> bool:
    """Un titre de section commence par une majuscule et n'est pas un calcul."""
    title = title.strip()
    if not title or title[0] in NOT_A_TITLE or title[0].isdigit():
        return False
    return title[0].isupper()

# En-tête du programme / title page : tout ce qui précède la première section
PREAMBLE_MARKERS = (
    "complete course",
    "study document",
    "how to read this course",
)


def _require(tool: str):
    path = shutil.which(tool)
    if not path:
        raise RuntimeError(
            f"Outil poppler manquant: {tool}. Installer avec: sudo apt install poppler-utils"
        )
    return path


def page_count(pdf_path: str) -> int:
    """Nombre de pages du PDF."""
    out = subprocess.run(
        [_require("pdfinfo"), pdf_path], capture_output=True, text=True, check=True
    ).stdout
    m = re.search(r"^Pages:\s+(\d+)", out, re.MULTILINE)
    if not m:
        raise RuntimeError("Impossible de lire le nombre de pages")
    return int(m.group(1))


def extract_pages_text(pdf_path: str, n_pages: int) -> Dict[int, str]:
    """Extrait le texte page par page, en conservant les pieds de page.

    Les pieds de page portent le numéro de page, indispensable pour rattacher
    chaque section et chaque formule à sa page réelle.
    """
    _require("pdftotext")
    raw = subprocess.run(
        [shutil.which("pdftotext"), "-layout", pdf_path, "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    pages: Dict[int, str] = {}
    current = 1
    buffer: List[str] = []

    for line in raw.splitlines():
        m = FOOTER_RE.match(line.strip())
        if m:
            pages[current] = "\n".join(buffer).strip()
            current = int(m.group(2))
            buffer = []
            continue
        buffer.append(line)

    pages[current] = "\n".join(buffer).strip()

    # pdftotext numérote par page physique ; on recale si les pieds de page manquent
    if len(pages) < n_pages:
        blocks = raw.split("\f")
        for i, block in enumerate(blocks[:n_pages], start=1):
            if not pages.get(i, "").strip():
                pages[i] = block.strip()
    return pages


def _strip_footer_lines(text: str) -> str:
    """Retire les lignes d'en-tête/pied de page résiduelles."""
    kept = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            kept.append("")
            continue
        if re.match(r"^(vectors?|chapter\s+\d+).{0,90}page\s+\d+$", s, re.IGNORECASE):
            continue
        if re.match(r"^page\s+\d+$", s, re.IGNORECASE):
            continue
        kept.append(line)
    return "\n".join(kept)


def parse_sections(pages: Dict[int, str]) -> List[dict]:
    """Découpe le texte en sections (titres numérotés de type « 4.1 Titre »).

    Les titres peuvent s'étendre sur deux lignes : on rattache la ligne
    suivante si elle est courte et ne commence pas par une puce.
    """
    ordered = sorted(pages.items())
    sections: List[dict] = []
    current: Optional[dict] = None
    preamble: List[str] = []
    seen_first = False

    for page_no, text in ordered:
        lines = _strip_footer_lines(text).splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            m = SECTION_RE.match(line)

            if m and _looks_like_heading(m.group(1), m.group(2)) and not line.strip().startswith(("▪", "▸", "•", "-")):
                number, title = m.group(1), m.group(2).strip()

                # Titre sur deux lignes : si la suivante est courte et
                # commence par une minuscule, elle en est la suite.
                if i + 1 < len(lines):
                    nxt = lines[i + 1].strip()
                    if (
                        nxt
                        and len(nxt) < 70
                        and nxt[0].islower()
                        and not SECTION_RE.match(lines[i + 1])
                        and not nxt.startswith(("▪", "▸", "•", "-", "“", '"'))
                    ):
                        title = f"{title} {nxt}"
                        i += 1

                if current:
                    current["content"] = "\n".join(current["lines"]).strip()
                    current["page_end"] = page_no
                    sections.append(current)

                current = {
                    "number": number,
                    "title": title,
                    "content": "",
                    "page_start": page_no,
                    "page_end": page_no,
                    "depth": number.count(".") + 1,
                    "lines": [],
                }
                seen_first = True
                i += 1
                continue

            if current is not None:
                current["lines"].append(line)
            elif not seen_first:
                preamble.append(line)
            i += 1

    if current:
        current["content"] = "\n".join(current["lines"]).strip()
        sections.append(current)

    if preamble:
        blob = "\n".join(preamble).strip()
        if blob:
            sections.insert(
                0,
                {
                    "number": "0",
                    "title": "Overview",
                    "content": blob,
                    "page_start": min(pages) if pages else 1,
                    "page_end": min(pages) if pages else 1,
                    "depth": 1,
                    "lines": [],
                },
            )

    logger.info(f"{len(sections)} section(s) détectée(s)")
    return [s for s in sections if s["content"] or s["number"] == "0"]


def extract_formula_images(pdf_path: str, out_dir: Path) -> List[Tuple[int, Path]]:
    """Extrait les images de formules du PDF, page par page.

    Chaque formule est stockée comme une bande PNG (avec son masque alpha
    séparé). On ne garde que les bandes à faible densité d'encre : les
    masques alpha sont rejettés à 90 % d'encre.
    """
    _require("pdfimages")
    _require("pdftoppm")
    from PIL import Image

    n_pages = page_count(pdf_path)
    found: List[Tuple[int, Path]] = []
    out_dir.mkdir(parents=True, exist_ok=True)

    for page in range(1, n_pages + 1):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                [
                    shutil.which("pdfimages"),
                    "-f", str(page), "-l", str(page),
                    "-png", pdf_path, str(Path(tmp) / "img"),
                ],
                capture_output=True,
                check=True,
            )

            for png in sorted(Path(tmp).glob("img-*.png")):
                try:
                    with Image.open(png) as im:
                        grey = im.convert("L")
                        w, h = grey.size
                        # Bande de formule typique : fine et large
                        if h > 400 or w < 60:
                            continue
                        hist = grey.histogram()
                        dark = sum(hist[:128])
                        ink = dark / float(w * h)
                        if ink > 0.60:
                            continue  # masque alpha
                        target = out_dir / f"p{page:03d}_{png.stem}.png"
                        grey.save(target)
                        found.append((page, target))
                except Exception as e:
                    logger.warning(f"Image {png.name} illisible: {e}")

    logger.info(f"{len(found)} bande(s) de formule extraite(s)")
    return found


def _section_for_page(sections: List[dict], page: int) -> Optional[dict]:
    for sec in sections:
        if sec["page_start"] <= page <= max(sec["page_end"], sec["page_start"]):
            return sec
    return sections[-1] if sections else None


def ingest_course(
    pdf_path: str,
    title: str,
    subject: str = "general",
    transcribe: bool = True,
    vision_provider: Optional[str] = None,
) -> Dict:
    """Ingère un cours PDF de bout en bout.

    transcribe=False n'ingère que la prose (utile pour un test rapide ou
    sans clé API vision).
    """
    from . import vision

    store.init_courses_db()
    course_id = store.create_course(title, subject, pdf_path)

    try:
        n_pages = page_count(pdf_path)
        pages = extract_pages_text(pdf_path, n_pages)
        sections = parse_sections(pages)
        store.mark_status(course_id, "indexing", None, n_pages)

        work_dir = UPLOAD_DIR / f"{store.slugify(title)}_{uuid.uuid4().hex[:8]}"
        section_ids: Dict[str, int] = {}
        for sec in sections:
            section_ids[sec["number"]] = store.add_section(
                course_id=course_id,
                number=sec["number"],
                title=sec["title"],
                content=sec["content"],
                page_start=sec["page_start"],
                page_end=sec["page_end"],
                depth=sec["depth"],
            )

        formula_count = 0
        vision_error = None
        if transcribe:
            images = extract_formula_images(pdf_path, work_dir / "formulas")
            by_page: Dict[int, List[Path]] = {}
            for page, path in images:
                by_page.setdefault(page, []).append(path)

            total_bands = len(images)
            failed_bands = 0
            for page in sorted(by_page):
                paths = by_page[page]
                logger.info(f"Transcription vision page {page} ({len(paths)} bande(s))")
                try:
                    found = vision.transcribe_images(
                        [str(p) for p in paths], vision_provider
                    )
                except Exception as e:
                    logger.error(f"Page {page}: transcription impossible: {e}")
                    failed_bands += len(paths)
                    if vision_error is None:
                        vision_error = str(e)
                    continue

                got = sum(1 for item in found if item.get("latex"))
                # Une bande peut legitimement ne rien donner (notation inline
                # plutot qu'equation affichee) et une image peut en donner
                # plusieurs : le compte doit rester borne a [0, len(paths)].
                failed_bands += max(0, len(paths) - got)
                sec = _section_for_page(sections, page)
                section_id = section_ids.get(sec["number"]) if sec else None
                for ordinal, item in enumerate(found):
                    latex = (item.get("latex") or "").strip()
                    if not latex:
                        continue
                    store.add_equation(
                        course_id=course_id,
                        page=page,
                        latex=latex,
                        context=(item.get("context") or "").strip()[:200],
                        section_id=section_id,
                        ordinal=ordinal,
                    )
                    formula_count += 1

            if total_bands and failed_bands == total_bands:
                vision_error = (
                    f"Aucune formule transcrite sur {total_bands} image(s). "
                    "Vérifie la clé API du provider vision (401/403 probable)."
                )
                logger.error(vision_error)
            elif failed_bands:
                logger.warning(
                    f"{failed_bands}/{total_bands} bande(s) sans formule "
                    "transcrite (notation inline, schéma ou décor non-formule)"
                )

        # Un cours sans aucune formule n'est pas vraiment exploitable : le signaler
        # plutôt que de le marquer prêt en silence.
        degraded = bool(vision_error)
        store.mark_status(
            course_id, "degraded" if degraded else "ready", vision_error, n_pages
        )
        with store.get_connection() as conn:
            conn.execute(
                """UPDATE courses SET section_count = ?, equation_count = ?
                   WHERE id = ?""",
                (len(sections), formula_count, course_id),
            )

        logger.info(
            f"Cours « {title} » indexé: {len(sections)} sections, {formula_count} formules"
        )
        return {
            "course_id": course_id,
            "slug": store.get_course(course_id)["slug"],
            "status": "degraded" if degraded else "ready",
            "warning": vision_error,
            "pages": n_pages,
            "sections": len(sections),
            "equations": formula_count,
        }
    except Exception as e:
        logger.exception(f"Ingestion échouée pour « {title} »")
        store.mark_status(course_id, "error", str(e)[:500])
        raise