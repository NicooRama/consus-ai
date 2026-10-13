"""Tests del adaptador local sobre `cancelar` del MCP de movie-fetch."""
import json

from langchain_core.tools import tool

from movie_fetch.tools import apply_local_overrides


def _fake_cancelar(calls: list):
    @tool
    async def cancelar(hash: str, borrar_archivos: bool = True) -> str:
        """Cancela una descarga."""
        calls.append({"hash": hash, "borrar_archivos": borrar_archivos})
        return json.dumps({"cancelado": "Interstellar", "archivos_borrados": borrar_archivos})

    return cancelar


async def test_cancelar_without_confirmation_does_not_reach_the_server():
    calls: list = []
    [wrapped] = apply_local_overrides([_fake_cancelar(calls)])

    result = json.loads(await wrapped.ainvoke({"hash": "abc", "user_confirmed": False}))

    assert result["success"] is False
    assert calls == []


async def test_cancelar_with_confirmation_forwards_to_the_server():
    calls: list = []
    [wrapped] = apply_local_overrides([_fake_cancelar(calls)])

    result = await wrapped.ainvoke({"hash": "abc", "user_confirmed": True, "borrar_archivos": False})

    assert json.loads(result)["cancelado"] == "Interstellar"
    assert calls == [{"hash": "abc", "borrar_archivos": False}]


def test_other_tools_pass_through_untouched():
    @tool
    async def buscar(nombre: str) -> str:
        """Busca."""
        return "[]"

    assert apply_local_overrides([buscar]) == [buscar]


def _fake_eliminar(calls: list):
    @tool
    async def eliminar(nombre: str, tipo: str, temporada: int | None = None, borrar_descarga: bool = True) -> str:
        """Elimina de Jellyfin."""
        calls.append({"nombre": nombre, "tipo": tipo, "temporada": temporada, "borrar_descarga": borrar_descarga})
        return json.dumps({"eliminado": nombre})

    return eliminar


async def test_eliminar_without_confirmation_does_not_reach_the_server():
    calls: list = []
    [wrapped] = apply_local_overrides([_fake_eliminar(calls)])

    result = json.loads(await wrapped.ainvoke({"nombre": "Dune", "tipo": "pelicula", "user_confirmed": False}))

    assert result["success"] is False
    assert calls == []


async def test_eliminar_with_confirmation_forwards_every_argument():
    calls: list = []
    [wrapped] = apply_local_overrides([_fake_eliminar(calls)])

    await wrapped.ainvoke({"nombre": "The Sopranos (1999)", "tipo": "serie", "temporada": 2, "user_confirmed": True})

    assert calls == [{"nombre": "The Sopranos (1999)", "tipo": "serie", "temporada": 2, "borrar_descarga": True}]
