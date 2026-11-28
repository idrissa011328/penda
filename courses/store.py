import logging
import re
import time
from typing import Dict, List, Optional

from database import get_connection

logger = logging.getLogger(__name__)


def init_courses_db():
    """Crée le schéma des cours dans la base principale.

    Réutilise la connexion de database.py : les cours vivent dans penda.db,
    aux côtés des sessions d'appel.
    """
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'general',
                source_pdf TEXT,
                page_count INTEGER DEFAULT 0,
                section_count INTEGER DEFAULT 0,
                equation_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                error TEXT,
                created_at REAL NOT NULL,
                indexed_at REAL
            );

            CREATE TABLE IF NOT EXISTS sections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                number TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                page_start INTEGER,
                page_end INTEGER,
                depth INTEGER DEFAULT 1,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS equations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                section_id INTEGER,
                page INTEGER NOT NULL,
                latex TEXT NOT NULL,
                context TEXT,
                ordinal INTEGER DEFAULT 0,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sections_course ON sections(course_id);
            CREATE INDEX IF NOT EXISTS idx_sections_number ON sections(course_id, number);
            CREATE INDEX IF NOT EXISTS idx_equations_course ON equations(course_id);
            CREATE INDEX IF NOT EXISTS idx_equations_section ON equations(section_id);
            CREATE INDEX IF NOT EXISTS idx_courses_subject ON courses(subject);

            CREATE VIRTUAL TABLE IF NOT EXISTS sections_fts USING fts5(
                title,
                content,
                section_id UNINDEXED,
                course_id UNINDEXED,
                tokenize = 'porter unicode61'
            );
        """
        )
    logger.info("Schéma des cours initialisé")


def slugify(text: str) -> str:
    """Normalise un titre en identifiant d'URL."""
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return re.sub(r"-{2,}", "-", text) or "cours"


def create_course(title: str, subject: str, source_pdf: str) -> int:
    """Crée un cours en attente d'ingestion et retourne son id.

    Ré-ingérer un cours existant le remplace : l'ancien contenu est purgé,
    sinon les sections s'empilent à chaque ré-indexation.
    """
    slug = slugify(f"{subject}-{title}")
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM courses WHERE slug = ?", (slug,)
        ).fetchone()
        if existing:
            course_id = existing["id"]
            conn.execute("DELETE FROM sections_fts WHERE course_id = ?", (course_id,))
            conn.execute("DELETE FROM sections WHERE course_id = ?", (course_id,))
            conn.execute("DELETE FROM equations WHERE course_id = ?", (course_id,))
            conn.execute(
                """UPDATE courses SET status = 'pending', error = NULL,
                       section_count = 0, equation_count = 0, page_count = 0
                   WHERE id = ?""",
                (course_id,),
            )
            logger.info(f"Cours existant purgé pour ré-indexation: {slug}")
            return course_id
        cur = conn.execute(
            """INSERT INTO courses (slug, title, subject, source_pdf, status, created_at)
               VALUES (?, ?, ?, ?, 'pending', ?)""",
            (slug, title, subject, source_pdf, time.time()),
        )
        logger.info(f"Cours créé: {slug}")
        return cur.lastrowid


def delete_course(course_id: int):
    """Supprime un cours et tout ce qui s'y rattache."""
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM sections_fts WHERE course_id = ?", (course_id,)
        )
        conn.execute("DELETE FROM sections WHERE course_id = ?", (course_id,))
        conn.execute("DELETE FROM equations WHERE course_id = ?", (course_id,))
        conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))


def mark_status(
    course_id: int, status: str, error: Optional[str] = None, page_count: int = 0
):
    """Met à jour le statut d'ingestion."""
    with get_connection() as conn:
        conn.execute(
            """UPDATE courses SET status = ?, error = ?, page_count = ?,
                   indexed_at = CASE WHEN ? = 'ready' THEN ? ELSE indexed_at END
               WHERE id = ?""",
            (status, error, page_count, status, time.time(), course_id),
        )


def add_section(
    course_id: int,
    number: str,
    title: str,
    content: str,
    page_start: Optional[int],
    page_end: Optional[int],
    depth: int,
) -> int:
    """Insère une section et l'indexe pour la recherche plein texte."""
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT INTO sections
                   (course_id, number, title, content, page_start, page_end, depth)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (course_id, number, title, content, page_start, page_end, depth),
        )
        section_id = cur.lastrowid
        conn.execute(
            "INSERT INTO sections_fts (title, content, section_id, course_id) VALUES (?, ?, ?, ?)",
            (f"{number} {title}", content, section_id, course_id),
        )
        return section_id


