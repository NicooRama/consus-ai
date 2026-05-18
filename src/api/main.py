import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from typing import Optional

from fastapi import FastAPI, Header, Request
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as chat_router
from core.cache import check_redis
from core.checkpointer import build_checkpointer
from core.config import config
from core.langfuse_client import flush as langfuse_flush, startup_check as langfuse_startup_check
from core.mongo import check_mongo, close_mongo
from stockear.service import StockearService
from supervisor.agent import supervisor_agent

logger = logging.getLogger("consus-ai")


def _setup_logging() -> None:
    log_path = Path(__file__).resolve().parents[2] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, mode="a", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    logger.info("API starting — checking Redis cache...")
    redis_alive = await check_redis()
    app.state.redis_alive = redis_alive
    if redis_alive:
        logger.info("Redis cache online")
    elif config.redis["url"]:
        logger.warning("Redis configured but unreachable — running without cache")
    logger.info("Checking MongoDB...")
    mongo_alive = await check_mongo()
    app.state.mongo_alive = mongo_alive
    if mongo_alive:
        logger.info("MongoDB online")
    elif config.mongo["url"]:
        logger.warning("MongoDB configured but unreachable — running without persistence")
    langfuse_status = langfuse_startup_check()
    logger.info("Langfuse: %s", langfuse_status)
    logger.info("Building supervisor agent...")
    checkpointer, mongo_checkpoint_client = build_checkpointer()
    app.state.mongo_checkpoint_client = mongo_checkpoint_client
    app.state.supervisor = await supervisor_agent(
        response_mode="markdown", checkpointer=checkpointer
    )
    logger.info("API ready")
    yield
    logger.info("API shutting down")
    langfuse_flush()
    await close_mongo()
    if mongo_checkpoint_client is not None:
        try:
            mongo_checkpoint_client.close()
        except Exception as e:
            logger.warning("Mongo checkpoint client close failed: %s", e)


app = FastAPI(
    title="Consus AI",
    version="0.1.0",
    lifespan=lifespan,
    root_path=config.api["base_path"],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

app.include_router(chat_router)


@app.get("/health")
async def health(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> dict:
    # Request API key (informational — /health does not require auth)
    if not config.api["key"]:
        request_api_key = "server_not_configured"
    elif x_api_key is None:
        request_api_key = "missing"
    elif x_api_key == config.api["key"]:
        request_api_key = "valid"
    else:
        request_api_key = "invalid"

    # Stockear backend reachability
    try:
        service = StockearService(
            base_url=config.stockear["base_url"],
            api_key=config.stockear["api_key"],
        )
        stockear_alive = await service.health_check()
    except Exception as e:
        logger.warning("stockear health check failed: %s", e)
        stockear_alive = False

    openai_configured = bool(config.openai_api_key)
    supervisor_loaded = (
        hasattr(request.app.state, "supervisor")
        and request.app.state.supervisor is not None
    )
    server_api_key_configured = bool(config.api["key"])

    # Redis is optional; report status but don't include in critical_ok.
    if not config.redis["url"]:
        redis_status = "disabled"
    else:
        redis_status = "alive" if await check_redis() else "unreachable"

    # Mongo is optional; same treatment as Redis.
    if not config.mongo["url"]:
        mongo_status = "disabled"
    else:
        mongo_status = "alive" if await check_mongo() else "unreachable"

    critical_ok = (
        openai_configured
        and supervisor_loaded
        and stockear_alive
        and server_api_key_configured
    )

    return {
        "status": "ok" if critical_ok else "degraded",
        "checks": {
            "request_api_key": request_api_key,
            "server_api_key_configured": server_api_key_configured,
            "openai_api_key_configured": openai_configured,
            "supervisor_loaded": supervisor_loaded,
            "stockear_backend": "alive" if stockear_alive else "unreachable",
            "redis_cache": redis_status,
            "mongo": mongo_status,
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=config.api["host"],
        port=config.api["port"],
        root_path=config.api["base_path"],
    )
