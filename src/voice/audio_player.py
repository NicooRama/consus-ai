import logging
import threading

import numpy as np
import sounddevice as sd

logger = logging.getLogger("consus-ai")


class AudioPlayer:
    """Single source of truth for audio playback."""

    @staticmethod
    def play(audio: np.ndarray, samplerate: int = 24000) -> None:
        audio = np.asarray(audio, dtype=np.float32).reshape(-1, 1)
        remaining = audio.copy()
        done = threading.Event()

        def callback(outdata, frames, _time, _status):
            nonlocal remaining
            n = min(frames, len(remaining))
            outdata[:n] = remaining[:n]
            if n < frames:
                outdata[n:] = 0
            remaining = remaining[n:]
            if len(remaining) == 0:
                raise sd.CallbackStop()

        with sd.OutputStream(
            samplerate=samplerate,
            channels=1,
            dtype="float32",
            callback=callback,
            finished_callback=done.set,
        ):
            done.wait()
