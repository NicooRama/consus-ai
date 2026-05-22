import logging

import numpy as np
from openai import OpenAI

from core.config import config
from voice.core.audio_player import AudioPlayer
from voice.tts.base import TTSProvider

logger = logging.getLogger("consus-ai")

SAMPLERATE = 24000


class AITextToSpeech(TTSProvider):
    """AI-powered TTS using OpenAI."""

    name = "ai"
    default_voice = "alloy"
    AVAILABLE_VOICES = ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]
    AVAILABLE_MODELS = ["gpt-4o-mini-tts", "tts-1", "tts-1-hd"]

    def __init__(self, voice: str = "alloy", model: str = "gpt-4o-mini-tts"):
        if not config.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for AI TTS")

        self.model = model
        self.voice = voice
        self.client = OpenAI(api_key=config.openai_api_key)
        logger.info("AI TTS initialized: model=%s, voice=%s", model, voice)

    def speak(self, text: str) -> None:
        if not text:
            return
        logger.info("AI TTS speaking: %s...", text[:50])
        response = self.client.audio.speech.create(
            model=self.model,
            voice=self.voice,
            input=text,
            response_format="pcm",
        )
        raw_bytes = response.content
        audio = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        AudioPlayer.play(audio, samplerate=SAMPLERATE)
