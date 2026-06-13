import logging
from typing import Optional

from core.api_client import ApiClient
from finance.models import (
    ArcaBillingParams,
    ArcaBillingQueryResult,
    ArcaBillingResult,
    MoneyRequestParams,
    MoneyRequestResult,
)

logger = logging.getLogger("finance-ai")


class FinanceService:
    _instance: Optional["FinanceService"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, base_url: str, api_key: Optional[str] = None):
        if getattr(self, "_initialized", False):
            return
        self.api = ApiClient(base_url, api_key, logger_name="finance-ai")
        self._initialized = True

    async def health_check(self) -> bool:
        return await self.api.health()

    async def create_money_request(self, params: MoneyRequestParams, submit: bool) -> MoneyRequestResult:
        payload = {
            "receiveAmount": params.receive_amount,
            "receiveType": params.receive_type,
            "name": params.name,
            "mail": params.mail,
            "phone": params.phone,
            "time": params.time,
            "submit": submit,
        }
        data = await self.api.post("/api/velc/request", json=payload, timeout=300.0)
        return MoneyRequestResult(**data)

    async def create_arca_billing(self, params: ArcaBillingParams, submit: bool) -> ArcaBillingResult:
        payload = {
            "amount": params.amount,
            "submit": submit,
        }
        data = await self.api.post("/api/arca/billing", json=payload, timeout=300.0)
        return ArcaBillingResult(**data)

    async def query_arca_billing(self) -> ArcaBillingQueryResult:
        data = await self.api.get("/api/arca/billing", timeout=300.0)
        return ArcaBillingQueryResult(**data)
