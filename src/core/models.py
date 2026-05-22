from pydantic import BaseModel
from typing import Any


class SemanticEvent(BaseModel):
    source: str
    type: str
    payload: dict[str, Any] | list[dict[str, Any]]


class SemanticEventsList(BaseModel):
    events: list[SemanticEvent]