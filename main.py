import os
import logging
import uuid
from pathlib import Path
from typing import Optional
from fastapi import (
    FastAPI, Request, Response, UploadFile, File, Form, HTTPException
)
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
from twilio.twiml.voice_response import VoiceResponse, Gather
import httpx

from stt.whisper_stt import transcribe_audio
from llm.english_chat import generate_english_response
from llm.translate import translate as translate_word
from tts.elevenlabs_tts import text_to_speech
from sessions.call_manager import CallSessionManager
from database import init_db, ConversationLogger
from courses import store as course_store
from courses import explain as course_explain
from courses import ingest as course_ingest
from courses import lesson as course_lesson
from courses.ingest import UPLOAD_DIR

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Penda English Assistant")

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.on_event("startup")
async def startup():
    init_db()
    course_store.init_courses_db()

session_manager = CallSessionManager()

NGROK_URL = os.getenv("NGROK_URL", "http://localhost:8000")

COURSES_ENABLED = os.getenv("COURSES_ENABLED", "0").strip().lower() in ("1", "true", "yes")

WELCOME_MSG = """Hello! I'm Shasha, your English conversation partner!
Let's practice English together. Tell me about yourself, your day, or anything you want to talk about.
Don't worry about mistakes - I'll help you improve! 🎯"""

@app.get("/")
async def root():
    return RedirectResponse("/accueil")


@app.get("/chat", response_class=HTMLResponse)
async def chat_page():
    """Page conversation orale en anglais (lien a partager)."""
    html_path = Path(__file__).parent / "templates" / "english_test.html"
    return HTMLResponse(content=html_path.read_text())


@app.get("/voix", response_class=HTMLResponse)
async def voix_page():
    """Apercu des voix disponibles."""
    html_path = Path(__file__).parent / "templates" / "voix.html"
    return HTMLResponse(content=html_path.read_text())


@app.get("/accueil", response_class=HTMLResponse)
async def home_page():
    """Page d'accueil : les deux interfaces de cours."""
    if not COURSES_ENABLED:
        return RedirectResponse("/chat")
    html_path = Path(__file__).parent / "templates" / "accueil.html"
    return HTMLResponse(content=html_path.read_text())


@app.api_route("/voice/incoming", methods=["GET", "POST"])
async def handle_incoming_call(request: Request):
    """Twilio webhook - greets caller and starts conversation."""
    form = await request.form()
    call_sid = form.get("CallSid", "unknown")
    from_number = form.get("From", "unknown")

    logger.info(f"Incoming call: {from_number} (SID: {call_sid})")

    session_manager.create_session(call_sid, from_number)

    response = VoiceResponse()
    gather = Gather(
        input="speech",
        action=f"{NGROK_URL}/voice/process",
        method="POST",
        speech_timeout="auto",
        language="en-US",
        enhanced=True,
    )
    gather.say(WELCOME_MSG, language="en-US", voice="alice")
    response.append(gather)

    response.say("I didn't catch that. Could you please repeat?", language="en-US")
    response.redirect(f"{NGROK_URL}/voice/incoming", method="POST")

    return Response(content=str(response), media_type="application/xml")


