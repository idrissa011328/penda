import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

TEMP_DIR = Path("/tmp/ai-receptionist-stt")
TEMP_DIR.mkdir(parents=True, exist_ok=True)


async def transcribe_audio(audio_source: str) -> str:
    """Transcribes audio file to text via Whisper (English)."""
    stt_mode = os.getenv("STT_MODE", "local")

    if stt_mode == "openai":
        return await _transcribe_openai(audio_source)
    else:
        return await _transcribe_local(audio_source)


async def _transcribe_local(audio_source: str) -> str:
    """Uses local Whisper to transcribe audio (English)."""
    try:
        audio_path = Path(audio_source)

        if not audio_path.exists():
            logger.error(f"Audio file not found: {audio_path}")
            return ""

        import whisper
        model = whisper.load_model("base")
        result = model.transcribe(str(audio_path), language="en")

        logger.info(f"Whisper local: '{result['text']}'")
        return result["text"]

    except Exception as e:
        logger.error(f"Whisper local error: {e}")
        return ""


async def _transcribe_openai(audio_source: str) -> str:
    """Uses OpenAI Whisper API for transcription (English)."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY not set for STT")
        return ""

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, timeout=30.0)

        with open(audio_source, "rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language="en",
            )

        logger.info(f"Whisper API: '{transcript.text}'")
        return transcript.text

    except Exception as e:
        logger.error(f"Whisper API error: {e}")
        return ""
