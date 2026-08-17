import os
import logging
import uuid
from pathlib import Path
from fastapi import FastAPI, Request, Response, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse
from dotenv import load_dotenv
from twilio.twiml.voice_response import VoiceResponse, Gather
import httpx

from stt.whisper_stt import transcribe_audio
from llm.english_chat import generate_english_response
from tts.elevenlabs_tts import text_to_speech
from sessions.call_manager import CallSessionManager
from database import init_db, ConversationLogger

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Penda English Assistant")

@app.on_event("startup")
async def startup():
    init_db()

session_manager = CallSessionManager()

NGROK_URL = os.getenv("NGROK_URL", "http://localhost:8000")

WELCOME_MSG = """Hello! I'm Penda, your English conversation partner!
Let's practice English together. Tell me about yourself, your day, or anything you want to talk about.
Don't worry about mistakes - I'll help you improve! 🎯"""

@app.get("/")
async def root():
    return {"status": "Penda English Assistant running", "version": "1.0.0", "mode": "english_learning"}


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


@app.get("/test", response_class=HTMLResponse)
async def test_page():
    """Test page for Penda English."""
    html_path = Path(__file__).parent / "templates" / "english_test.html"
    return HTMLResponse(content=html_path.read_text())


@app.post("/voice/test")
async def voice_test(audio: UploadFile = File(...)):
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

    llm_response = await generate_english_response(user_message=user_text, history=[])
    logger.info(f"LLM response: '{llm_response[:80]}...'")

    tts_url = await text_to_speech(llm_response, f"test_{uuid.uuid4().hex}")

    return {
        "user_text": user_text,
        "penda_response": llm_response,
        "audio_url": tts_url,
    }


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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
