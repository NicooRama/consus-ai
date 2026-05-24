import logging
from typing import Sequence

import numpy as np

from voice.core.audio import CHUNK_SIZE, SAMPLE_RATE, calibrate_threshold
from voice.vad.base import VADProvider

logger = logging.getLogger("consus-ai")


class EnergyVAD(VADProvider):
    """Legacy energy-threshold VAD. Calibrates against ambient noise on init."""

    name = "energy"
    frame_length = CHUNK_SIZE
    sample_rate = SAMPLE_RATE
    # Probability is reported as energy / silence_threshold, so 1.0 is the cutoff.
    voice_prob_threshold = 1.0

    def __init__(self, silence_threshold: int = 0):
        if silence_threshold <= 0:
            logger.info("calibrating ambient noise for energy VAD...")
            silence_threshold = calibrate_threshold(1.0)
        self.silence_threshold = max(1, silence_threshold)
        logger.info("energy VAD ready: silence_threshold=%d", self.silence_threshold)

    def voice_probability(self, pcm: Sequence[int]) -> float:
        energy = float(np.abs(np.asarray(pcm, dtype=np.int16)).mean())
        return energy / self.silence_threshold
