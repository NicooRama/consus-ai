from typing import List, Literal, Optional, Union

from pydantic import BaseModel, Field


MealPowerName = Literal[
    "Egg",
    "Catching",
    "Exp. Point",
    "Item",
    "Raid",
    "Sparkling",
    "Title",
    "Humungo",
    "Teensy",
    "Encounter",
]

TypeName = Literal[
    "Normal",
    "Fighting",
    "Flying",
    "Poison",
    "Ground",
    "Rock",
    "Bug",
    "Ghost",
    "Steel",
    "Fire",
    "Water",
    "Grass",
    "Electric",
    "Psychic",
    "Ice",
    "Dragon",
    "Dark",
    "Fairy",
    "All",
]


class TargetPowerInput(BaseModel):
    mealPower: Union[MealPowerName, int]
    type: Union[TypeName, int]
    level: int = Field(ge=1, le=3)


class ResultPower(BaseModel):
    mealPower: Optional[MealPowerName] = None
    mealPowerIndex: Optional[int] = None
    type: Optional[TypeName] = None
    typeIndex: int
    level: int


class IngredientTally(BaseModel):
    id: str
    name: str
    image: Optional[str] = None
    count: int


class Sandwich(BaseModel):
    image: Optional[str] = None
    fillings: List[IngredientTally]
    condiments: List[IngredientTally]
    powers: List[ResultPower]
    requiredPieceDrops: List[IngredientTally] = Field(default_factory=list)
    optionalPieceDrops: List[IngredientTally] = Field(default_factory=list)
    score: float


class SandwichesRequest(BaseModel):
    powers: List[TargetPowerInput] = Field(min_length=1, max_length=3)
    multiplayer: Optional[bool] = False
    noHerba: Optional[bool] = False


class SandwichesResponse(BaseModel):
    count: int
    sandwiches: List[Sandwich]


class Recipe(BaseModel):
    """Receta oficial de Scarlet/Violet devuelta por `find_recipes`."""

    number: Optional[str] = None
    name: str
    fillings: List[IngredientTally]
    condiments: List[IngredientTally]
    powers: List[ResultPower]
    imagePath: Optional[str] = None
    gameLocation: Optional[str] = None
    score: Optional[float] = None
