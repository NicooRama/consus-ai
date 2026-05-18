import logging
from typing import Optional

from core.api_client import ApiClient
from power_sandwiches.models import SandwichesRequest, SandwichesResponse

logger = logging.getLogger("power-sandwiches-ai")


class PowerSandwichesService:
    _instance: Optional["PowerSandwichesService"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, base_url: str, api_key: Optional[str] = None):
        if getattr(self, "_initialized", False):
            return
        self.api = ApiClient(base_url, api_key, logger_name="power-sandwiches-ai", timeout=30.0)
        self._initialized = True

    async def health_check(self) -> bool:
        return await self.api.health("/")

    async def create_sandwiches(self, request: SandwichesRequest) -> SandwichesResponse:
        body = request.model_dump(exclude_none=True)
        data = await self.api.post("/sandwiches", json=body, timeout=30.0)
        result = SandwichesResponse(**data)
        logger.info("Generated %d sandwich(es) for powers=%s", result.count, body.get("powers"))
        return result
