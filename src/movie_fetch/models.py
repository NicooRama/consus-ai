"""Modelos de las respuestas del MCP de movie-fetch.

Sólo se modela lo que necesitan los UI blocks; el resto de los campos que
devuelven las tools se ignoran (`extra: "allow"`).
"""
from typing import Literal, Optional

from pydantic import BaseModel


class TorrentResult(BaseModel):
    """Un resultado de `buscar`."""

    model_config = {"extra": "allow"}
    id: str
    nombre: str
    tamano_gb: float
    seeders: int
    fuente: Optional[str] = None


class Download(BaseModel):
    """Una descarga, tal como la devuelven `descargar` y `estado`."""

    model_config = {"extra": "allow"}
    hash: str
    nombre: str
    tipo: Literal["pelicula", "serie"] = "pelicula"
    # Viene como texto: "45.3%"
    progreso: str
    tamano_gb: float
    velocidad_mb_s: float = 0
    seeders: int = 0
    eta_min: Optional[int] = None
    estado_qbittorrent: str = ""
    organizado: bool = False
    destino: Optional[str] = None
    error: Optional[str] = None
    ya_existia: Optional[bool] = None

    @property
    def progress(self) -> float:
        try:
            return float(self.progreso.rstrip("%"))
        except ValueError:
            return 0.0
