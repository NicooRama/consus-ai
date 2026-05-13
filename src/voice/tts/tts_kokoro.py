import logging

import numpy as np

from voice.audio_player import AudioPlayer

logger = logging.getLogger("consus-ai")

SAMPLERATE = 24000


class KokoroTextToSpeech:
    """Local TTS using Kokoro-82M (offline, no API key required)."""

    DEFAULT_VOICE = "em_alex"
    DEFAULT_LANG = "e"  # kokoro language code: 'e' = Spanish, 'a' = American English, ...

    def __init__(
        self,
        voice: str = DEFAULT_VOICE,
        lang_code: str = DEFAULT_LANG,
        speed: float = 1.0,
    ):
        from kokoro import KPipeline

        self.voice = voice
        self.lang_code = lang_code
        self.speed = speed
        self._pipeline = KPipeline(lang_code=lang_code)
        logger.info("Kokoro TTS initialized: lang=%s, voice=%s", lang_code, voice)

    def speak(self, text: str) -> None:
        if not text:
            return
        logger.info("Kokoro TTS speaking: %s...", text[:50])
        chunks: list[np.ndarray] = []
        for _, _, audio in self._pipeline(text, voice=self.voice, speed=self.speed):
            chunks.append(np.asarray(audio, dtype=np.float32))
        if not chunks:
            return
        AudioPlayer.play(np.concatenate(chunks), samplerate=SAMPLERATE)