@app.api_route("/voice/process", methods=["GET", "POST"])
async def process_speech(request: Request):
    """Processes speech: STT -> LLM (with correction) -> TTS -> audio response."""
    form = await request.form()
    call_sid = form.get("CallSid", "unknown")
    speech_result = form.get("SpeechResult", "")
    confidence = form.get("Confidence", "0")

    logger.info(f"Speech received (SID: {call_sid}): '{speech_result}' (confidence: {confidence})")

    if not speech_result or speech_result.strip() == "":
        response = VoiceResponse()
        response.say("Sorry, I didn't understand. Could you repeat that?", language="en-US")
        response.redirect(f"{NGROK_URL}/voice/incoming", method="POST")
        return Response(content=str(response), media_type="application/xml")

    session = session_manager.get_session(call_sid)
    level = session.get("level", "B1")

    llm_response = await generate_english_response(
        user_message=speech_result,
        history=session.get("history", []),
        level=level,
    )

    session_manager.add_to_history(call_sid, "user", speech_result)
    session_manager.add_to_history(call_sid, "assistant", llm_response)

    ConversationLogger.log_message(call_sid, "user", speech_result)
    ConversationLogger.log_message(call_sid, "assistant", llm_response)

    logger.info(f"LLM response: '{llm_response[:100]}...'")

    tts_url = await text_to_speech(llm_response, call_sid)

    response = VoiceResponse()

    if tts_url:
        response.play(tts_url)
    else:
        response.say(llm_response, language="en-US", voice="alice")

    gather = Gather(
        input="speech",
        action=f"{NGROK_URL}/voice/process",
        method="POST",
        speech_timeout="auto",
        language="en-US",
        enhanced=True,
    )
    gather.say("Go on!", language="en-US", voice="alice")
    response.append(gather)

    response.say("Thanks for chatting! See you next time! Bye!", language="en-US")
    response.hangup()

    return Response(content=str(response), media_type="application/xml")


@app.api_route("/voice/status", methods=["GET", "POST"])
async def call_status(request: Request):
    """Twilio status webhook."""
    form = await request.form()
    call_sid = form.get("CallSid", "unknown")
    status = form.get("CallStatus", "unknown")

    logger.info(f"Call status {call_sid}: {status}")

    if status in ("completed", "failed", "busy", "no-answer", "canceled"):
        session_manager.end_session(call_sid)

    return Response(content="<Response></Response>", media_type="application/xml")


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/diag")
async def diag():
    """Diagnostic de configuration (aucune valeur de cle n'est exposee)."""
    return {
        "courses_enabled": COURSES_ENABLED,
        "stt_mode": os.getenv("STT_MODE", "local"),
        "llm_provider": os.getenv("LLM_PROVIDER", "mistral"),
        "vision_provider": os.getenv("VISION_PROVIDER", os.getenv("LLM_PROVIDER", "mistral")),
        "keys_present": {
            "MISTRAL_API_KEY": bool(os.getenv("MISTRAL_API_KEY")),
            "OPENAI_API_KEY": bool(os.getenv("OPENAI_API_KEY")),
            "TWILIO_ACCOUNT_SID": bool(os.getenv("TWILIO_ACCOUNT_SID")),
        },
    }


@app.get("/test", response_class=HTMLResponse)
async def test_page():
    """Test page for Penda English."""
    html_path = Path(__file__).parent / "templates" / "english_test.html"
    return HTMLResponse(content=html_path.read_text())


@app.post("/voice/test")
async def voice_test(audio: UploadFile = File(...), voice: str = Form(None), level: str = Form("B1")):
    """Local test endpoint: audio -> STT -> LLM (correction) -> TTS -> response."""
    temp_dir = Path("/tmp/ai-receptionist-test")
    temp_dir.mkdir(parents=True, exist_ok=True)

    audio_path = temp_dir / f"test_{uuid.uuid4().hex}.webm"
    audio_path.write_bytes(await audio.read())

    logger.info(f"Audio received: {audio_path}")

    user_text = await transcribe_audio(str(audio_path))
    logger.info(f"STT result: '{user_text}'")

    if not user_text or user_text.strip() == "":
        return {"user_text": "", "penda_response": "Sorry, I didn't catch that. Could you try again?", "audio_url": None}

    llm_response = await generate_english_response(user_message=user_text, history=[], level=level)
    logger.info(f"LLM response: '{llm_response[:80]}...'")

    tts_url = await text_to_speech(llm_response, f"test_{uuid.uuid4().hex}", voice=voice)

    return {
        "user_text": user_text,
        "penda_response": llm_response,
        "audio_url": tts_url,
    }


class TranslateRequest(BaseModel):
    text: str
    direction: str = "fr-en"


