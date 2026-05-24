"""Unit tests for PokeCollectionToolkit.

These tests don't hit the network: PokeCollectionService is mocked at the
fixture level. They focus on toolkit-level filtering/delegation behavior.
"""
from unittest.mock import AsyncMock

import pytest

from poke_collection.models import Pokeball, Pokemon, PokemonImage, PokemonPokeballs
from poke_collection.service import PokeCollectionService
from poke_collection.tools import PokeCollectionToolkit


@pytest.fixture
def sample_pokeballs():
    return [
        PokemonPokeballs(
            _id="pkb-pikachu-normal",
            pokemonId=25,
            gender="male",
            variant="normal",
            formName="pikachu",
            pokeballKeys=["pokeball", "greatball"],
        ),
        PokemonPokeballs(
            _id="pkb-pikachu-shiny",
            pokemonId=25,
            gender="female",
            variant="shiny",
            formName="pikachu",
            pokeballKeys=["ultraball", "masterball"],
        ),
        PokemonPokeballs(
            _id="pkb-charmander",
            pokemonId=4,
            gender=None,
            variant="normal",
            formName="charmander",
            pokeballKeys=["pokeball"],
        ),
    ]


@pytest.fixture
def sample_pokeball_catalog():
    return [
        Pokeball(name="Poké Ball", key="pokeball", image=""),
        Pokeball(name="Great Ball", key="greatball", image=""),
        Pokeball(name="Ultra Ball", key="ultraball", image=""),
        Pokeball(name="Master Ball", key="masterball", image=""),
    ]


@pytest.fixture
def sample_pokemons():
    return [
        Pokemon(
            id=25,
            number=25,
            name="Pikachu",
            specieId=25,
            evolutionChainId=10,
            generation=1,
            image=PokemonImage(normal="pikachu.png", shiny="pikachu-shiny.png"),
            hasFemaleVariant=True,
            gender="male",
            forms=[],
            isMega=False,
            isGigantamax=False,
        ),
        Pokemon(
            id=4,
            number=4,
            name="Charmander",
            specieId=4,
            evolutionChainId=2,
            generation=1,
            image=PokemonImage(normal="charmander.png", shiny="charmander-shiny.png"),
            hasFemaleVariant=False,
            gender="male",
            forms=[],
            isMega=False,
            isGigantamax=False,
        ),
    ]


@pytest.fixture
def mock_service(sample_pokeballs, sample_pokemons, sample_pokeball_catalog):
    service = AsyncMock(spec=PokeCollectionService)
    service.list_pokemon_pokeballs = AsyncMock(return_value=sample_pokeballs)
    service.list_pokemons = AsyncMock(return_value=sample_pokemons)
    service.list_pokeballs = AsyncMock(return_value=sample_pokeball_catalog)
    return service


@pytest.fixture
def toolkit(mock_service):
    return PokeCollectionToolkit(mock_service)


def _get_tool(toolkit, name):
    return next(t for t in toolkit.get_tools() if t.name == name)


# ---------- get_tools ----------

def test_get_tools_exposes_search_tool(toolkit):
    tool_names = [t.name for t in toolkit.get_tools()]
    assert "search_best_pokeball_for_pokemon" in tool_names


def test_get_tools_returns_callable_tools(toolkit):
    for t in toolkit.get_tools():
        assert hasattr(t, "ainvoke"), f"{t.name} should be a langchain tool"


# ---------- search_best_pokeball_for_pokemon ----------

async def test_search_returns_match_for_known_pokemon(toolkit, mock_service):
    tool = _get_tool(toolkit, "search_best_pokeball_for_pokemon")

    result = await tool.ainvoke({"pokemon_form_name": "pikachu", "variant": "normal"})

    mock_service.list_pokemon_pokeballs.assert_awaited()
    assert len(result) == 1
    assert result[0].form == "pikachu"
    assert result[0].variant == "normal"
    assert any(pb.key == "pokeball" for pb in result[0].pokeballs)


async def test_search_filters_by_variant(toolkit):
    tool = _get_tool(toolkit, "search_best_pokeball_for_pokemon")

    result = await tool.ainvoke({"pokemon_form_name": "pikachu", "variant": "shiny"})

    assert len(result) == 1
    assert result[0].variant == "shiny"
    assert any(pb.key == "ultraball" for pb in result[0].pokeballs)


async def test_search_is_case_insensitive_on_form_name(toolkit):
    tool = _get_tool(toolkit, "search_best_pokeball_for_pokemon")

    result = await tool.ainvoke({"pokemon_form_name": "PIKACHU", "variant": "normal"})

    assert len(result) == 1
    assert result[0].form == "pikachu"


async def test_search_defaults_to_normal_variant(toolkit):
    tool = _get_tool(toolkit, "search_best_pokeball_for_pokemon")

    result = await tool.ainvoke({"pokemon_form_name": "pikachu"})

    assert result, "Default variant should still match the normal pikachu entry"
    assert all(x.variant == "normal" for x in result)


async def test_search_returns_empty_when_no_match(toolkit):
    tool = _get_tool(toolkit, "search_best_pokeball_for_pokemon")

    result = await tool.ainvoke({"pokemon_form_name": "mewthree", "variant": "normal"})

    assert result == []


async def test_search_returns_empty_when_variant_mismatch(toolkit):
    tool = _get_tool(toolkit, "search_best_pokeball_for_pokemon")

    result = await tool.ainvoke({"pokemon_form_name": "charmander", "variant": "shiny"})

    assert result == []


# ---------- list_pokemon_pokeballs ----------

async def test_list_pokemon_pokeballs_delegates_to_service(toolkit, mock_service, sample_pokeballs):
    result = await toolkit.list_pokemon_pokeballs()

    mock_service.list_pokemon_pokeballs.assert_awaited_once()
    assert result == sample_pokeballs
