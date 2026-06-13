import logging
from typing import Optional

from finance.models import (
    ArcaBillingParams,
    ArcaBillingQueryResult,
    ArcaBillingResult,
    MoneyRequestParams,
    MoneyRequestResult,
)

logger = logging.getLogger("finance-ai")


class MockFinanceService:
    _instance: Optional["MockFinanceService"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, *_args, **_kwargs):
        if getattr(self, "_initialized", False):
            return
        self._initialized = True

    async def health_check(self) -> bool:
        logger.info("[mock-finance] health_check → True")
        return True

    async def create_money_request(self, params: MoneyRequestParams, submit: bool) -> MoneyRequestResult:
        logger.info(
            "[mock-finance] create_money_request submit=%s payload=%s",
            submit,
            params.model_dump(),
        )
        if params.receive_amount == 500:
            return MoneyRequestResult(
                success=False,
                message="Mock failure triggered by receive_amount=500.",
            )
        return MoneyRequestResult(
            success=True,
            message=(
                f"Mock OK — pedido {'enviado a VELC' if submit else 'preparado'}: "
                f"{params.receive_amount} → {params.receive_type} a las {params.time} para {params.name}."
            ),
            confirmationUrl="https://velcfinanzas.com/mock-confirmation/abc123",
        )

    async def create_arca_billing(self, params: ArcaBillingParams, submit: bool) -> ArcaBillingResult:
        logger.info(
            "[mock-finance] create_arca_billing submit=%s payload=%s",
            submit,
            params.model_dump(),
        )
        if params.amount == 500:
            return ArcaBillingResult(
                success=False,
                message="Mock failure triggered by amount=500.",
            )
        return ArcaBillingResult(
            success=True,
            message=(
                f"Mock OK — factura {'emitida en ARCA' if submit else 'preparada'} "
                f"por ${params.amount}."
            ),
        )

    async def query_arca_billing(self) -> ArcaBillingQueryResult:
        logger.info("[mock-finance] query_arca_billing → 1234567.89")
        return ArcaBillingQueryResult(amount=1234567.89)
