import os
import asyncio
import logging
import edge_tts
from pathlib import Path

logger = logging.getLogger(__name__)

TEMP_DIR = Path("/tmp/ai-receptionist-tts")
TEMP_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "en-US-EricNeural"

ALLOWED_VOICES = {
    "en-US-ChristopherNeural": "Christopher (US)",
    "en-US-EricNeural": "Eric (US)",
    "en-GB-RyanNeural": "Ryan (GB)",
    "en-AU-WilliamNeural": "William (AU)",
    "en-US-JennyNeural": "Jenny (US)",
}


async def text_to_speech(text: str, call_sid: str, voice: str | None = None) -> str | None:
    """Converts text to audio via Edge TTS (English). Returns audio file URL."""
    try:
        audio_path = TEMP_DIR / f"{call_sid}.mp3"

        use_voice = voice if voice in ALLOWED_VOICES else VOICE
        communicate = edge_tts.Communicate(text, use_voice)
        await asyncio.wait_for(communicate.save(str(audio_path)), timeout=45)

        file_url = f"/audio/{call_sid}.mp3"

        logger.info(f"TTS Edge generated: {audio_path}")
        return file_url

    except Exception as e:
        logger.error(f"Edge TTS error: {e}")
        return None
