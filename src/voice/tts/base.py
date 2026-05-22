import logging
from abc import ABC, abstractmethod

logger = logging.getLogger("consus-ai")


class TTSProvider(ABC):
    """Common contract for TTS engines. Each subclass declares its `name` and `default_voice`."""

    name: str = "?"
    default_voice: str = ""

    @abstractmethod
    def speak(self, text: str) -> None:
        ...


class FallbackTTS(TTSProvider):
    """Compose a primary TTS with a fallback used when the primary raises at runtime."""

    name = "fallback"

    def __init__(self, primary: TTSProvider, fallback: TTSProvider):
        self._primary = primary
        self._fallback = fallback

    def speak(self, text: str) -> None:
        try:
            self._primary.speak(text)
        except Exception as e:
            logger.error(
                "TTS %r failed (%s) — falling back to %r",
                self._primary.name, e, self._fallback.name,
            )
            self._fallback.speak(text)