def add_equation(
    course_id: int,
    page: int,
    latex: str,
    context: str = "",
    section_id: Optional[int] = None,
    ordinal: int = 0,
):
    """Insère une formule transcrite."""
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO equations (course_id, section_id, page, latex, context, ordinal)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (course_id, section_id, page, latex, context, ordinal),
        )


def get_course(course_id: int) -> Optional[Dict]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return dict(row) if row else None


def get_course_by_slug(slug: str) -> Optional[Dict]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM courses WHERE slug = ?", (slug,)).fetchone()
        return dict(row) if row else None


def list_courses(subject: Optional[str] = None) -> List[Dict]:
    with get_connection() as conn:
        if subject:
            rows = conn.execute(
                "SELECT * FROM courses WHERE subject = ? ORDER BY created_at DESC",
                (subject,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM courses ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]


def get_sections(course_id: int, with_content: bool = False) -> List[Dict]:
    cols = "id, number, title, page_start, page_end, depth"
    if with_content:
        cols += ", content"
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT {cols} FROM sections WHERE course_id = ? ORDER BY id",
            (course_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_section(section_id: int) -> Optional[Dict]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM sections WHERE id = ?", (section_id,)
        ).fetchone()
        return dict(row) if row else None


def get_equations_for_section(section_id: int) -> List[Dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT page, latex, context FROM equations
               WHERE section_id = ? ORDER BY ordinal""",
            (section_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_equations_for_course(course_id: int, limit: int = 500) -> List[Dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT section_id, page, latex, context FROM equations
               WHERE course_id = ? ORDER BY page, ordinal LIMIT ?""",
            (course_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]


# Mots trop courants pour discriminer : les exiger en AND vide le classement.
STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "how", "what", "why",
    "when", "where", "which", "who", "can", "does", "are", "you", "your",
    "into", "about", "compute", "calculate", "explain", "please", "give",
    "want", "need", "tell", "show", "just", "then", "than", "there", "these",
    "those", "some", "any", "all", "its", "his", "her", "was", "were",
}


def search_sections(course_id: int, query: str, limit: int = 6) -> List[Dict]:
    """Recherche plein texte (BM25 de FTS5) dans les sections d'un cours.

    Les termes sont joints par OR : en AND, une question formulée
    naturellement (« how do I compute… ») ne matche que deux ou trois
    sections, et le classement BM25 devient arbitraire. Les mots trop
    courants sont retirés, et le titre est pondéré plus fort que le corps.
    """
    terms = [t for t in re.split(r"[^\w]+", query.lower()) if len(t) > 2]
    seen, kept = set(), []
    for t in terms:
        if t in STOPWORDS or t in seen:
            continue
        seen.add(t)
        kept.append(t)

    if not kept:
        kept = terms[:6]
    if not kept:
        return []

    match = " OR ".join(f'"{t}"*' for t in kept[:24])
    with get_connection() as conn:
        try:
            rows = conn.execute(
                """SELECT s.id, s.number, s.title, s.content, s.page_start, s.page_end,
                          bm25(sections_fts, 4.0, 1.0) AS score
                   FROM sections_fts
                   JOIN sections s ON s.id = sections_fts.section_id
                   WHERE sections_fts MATCH ? AND s.course_id = ?
                   ORDER BY score
                   LIMIT ?""",
                (match, course_id, limit),
            ).fetchall()
        except Exception as e:
            logger.warning(f"Recherche FTS5 échouée ({e}), repli sur LIKE")
            like = f"%{kept[0]}%"
            rows = conn.execute(
                """SELECT id, number, title, content, page_start, page_end, 0 AS score
                   FROM sections WHERE course_id = ? AND content LIKE ?
                   LIMIT ?""",
                (course_id, like, limit),
            ).fetchall()

    return [dict(row) for row in rows]


def get_stats() -> Dict:
    """Statistiques globales des cours."""
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
        ready = conn.execute(
            "SELECT COUNT(*) FROM courses WHERE status = 'ready'"
        ).fetchone()[0]
        sections = conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
        equations = conn.execute("SELECT COUNT(*) FROM equations").fetchone()[0]
        subjects = conn.execute(
            "SELECT DISTINCT subject FROM courses ORDER BY subject"
        ).fetchall()
        return {
            "total_courses": total,
            "ready_courses": ready,
            "total_sections": sections,
            "total_equations": equations,
            "subjects": [row["subject"] for row in subjects],
        }