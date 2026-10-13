from typing import Any

from core.formatting import format_number
from dsl.models import UIBlock
from movie_fetch.models import Download, LibraryDeletion, LibraryItem, TorrentResult

_KIND_LABELS = {"pelicula": "Película", "serie": "Serie"}


def _items(payload: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
    return payload if isinstance(payload, list) else [payload]


def _decimal(value: float) -> str:
    """`format_number` sin ceros decimales de más: 45.3 -> "45,3" (no "45,30")."""
    formatted = format_number(value)
    return formatted.rstrip("0").rstrip(",") if "," in formatted else formatted


def _size(gb: float) -> str:
    return f"{_decimal(gb)} GB"


def _status_label(d: Download) -> str:
    if d.error:
        return "Error al organizarla"
    if d.organizado:
        return "Lista en Jellyfin"
    if d.progress >= 100:
        return "Descargada, organizándola…"
    state = d.estado_qbittorrent
    if state == "stalledDL" and d.seeders == 0:
        return "Sin fuentes"
    if state.startswith(("paused", "stopped")):
        return "En pausa"
    if state in ("metaDL", "queuedDL", "checkingDL", "allocating"):
        return "Preparando la descarga"
    return "Descargando"


def search_results_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        result = TorrentResult.model_validate(raw)
        detalle = [_size(result.tamano_gb), f"{format_number(result.seeders)} seeders"]
        if result.fuente:
            detalle.append(result.fuente)
        blocks.append(
            UIBlock(
                component="card",
                props={"title": result.nombre, "description": " · ".join(detalle)},
            )
        )
    return blocks


def downloads_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        d = Download.model_validate(raw)
        rows = [
            UIBlock(
                component="card-row",
                props={"title": f"{_decimal(d.progress)}%", "description": "Progreso"},
            ),
            UIBlock(
                component="card-row",
                props={"title": _size(d.tamano_gb), "description": "Tamaño"},
            ),
        ]
        if not d.organizado and d.progress < 100:
            rows.append(
                UIBlock(
                    component="card-row",
                    props={
                        "title": f"{_decimal(d.velocidad_mb_s)} MB/s",
                        "description": "Velocidad",
                    },
                )
            )
            if d.eta_min is not None:
                rows.append(
                    UIBlock(
                        component="card-row",
                        props={"title": f"{format_number(d.eta_min)} min", "description": "Tiempo restante"},
                    )
                )
        if d.error:
            rows.append(UIBlock(component="card-row", props={"title": d.error, "description": "Error"}))

        blocks.append(
            UIBlock(
                component="card",
                props={
                    "title": d.nombre,
                    "description": f"{_KIND_LABELS.get(d.tipo, d.tipo)} · {_status_label(d)}",
                    "items": rows,
                },
            )
        )
    return blocks


def _seasons_label(seasons: list[int]) -> str:
    if len(seasons) == 1:
        return "1 temporada"
    return f"{len(seasons)} temporadas"


def library_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        item = LibraryItem.model_validate(raw)
        detalle = [_KIND_LABELS.get(item.tipo, item.tipo)]
        if item.temporadas:
            detalle.append(_seasons_label(item.temporadas))
        detalle.append(_size(item.tamano_gb))
        blocks.append(
            UIBlock(component="card", props={"title": item.nombre, "description": " · ".join(detalle)})
        )
    return blocks


def library_deletion_to_ui_blocks(payload: list[dict[str, Any]] | dict[str, Any]) -> list[UIBlock]:
    blocks: list[UIBlock] = []
    for raw in _items(payload):
        d = LibraryDeletion.model_validate(raw)
        que = _KIND_LABELS.get(d.tipo, d.tipo)
        if d.temporada is not None:
            que = f"Temporada {d.temporada}"
        rows = [UIBlock(component="card-row", props={"title": _size(d.tamano_gb), "description": "Liberado de la biblioteca"})]
        rows += [
            UIBlock(component="card-row", props={"title": name, "description": "Descarga borrada"})
            for name in d.descargas_borradas
        ]
        blocks.append(
            UIBlock(
                component="card",
                props={"title": d.eliminado, "description": f"{que} · Eliminada de Jellyfin", "items": rows},
            )
        )
    return blocks


movie_fetch_ui_blocks = {
    "torrents_found": search_results_to_ui_blocks,
    "download_started": downloads_to_ui_blocks,
    "downloads_status": downloads_to_ui_blocks,
    "library_listed": library_to_ui_blocks,
    "library_item_deleted": library_deletion_to_ui_blocks,
}
