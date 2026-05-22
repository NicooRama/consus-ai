"""Pre-generate Kokoro TTS audio clips for common assistant responses.

Run this once (and again whenever you change TTS_VOICE or add new phrases)
to avoid synthesizing the same canned response on every interaction.

Output: src/voice/assets/audio_cache/<slug>.wav  (16-bit PCM mono, 24 kHz)

Usage (from project root):
    python -m voice.scripts.build_audio_cache
    # or:
    python src/voice/scripts/build_audio_cache.py
"""
import os
import sys
import wave
from pathlib import Path

import numpy as np

# Make the parent of the `voice/` package importable so this script also works when
# run directly (not via -m). Resolves to whichever dir contains voice/, so the whole
# voice module is portable across projects.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from voice.tts.tts_kokoro import (  # noqa: E402
    CACHE_DIR,
    PHRASES,
    SAMPLERATE,
    KokoroTextToSpeech,
)


def save_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm_int16 = np.clip(samples * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm_int16.tobytes())


def main() -> int:
    configured_voice = os.getenv("TTS_VOICE", "").strip()
    voice = configured_voice if configured_voice and configured_voice != "default" else KokoroTextToSpeech.default_voice
    print(f"Loading Kokoro (voice={voice})...")
    tts = KokoroTextToSpeech(voice=voice)

    print(f"Writing {len(PHRASES)} clip(s) to {CACHE_DIR}")
    skipped = 0
    for slug, text in PHRASES.items():
        samples = tts.synthesize(text)
        if samples.size == 0:
            print(f"  [skip] {slug:18} (kokoro produced no audio for {text!r})")
            skipped += 1
            continue
        path = CACHE_DIR / f"{slug}.wav"
        save_wav(path, samples, SAMPLERATE)
        duration = samples.size / SAMPLERATE
        size_kb = path.stat().st_size / 1024
        print(f"  [ok]   {slug:18} {duration:4.2f}s  {size_kb:6.1f} KB  {text!r}")

    total = sum(p.stat().st_size for p in CACHE_DIR.glob("*.wav"))
    print(f"\nDone. {len(PHRASES) - skipped} clip(s), {total / 1024:.1f} KB total.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
