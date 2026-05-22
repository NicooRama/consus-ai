import logging
from typing import Sequence

logger = logging.getLogger("consus-ai")


class CobraVAD:
    """Picovoice Cobra voice-activity detector. Returns p(voice) per frame."""

    def __init__(self, access_key: str, voice_prob_threshold: float = 0.5):
        if not access_key:
            raise ValueError("PORCUPINE_ACCESS_KEY is required for Cobra VAD")
        if not 0.0 <= voice_prob_threshold <= 1.0:
            raise ValueError("voice_prob_threshold must be in [0.0, 1.0]")

        import pvcobra
        try:
            self._cobra = pvcobra.create(access_key=access_key)
        except pvcobra.CobraError as e:
            raise RuntimeError(
                "Cobra initialization failed (PORCUPINE_ACCESS_KEY rejected by Picovoice). "
                "Common causes: (a) key revoked/invalid — generate a fresh one at "
                "console.picovoice.ai; (b) the key was leaked publicly and got blocked; "
                "(c) device-activation limit hit on the free tier. "
                f"Original error: {type(e).__name__}: {e}"
            ) from e

        self.frame_length = self._cobra.frame_length
        self.sample_rate = self._cobra.sample_rate
        self.voice_prob_threshold = voice_prob_threshold
        logger.info(
            "cobra VAD ready: frame_length=%d, sample_rate=%d, threshold=%.2f",
            self.frame_length, self.sample_rate, voice_prob_threshold,
        )

    def voice_probability(self, pcm: Sequence[int]) -> float:
        return self._cobra.process(pcm)

    def is_voice(self, pcm: Sequence[int]) -> bool:
        return self.voice_probability(pcm) >= self.voice_prob_threshold

    def cleanup(self) -> None:
        if self._cobra is not None:
            self._cobra.delete()
            self._cobra = None
