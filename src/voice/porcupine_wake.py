import logging
from pathlib import Path
from typing import Callable, Optional

import sounddevice as sd

logger = logging.getLogger("consus-ai")


class PorcupineWakeWord:
    """On-device wake-word detector backed by Picovoice Porcupine."""

    def __init__(self, access_key: str, keyword_path: str, sensitivity: float = 0.5):
        if not access_key:
            raise ValueError("PORCUPINE_ACCESS_KEY is required")
        path = Path(keyword_path)
        if not path.exists():
            raise FileNotFoundError(
                f"Porcupine keyword file not found: {path} "
                "(set PORCUPINE_KEYWORD_PATH or drop the .ppn at the default location)"
            )

        import pvporcupine
        try:
            self._porcupine = pvporcupine.create(
                access_key=access_key,
                keyword_paths=[str(path)],
                sensitivities=[sensitivity],
            )
        except pvporcupine.PorcupineError as e:
            raise RuntimeError(
                "Porcupine initialization failed. Common causes: (a) PORCUPINE_ACCESS_KEY "
                "invalid/revoked/leaked — regenerate at console.picovoice.ai; (b) the .ppn "
                "was generated for a different OS/architecture (must match current platform); "
                f"(c) device-activation limit hit on free tier. Original error: {type(e).__name__}: {e}"
            ) from e

        self.frame_length = self._porcupine.frame_length
        self.sample_rate = self._porcupine.sample_rate
        logger.info(
            "porcupine ready: keyword=%s, frame_length=%d, sample_rate=%d, sensitivity=%.2f",
            path.name, self.frame_length, self.sample_rate, sensitivity,
        )

    def wait_for_wake_word(self, should_continue: Optional[Callable[[], bool]] = None) -> bool:
        """Block until wake word is detected. Returns False if should_continue() turns false."""
        with sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=self.frame_length,
        ) as stream:
            while True:
                if should_continue is not None and not should_continue():
                    return False
                data, _ = stream.read(self.frame_length)
                pcm = data.flatten().tolist()
                if self._porcupine.process(pcm) >= 0:
                    logger.info("porcupine: wake word detected")
                    return True

    def cleanup(self) -> None:
        if self._porcupine is not None:
            self._porcupine.delete()
            self._porcupine = None
