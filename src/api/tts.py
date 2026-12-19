"""Text-to-speech for API clients that cannot speak on their own (e.g. the ESP32 panel).

The agent answers in markdown meant for a screen, so the text is flattened to plain
speech first. OpenAI returns 24 kHz PCM; it is resampled to the rate the client asks
for (16 kHz by default) because the ESP32 shares one I2S bus between mic and speaker,
so playback has to run at the microphone's rate.
"""
import io
import re
import wave

import numpy as np

OPENAI_PCM_RATE = 24000
SUPPORTED_RATES = (16000, 24000)
# OpenAI's speech endpoint rejects inputs over 4096 characters.
MAX_TTS_CHARS = 4096

_FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_BARE_URL = re.compile(r"https?://\S+")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+", re.MULTILINE)
_QUOTE = re.compile(r"^\s*>\s?", re.MULTILINE)
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}.*$", re.MULTILINE)
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|~~|`)")


def markdown_to_speech(text: str) -> str:
    """Flatten agent markdown into text that sounds natural when read aloud."""
    text = _FENCED_CODE.sub(" ", text)
    text = _IMAGE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = _BARE_URL.sub("", text)
    text = _TABLE_RULE.sub("", text)
    text = _HEADING.sub("", text)
    text = _QUOTE.sub("", text)
    text = _LIST_MARKER.sub("", text)
    text = _EMPHASIS.sub("", text)
    text = text.replace("|", ", ")
    # Each line becomes its own sentence so list items get a pause between them.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sentences = [
        line if line[-1] in ".!?:;,…" else f"{line}."
        for line in lines
    ]
    return re.sub(r"\s+", " ", " ".join(sentences)).strip()


def _lowpass_kernel(cutoff: float, numtaps: int = 63) -> np.ndarray:
    """Windowed-sinc low-pass FIR; cutoff is a fraction of the sample rate (0–0.5)."""
    n = np.arange(numtaps) - (numtaps - 1) / 2
    kernel = 2 * cutoff * np.sinc(2 * cutoff * n) * np.hamming(numtaps)
    return kernel / kernel.sum()


def resample_24k_to_16k(samples: np.ndarray) -> np.ndarray:
    """Polyphase 2/3 resample: upsample ×2 to 48 kHz, low-pass below 8 kHz, keep every 3rd."""
    if samples.size == 0:
        return samples.astype(np.int16)
    upsampled = np.zeros(samples.size * 2, dtype=np.float64)
    upsampled[::2] = samples
    # Gain of 2 compensates for the zeros inserted when upsampling.
    filtered = np.convolve(upsampled, _lowpass_kernel(7200 / 48000) * 2, mode="same")
    return np.clip(np.round(filtered[::3]), -32768, 32767).astype(np.int16)


def pcm24k_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    """Wrap OpenAI's 24 kHz s16le PCM in a mono WAV at the requested rate."""
    if sample_rate not in SUPPORTED_RATES:
        raise ValueError(f"sample_rate must be one of {SUPPORTED_RATES}")
    samples = np.frombuffer(pcm[: len(pcm) - len(pcm) % 2], dtype=np.int16)
    if sample_rate == 16000:
        samples = resample_24k_to_16k(samples)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(samples.astype("<i2").tobytes())
    return buf.getvalue()
