import logging
from typing import Sequence

import numpy as np

logger = logging.getLogger("consus-ai")

# Silero VAD requires fixed-size frames at supported sample rates.
SILERO_FRAME_LENGTH = 512
SILERO_SAMPLE_RATE = 16000


class SileroVAD:
    """Silero VAD adapter — ML-based, on-device, free (MIT). Returns p(voice) per frame."""

    def __init__(self, voice_prob_threshold: float = 0.5):
        if not 0.0 <= voice_prob_threshold <= 1.0:
            raise ValueError("voice_prob_threshold must be in [0.0, 1.0]")

        import sys
        try:
            from silero_vad import load_silero_vad
        except ImportError as e:
            raise RuntimeError(
                f"Could not import silero-vad. Python: {sys.executable}. "
                f"Original error: {type(e).__name__}: {e}. "
                "Verify the running interpreter matches the venv where you ran `pip install -e .`."
            ) from e

        try:
            self._model = load_silero_vad(onnx=True)
        except Exception as e:
            raise RuntimeError(
                f"silero-vad imported but model failed to load. Python: {sys.executable}. "
                f"Original error: {type(e).__name__}: {e}"
            ) from e
        self.frame_length = SILERO_FRAME_LENGTH
        self.sample_rate = SILERO_SAMPLE_RATE
        self.voice_prob_threshold = voice_prob_threshold
        logger.info(
            "silero VAD ready (ONNX): frame_length=%d, sample_rate=%d, threshold=%.2f",
            self.frame_length, self.sample_rate, voice_prob_threshold,
        )

    def voice_probability(self, pcm: Sequence[int]) -> float:
        # silero_vad expects float32 in [-1, 1] as a torch tensor.
        import torch
        arr = np.asarray(pcm, dtype=np.float32) / 32768.0
        tensor = torch.from_numpy(arr)
        return float(self._model(tensor, self.sample_rate).item())

    def is_voice(self, pcm: Sequence[int]) -> bool:
        return self.voice_probability(pcm) >= self.voice_prob_threshold

    def reset(self) -> None:
        """Clear internal hidden state between phrases (Silero is stateful)."""
        try:
            self._model.reset_states()
        except Exception as e:
            logger.warning("silero reset_states failed: %s", e)

    def cleanup(self) -> None:
        self._model = None