@app.post("/translate")
async def translate(req: TranslateRequest):
    """Traduit un mot (fr->en ou en->fr) pour l'espace traduction."""
    text = (req.text or "").strip()
    if not text:
        return {"translation": "", "error": "Texte vide"}
    source, target = ("fr", "en") if req.direction == "fr-en" else ("en", "fr")
    translation = await translate_word(text, source, target)
    if not translation:
        return {"translation": "", "error": "Traduction indisponible, réessaie"}
    return {"translation": translation}


@app.get("/audio/{filename}")
async def get_audio(filename: str):
    """Serves TTS audio files."""
    audio_path = Path("/tmp/ai-receptionist-tts") / filename
    if audio_path.exists():
        return FileResponse(audio_path, media_type="audio/mpeg")
    return Response(status_code=404)


@app.get("/admin")
async def admin_page():
    """Admin dashboard."""
    stats = ConversationLogger.get_stats()
    recent_calls = ConversationLogger.get_recent_calls(20)
    return {"stats": stats, "recent_calls": recent_calls}


@app.get("/admin/conversation/{call_sid}")
async def get_conversation(call_sid: str):
    """Get a full conversation."""
    conversation = ConversationLogger.get_conversation(call_sid)
    return {"call_sid": call_sid, "messages": conversation}


@app.get("/admin/stats")
async def get_stats():
    """Global statistics."""
    return ConversationLogger.get_stats()


# --- Cours PDF --------------------------------------------------------------


class ExplainRequest(BaseModel):
    question: str
    depth: str = "standard"
    section: str = None


@app.get("/courses")
async def list_courses(subject: str = None):
    """Liste les cours indexés, avec leurs formules et sections."""
    if not COURSES_ENABLED:
        return {"standby": True, "courses": [], "stats": {}, "message": "Cours en veille. Activez COURSES_ENABLED=1 pour reactiver."}
    courses = course_store.list_courses(subject)
    for c in courses:
        c.pop("error", None)
    return {"courses": courses, "stats": course_store.get_stats()}


@app.get("/courses/stats")
async def courses_stats():
    """Statistiques globales des cours."""
    if not COURSES_ENABLED:
        return {"standby": True, "stats": {}}
    return course_store.get_stats()


@app.get("/courses/{slug}")
async def course_detail(slug: str):
    """Plan d'un cours : sections, pages, titres."""
    if not COURSES_ENABLED:
        raise HTTPException(status_code=503, detail="Cours en veille")
    try:
        return course_explain.summary(slug)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/courses/{slug}/sections/{number}")
async def course_section(slug: str, number: str):
    """Contenu brut d'une section, avec ses formules."""
    if not COURSES_ENABLED:
        raise HTTPException(status_code=503, detail="Cours en veille")
    course = course_store.get_course_by_slug(slug)
    if not course:
        raise HTTPException(status_code=404, detail=f"Cours introuvable: {slug}")

    section = next(
        (
            s
            for s in course_store.get_sections(course["id"], with_content=True)
            if s["number"] == number
        ),
        None,
    )
    if not section:
        raise HTTPException(status_code=404, detail=f"Section {number} introuvable")

    section["equations"] = course_store.get_equations_for_section(section["id"])
    return section


@app.post("/courses/upload")
async def upload_course(
    file: UploadFile = File(...),
    title: str = Form(None),
    subject: str = Form("general"),
    transcribe: bool = Form(True),
):
    """Indexe un cours PDF.

    transcribe=true transcrit les formules en LaTeX via un modèle vision.
    Metode lente : 30 pages ≈ 20 appels API.
    """
    if not COURSES_ENABLED:
        raise HTTPException(status_code=503, detail="Cours en veille")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Le fichier doit être un PDF")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe = Path(file.filename).stem.replace(" ", "_")[:80]
    target = UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}_{safe}.pdf"
    target.write_bytes(await file.read())

    course_title = title or Path(file.filename).stem.replace("_", " ")
    logger.info(f"Ingestion demandée: {course_title} (transcribe={transcribe})")

    try:
        result = course_ingest.ingest_course(
            str(target), course_title, subject, transcribe=transcribe
        )
    except Exception as e:
        logger.exception("Ingestion échouée")
        raise HTTPException(status_code=500, detail=f"Ingestion échouée: {e}")

    return {"ok": True, **result}


