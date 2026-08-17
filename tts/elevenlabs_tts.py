import os
import logging
import edge_tts
from pathlib import Path

logger = logging.getLogger(__name__)

TEMP_DIR = Path("/tmp/ai-receptionist-tts")
TEMP_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "en-US-JennyNeural"


async def text_to_speech(text: str, call_sid: str) -> str | None:
    """Converts text to audio via Edge TTS (English). Returns audio file URL."""
    try:
        audio_path = TEMP_DIR / f"{call_sid}.mp3"

        communicate = edge_tts.Communicate(text, VOICE)
        await communicate.save(str(audio_path))

        file_url = f"/audio/{call_sid}.mp3"

        logger.info(f"TTS Edge generated: {audio_path}")
        return file_url

    except Exception as e:
        logger.error(f"Edge TTS error: {e}")
        return None
