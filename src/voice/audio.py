import logging
from typing import Optional

import numpy as np
import sounddevice as sd
import speech_recognition as sr

logger = logging.getLogger("consus-ai")

SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2  # int16 = 2 bytes
CHANNELS = 1
CHUNK_DURATION = 0.05  # 50 ms
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION)
SILENCE_DURATION = 0.6 #1.0
MAX_PHRASE_DURATION = 15.0


def calibrate_threshold(duration_s: float = 1.0) -> int:
    """Sample ambient noise and return a usable silence threshold."""
    samples = int(duration_s * SAMPLE_RATE)
    rec = sd.rec(samples, samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16")
    sd.wait()
    ambient = int(np.abs(rec.flatten()).mean())
    threshold = max(ambient * 3, 200)
    logger.info("ambient noise floor=%d → silence threshold=%d", ambient, threshold)
    return threshold


def record_phrase(silence_threshold: int) -> Optional[sr.AudioData]:
    """Block until a phrase is detected and ends with silence; return AudioData or None."""
    chunks: list[np.ndarray] = []
    silent_chunks = 0
    silent_chunks_needed = int(SILENCE_DURATION / CHUNK_DURATION)
    max_chunks = int(MAX_PHRASE_DURATION / CHUNK_DURATION)
    speaking = False
    peak_energy = 0

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16") as stream:
        for _ in range(max_chunks):
            data, _ = stream.read(CHUNK_SIZE)
            chunk = data.flatten()
            energy = int(np.abs(chunk).mean())
            peak_energy = max(peak_energy, energy)

            if energy > silence_threshold:
                speaking = True
                silent_chunks = 0
                chunks.append(chunk)
            elif speaking:
                chunks.append(chunk)
                silent_chunks += 1
                if silent_chunks >= silent_chunks_needed:
                    break

    if not chunks:
        logger.info(
            "no phrase detected (peak energy=%d, threshold=%d)",
            peak_energy,
            silence_threshold,
        )
        return None

    logger.info("phrase captured: %d chunks, peak energy=%d", len(chunks), peak_energy)
    pcm = np.concatenate(chunks).tobytes()
    return sr.AudioData(pcm, SAMPLE_RATE, SAMPLE_WIDTH)
