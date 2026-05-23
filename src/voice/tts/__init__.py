import logging
from typing import Callable

from .base import FallbackTTS, TTSProvider
from .tts_ai import AITextToSpeech
from .tts_kokoro import KokoroTextToSpeech
from .tts_traditional import TraditionalTTS

logger = logging.getLogger("consus-ai")


def _build_traditional(voice: str, api_key: str) -> TTSProvider:
    return TraditionalTTS(voice=voice)


def _build_ai(voice: str, api_key: str) -> TTSProvider:
    return AITextToSpeech(voice=voice, api_key=api_key)


def _build_kokoro(voice: str, api_key: str) -> TTSProvider:
    return KokoroTextToSpeech(voice=voice)


_PROVIDERS: dict[str, Callable[[str, str], TTSProvider]] = {
    "traditional": _build_traditional,
    "pyttsx3": _build_traditional,
    "ai": _build_ai,
    "openai": _build_ai,
    "kokoro": _build_kokoro,
}

_DEFAULT_VOICE: dict[str, str] = {
    "traditional": TraditionalTTS.default_voice,
    "pyttsx3": TraditionalTTS.default_voice,
    "ai": AITextToSpeech.default_voice,
    "openai": AITextToSpeech.default_voice,
    "kokoro": KokoroTextToSpeech.default_voice,
}


def build_tts(
    provider: str,
    voice: str = "",
    api_key: str = "",
    with_fallback: bool = True,
) -> TTSProvider:
    """Build a TTS provider by name. Wraps non-traditional engines with a traditional fallback."""
    key = provider.lower()
    if key not in _PROVIDERS:
        raise ValueError(f"unknown TTS provider {provider!r} — valid: {sorted(_PROVIDERS)}")

    resolved_voice = voice if voice and voice != "default" else _DEFAULT_VOICE[key]
    primary = _PROVIDERS[key](resolved_voice, api_key)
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
