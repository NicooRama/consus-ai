import logging

from .base import FallbackTTS, TTSProvider
from .tts_ai import AITextToSpeech
from .tts_kokoro import KokoroTextToSpeech
from .tts_traditional import TraditionalTTS

logger = logging.getLogger("consus-ai")

_PROVIDERS: dict[str, type[TTSProvider]] = {
    "traditional": TraditionalTTS,
    "pyttsx3": TraditionalTTS,
    "ai": AITextToSpeech,
    "openai": AITextToSpeech,
    "kokoro": KokoroTextToSpeech,
}


def build_tts(provider: str, voice: str = "", with_fallback: bool = True) -> TTSProvider:
    """Build a TTS provider by config name. Wraps non-traditional engines with a traditional fallback."""
    key = provider.lower()
    if key not in _PROVIDERS:
        raise ValueError(f"unknown TTS provider {provider!r} — valid: {sorted(_PROVIDERS)}")

    cls = _PROVIDERS[key]
    resolved_voice = voice if voice and voice != "default" else cls.default_voice
    primary = cls(voice=resolved_voice)
    logger.info("TTS provider built: %s (voice=%r)", primary.name, resolved_voice)

    if with_fallback and not isinstance(primary, TraditionalTTS):
        return FallbackTTS(primary=primary, fallback=TraditionalTTS())
    return primary


__all__ = [
    "TTSProvider",
    "FallbackTTS",
    "TraditionalTTS",
    "AITextToSpeech",
    "KokoroTextToSpeech",
    "build_tts",
]
