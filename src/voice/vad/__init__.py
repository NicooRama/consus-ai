import logging
from typing import Callable

from voice.config import VoiceConfig
from voice.vad.base import VADProvider

logger = logging.getLogger("consus-ai")


def _build_silero(cfg: VoiceConfig) -> VADProvider:
    from voice.vad.silero import SileroVAD
    return SileroVAD(voice_prob_threshold=cfg.silero_voice_prob_threshold)


def _build_cobra(cfg: VoiceConfig) -> VADProvider:
    from voice.vad.cobra import CobraVAD
    return CobraVAD(
        access_key=cfg.porcupine_access_key,
        voice_prob_threshold=cfg.cobra_voice_prob_threshold,
    )


def _build_energy(cfg: VoiceConfig) -> VADProvider:
    from voice.vad.energy import EnergyVAD
    return EnergyVAD()


_PROVIDERS: dict[str, Callable[[VoiceConfig], VADProvider]] = {
    "silero": _build_silero,
    "cobra": _build_cobra,
    "energy": _build_energy,
}


def build_vad(cfg: VoiceConfig, provider: str = "") -> VADProvider:
    """Build the VAD configured via `provider` (or `cfg.vad_engine` if blank)."""
    key = (provider or cfg.vad_engine).lower()
    if key not in _PROVIDERS:
        raise ValueError(f"unknown VAD provider {key!r} — valid: {sorted(_PROVIDERS)}")
    vad = _PROVIDERS[key](cfg)
    logger.info("VAD provider built: %s", vad.name)
    return vad


__all__ = ["VADProvider", "build_vad"]
