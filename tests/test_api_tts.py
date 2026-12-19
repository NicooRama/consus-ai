import io
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from api.tts import markdown_to_speech, pcm24k_to_wav, resample_24k_to_16k


def test_markdown_is_flattened_for_speech():
    md = (
        "## Tu stock\n\n"
        "- **Café** molido: 5 unidades\n"
        "- Agua: 3 ([ver](https://example.com/agua))\n\n"
        "```json\n{\"a\": 1}\n```\n"
        "Listo"
    )
    assert markdown_to_speech(md) == "Tu stock. Café molido: 5 unidades. Agua: 3 (ver). Listo."


def test_empty_markdown_gives_empty_speech():
    assert markdown_to_speech("```\ncode only\n```\n\n---") == ""


def test_resample_keeps_duration_and_tone():
    rate_in, seconds, freq = 24000, 1.0, 1000
    t = np.arange(int(rate_in * seconds)) / rate_in
    tone = (np.sin(2 * np.pi * freq * t) * 10000).astype(np.int16)

    out = resample_24k_to_16k(tone)

    assert out.dtype == np.int16
    assert len(out) == 16000
    # The tone must survive at the same pitch and roughly the same level.
    spectrum = np.abs(np.fft.rfft(out[1000:-1000].astype(np.float64)))
    peak_hz = np.argmax(spectrum) * 16000 / (len(out) - 2000)
    assert abs(peak_hz - freq) < 5
    assert 8000 < np.max(np.abs(out[1000:-1000])) < 11000


@pytest.mark.parametrize("rate,frames", [(16000, 16000), (24000, 24000)])
def test_pcm_is_wrapped_as_mono_wav(rate, frames):
    pcm = np.zeros(24000, dtype=np.int16).tobytes()

    with wave.open(io.BytesIO(pcm24k_to_wav(pcm, rate))) as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == rate
        assert wav.getnframes() == frames


def test_unsupported_rate_is_rejected():
    with pytest.raises(ValueError):
        pcm24k_to_wav(b"\x00\x00", 8000)


def test_tts_request_speed_bounds():
    from pydantic import ValidationError

    from src.api.schemas import TTSRequest

    assert TTSRequest(text="hola").speed is None
    assert TTSRequest(text="hola", speed=1.3).speed == 1.3
    with pytest.raises(ValidationError):
        TTSRequest(text="hola", speed=3.0)
