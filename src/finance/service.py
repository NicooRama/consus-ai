import logging
from typing import Optional
import httpx

from finance.models import MoneyRequestParams, MoneyRequestResult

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
        self.base_url = base_url
        self.headers = {
            "Content-Type": "application/json",
            **({"x-api-key": api_key} if api_key else {})
        }
        self._initialized = True

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(verify=False) as client:
                response = await client.get(f"{self.base_url}/api/health")
                response.raise_for_status()
                return True
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False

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
        logger.info(f"Creating velc request submit={submit} payload={payload}")
        async with httpx.AsyncClient(verify=False, timeout=300.0) as client:
            response = await client.post(
                f"{self.base_url}/api/velc/request",
                json=payload,
                headers=self.headers,
            )
            response.raise_for_status()
            data = response.json()
            logger.info(f"Velc request response: {data}")
            return MoneyRequestResult(**data)
