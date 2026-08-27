"""Modelos de las respuestas del MCP de Pokémon GO.

Sólo se modela lo que necesitan los UI blocks; el resto de los campos que
devuelven las tools se ignoran (`extra: "allow"`).
"""
from typing import List, Optional

from pydantic import BaseModel


class GoStats(BaseModel):
    model_config = {"extra": "allow"}
    attack: int
    defense: int
    stamina: int


class GoPokemonForm(BaseModel):
    model_config = {"extra": "allow"}
    formId: str
    name: str
    nameEs: Optional[str] = None
    # "base" | "regional" | "mega" | "variant" | ...
    formKind: Optional[str] = None
    dexNr: int
    types: List[str] = []
    stats: Optional[GoStats] = None

    @property
    def label(self) -> str:
        return self.nameEs or self.name


class CatchCp(BaseModel):
    """Los cuatro CP con los que puede salir la captura al ganar la raid."""

    model_config = {"extra": "allow"}
    min: int
    max: int
    minBoosted: int
    maxBoosted: int
    level: Optional[int] = None
    boostedLevel: Optional[int] = None
    ivFloor: Optional[int] = None


class BossCp(BaseModel):
    model_config = {"extra": "allow"}
    tier: Optional[str] = None
    tierLabel: Optional[str] = None
    cp: int


class RaidCatchCp(BaseModel):
    """Respuesta de `get_raid_catch_cp`.

    En una incursión mega `pokemon` es el jefe y `catchPokemon` es la forma que
    realmente se captura — `catchCp` corresponde a esta última.
    """

    model_config = {"extra": "allow"}
    resolved: bool = False
    pokemon: Optional[GoPokemonForm] = None
    catchPokemon: Optional[GoPokemonForm] = None
    catchCp: Optional[CatchCp] = None
    bossCp: Optional[BossCp] = None


class RaidBoss(BaseModel):
    """Un jefe de `get_current_raid_bosses.bosses`."""

    model_config = {"extra": "allow"}
    formId: str
    name: str
    nameEs: Optional[str] = None
    types: List[str] = []
    tier: Optional[str] = None
    tierLabel: Optional[str] = None
    shadow: bool = False
    shiny: bool = False
    catchCp: Optional[CatchCp] = None
    # Acá `bossCp` es el CP pelado del lobby, no el objeto de `get_raid_catch_cp`.
    bossCp: Optional[int] = None

    @property
    def label(self) -> str:
        return self.nameEs or self.name
