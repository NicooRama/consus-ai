import logging
from typing import Any, Optional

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


def record_phrase_vad(vad: Any) -> Optional[sr.AudioData]:
    """Block until a phrase is detected by VAD and ends with silence; return AudioData or None.

    `vad` must expose: frame_length, sample_rate, voice_probability(pcm), voice_prob_threshold.
    Optional: reset() — called once per phrase to clear stateful VAD models (e.g. Silero).
    """
    frame_length = vad.frame_length
    sample_rate = vad.sample_rate
    frames_per_sec = sample_rate / frame_length
    silent_frames_needed = max(1, int(SILENCE_DURATION * frames_per_sec))
    max_frames = int(MAX_PHRASE_DURATION * frames_per_sec)

    if hasattr(vad, "reset"):
        vad.reset()

    chunks: list[np.ndarray] = []
    silent_frames = 0
    speaking = False
    peak_prob = 0.0

    with sd.InputStream(
        samplerate=sample_rate,
        channels=CHANNELS,
        dtype="int16",
        blocksize=frame_length,
    ) as stream:
        for _ in range(max_frames):
            data, _ = stream.read(frame_length)
            frame = data.flatten()
            prob = vad.voice_probability(frame.tolist())
            peak_prob = max(peak_prob, prob)
            is_voice = prob >= vad.voice_prob_threshold

            if is_voice:
                speaking = True
                silent_frames = 0
                chunks.append(frame)
            elif speaking:
                chunks.append(frame)  # keep trailing silence for a natural cut
                silent_frames += 1
                if silent_frames >= silent_frames_needed:
                    break

    if not chunks:
        logger.info("no phrase detected by VAD (peak p(voice)=%.2f)", peak_prob)
        return None

    logger.info("phrase captured via VAD: %d frames, peak p(voice)=%.2f", len(chunks), peak_prob)
    pcm = np.concatenate(chunks).tobytes()
    return sr.AudioData(pcm, sample_rate, SAMPLE_WIDTH)
