import logging
from typing import Optional

import pyttsx3

from voice.tts.base import TTSProvider

logger = logging.getLogger("consus-ai")


class TraditionalTTS(TTSProvider):
    """Local TTS using pyttsx3 (no internet required). Auto-picks a Spanish voice; ignores `voice` arg."""

    name = "traditional"
    default_voice = ""

    def __init__(self, voice: str = ""):
        self._spanish_voice_id: Optional[str] = None
        self._find_spanish_voice()

    def _find_spanish_voice(self) -> None:
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")
        logger.info("available voices: %s", [v.name for v in voices])

        for voice in voices:
            name = (voice.name or "").lower()
            voice_id = (voice.id or "").lower()
            if (
                "spanish" in name
                or "español" in name
                or "es-" in voice_id
                or "spanish" in voice_id
            ):
                self._spanish_voice_id = voice.id
                logger.info("found Spanish voice: %s", voice.name)
                break

        if not self._spanish_voice_id:
            logger.warning("no Spanish voice found, using default voice")

        engine.stop()

    def speak(self, text: str) -> None:
        if not text:
            return
        logger.info("traditional TTS speaking: %s...", text[:50])
        engine = pyttsx3.init()
        if self._spanish_voice_id:
            engine.setProperty("voice", self._spanish_voice_id)
        engine.setProperty("rate", 175)
        engine.setProperty("volume", 1.0)
        engine.say(text)
        engine.runAndWait()
        engine.stop()
