from typing import Any

from pydantic import BaseModel


class UIBlock(BaseModel):
    component: str  # 'text' | 'markdown' | 'etc'
    props: dict[str, Any]


class PartialResponse(BaseModel):
    blocks: list[UIBlock]