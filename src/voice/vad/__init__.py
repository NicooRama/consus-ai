import logging
from typing import Callable

from core.config import config
from voice.vad.base import VADProvider

logger = logging.getLogger("consus-ai")


def _build_silero() -> VADProvider:
    from voice.vad.silero import SileroVAD
    return SileroVAD(voice_prob_threshold=config.silero["voice_prob_threshold"])


def _build_cobra() -> VADProvider:
    from voice.vad.cobra import CobraVAD
    return CobraVAD(
        access_key=config.porcupine["access_key"],
        voice_prob_threshold=config.cobra["voice_prob_threshold"],
    )


def _build_energy() -> VADProvider:
    from voice.vad.energy import EnergyVAD
    return EnergyVAD()


_PROVIDERS: dict[str, Callable[[], VADProvider]] = {
    "silero": _build_silero,
    "cobra": _build_cobra,
    "energy": _build_energy,
}


def build_vad(provider: str = "") -> VADProvider:
    """Build the VAD configured via `provider` (or `config.vad_engine` if blank)."""
    key = (provider or config.vad_engine).lower()
    if key not in _PROVIDERS:
        raise ValueError(f"unknown VAD provider {key!r} — valid: {sorted(_PROVIDERS)}")
    vad = _PROVIDERS[key]()
    logger.info("VAD provider built: %s", vad.name)
    return vad


__all__ = ["VADProvider", "build_vad"]