@app.post("/courses/{slug}/explain")
async def explain_course(slug: str, req: ExplainRequest):
    """Explique un passage du cours en détail, en anglais."""
    if not COURSES_ENABLED:
        raise HTTPException(status_code=503, detail="Cours en veille")
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question vide")
    try:
        return course_explain.explain(
            slug, req.question, depth=req.depth, section_number=req.section
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except course_explain.LLMUnavailable as e:
        raise HTTPException(status_code=502, detail=str(e))


class LessonRequest(BaseModel):
    """Requete de narration d'une lecon entiere.

    depth n'a d'effet qu'en mode « ai ». Si mode vaut « ombre », seule la
    section demandee est retournee.
    """

    mode: str = "direct"
    depth: str = "standard"
    section: Optional[str] = None


@app.post("/courses/{slug}/lesson")
async def lesson_script(slug: str, req: LessonRequest):
    """Script audio de la lecon entiere, section par section.

    Aucune question n'est necessaire : le serveur renvoie une suite de blocs
    de texte deja prononçables (le LaTeX des formules est converti en anglais
    oral). Le client les fait synthetiser un par un via /speak, ce qui evite
    un fichier audio unique enorme et permet de sauter une section.

    mode « direct » n'appelle aucun modele et ne consomme donc aucun quota.
    mode « ai » fait reformuler chaque section, avec repli automatique sur
    « direct » si le quota est epuise.
    """
    if not COURSES_ENABLED:
        raise HTTPException(status_code=503, detail="Cours en veille")
    try:
        return course_lesson.lesson_script(
            slug, mode=req.mode, depth=req.depth, section_number=req.section
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


class SpeakRequest(BaseModel):
    text: str


@app.post("/speak")
async def speak(req: SpeakRequest):
    """Synthetise un texte en audio (Edge TTS, gratuit, hors quota LLM).

    L'utilisateur envoie une explication (ou une section) et obtient un
    fichier audio a ecouter.
    """
    if not COURSES_ENABLED:
        raise HTTPException(status_code=503, detail="Cours en veille")
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Texte vide")
    # Edge TTS echoue sur les textes tres longs : on tronque proprement.
    if len(text) > 4000:
        text = text[:4000].rsplit(" ", 1)[0] + "..."

    url = await text_to_speech(text, f"course_{uuid.uuid4().hex}")
    if not url:
        raise HTTPException(status_code=502, detail="Synthese vocale indisponible")
    return {"audio_url": url}


@app.get("/course", response_class=HTMLResponse)
async def course_page():
    """Interface web : liste des cours, plan, et explication."""
    if not COURSES_ENABLED:
        return RedirectResponse("/chat")
    html_path = Path(__file__).parent / "templates" / "course.html"
    return HTMLResponse(content=html_path.read_text())


@app.get("/importer", response_class=HTMLResponse)
async def import_page():
    """Interface 1 : deposer des PDF de lecons pour traitement."""
    if not COURSES_ENABLED:
        return RedirectResponse("/chat")
    html_path = Path(__file__).parent / "templates" / "importer.html"
    return HTMLResponse(content=html_path.read_text())


@app.get("/ecoute", response_class=HTMLResponse)
async def listen_page():
    """Interface 2 : choisir un PDF deja indexe et l'ecouter."""
    if not COURSES_ENABLED:
        return RedirectResponse("/chat")
    html_path = Path(__file__).parent / "templates" / "ecoute.html"
    return HTMLResponse(content=html_path.read_text())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
