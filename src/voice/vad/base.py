import logging
from abc import ABC, abstractmethod
from typing import Sequence

logger = logging.getLogger("consus-ai")


class VADProvider(ABC):
    """Per-frame voice/non-voice classifier. Concrete subclasses fix `frame_length`,
    `sample_rate`, and `voice_prob_threshold`, and implement `voice_probability`."""

    name: str = "?"
    frame_length: int = 0
    sample_rate: int = 16000
    voice_prob_threshold: float = 0.5

    @abstractmethod
    def voice_probability(self, pcm: Sequence[int]) -> float:
        """Probability (or normalized score >=0) that `pcm` contains voice."""
        ...

    def is_voice(self, pcm: Sequence[int]) -> bool:
        return self.voice_probability(pcm) >= self.voice_prob_threshold

    def cleanup(self) -> None:
        """Release native resources, if any."""
        pass
