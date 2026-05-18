"""Shared async HTTP client with automatic request/response logging.

One `ApiClient` instance per upstream backend (stockear, finance, poke-
collection, ...). Every call goes through `_request`, which is the single
place where logging happens — services no longer touch `raise_for_status`
or `.json()` themselves.

Lifecycle: each call opens and closes its own `httpx.AsyncClient`. No
shutdown hook required (matches the previous per-call pattern). If we ever
need connection pooling, swap the body of `_request` to use a long-lived
client without changing any caller.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Mapping, Optional

import httpx

DEFAULT_TIMEOUT = 30.0


class ApiClient:
    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        *,
        logger_name: str = "consus-ai",
        timeout: float = DEFAULT_TIMEOUT,
        verify: bool = False,
        extra_headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._logger = logging.getLogger(logger_name)
        self._default_timeout = timeout
        self._verify = verify
        self._headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            self._headers["x-api-key"] = api_key
        if extra_headers:
            self._headers.update(extra_headers)

    # ----- JSON helpers (most common path) -----
    async def get(
        self,
        path: str,
        *,
        params: Any = None,
        timeout: Optional[float] = None,
    ) -> Any:
        response = await self._request("GET", path, params=params, timeout=timeout)
        return response.json()

    async def post(
        self,
        path: str,
        *,
        json: Any = None,
        timeout: Optional[float] = None,
    ) -> Any:
        response = await self._request("POST", path, json=json, timeout=timeout)
        return response.json()

    async def patch(
        self,
        path: str,
        *,
        json: Any = None,
        timeout: Optional[float] = None,
    ) -> Any:
        response = await self._request("PATCH", path, json=json, timeout=timeout)
        return response.json()

    async def delete(self, path: str, *, timeout: Optional[float] = None) -> Any:
        response = await self._request("DELETE", path, timeout=timeout)
        return response.json()

    # ----- Lower-level escape hatch (no .json() parsing) -----
    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Any = None,
        json: Any = None,
        timeout: Optional[float] = None,
    ) -> httpx.Response:
        return await self._request(method, path, params=params, json=json, timeout=timeout)

    # ----- Convenience: health probe -----
    async def health(self, path: str = "/api/health") -> bool:
        try:
            await self._request("GET", path)
            return True
        except Exception:
            return False

    # ----- Internal: the single point where logging happens -----
    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Any = None,
        json: Any = None,
        timeout: Optional[float] = None,
    ) -> httpx.Response:
        full = f"{self.base_url}{path}"
        extras: list[str] = []
        if params:
            extras.append(f"params={params}")
        if json is not None:
            extras.append(f"body={json}")
        suffix = (" " + " ".join(extras)) if extras else ""
        self._logger.info("%s %s%s", method, full, suffix)

        start = time.perf_counter()
        request_kwargs: dict[str, Any] = {}
        if params is not None:
            request_kwargs["params"] = params
        if json is not None:
            request_kwargs["json"] = json

        try:
            async with httpx.AsyncClient(
                headers=self._headers,
                verify=self._verify,
                timeout=timeout if timeout is not None else self._default_timeout,
            ) as client:
                response = await client.request(method, full, **request_kwargs)
        except Exception as e:
            took = (time.perf_counter() - start) * 1000
            self._logger.error("%s %s failed after %.0fms: %s", method, full, took, e)
            raise

        took = (time.perf_counter() - start) * 1000
        self._logger.info("%s %s → %d (%.0fms)", method, full, response.status_code, took)
        try:
            response.raise_for_status()
        except Exception as e:
            self._logger.error(
                "%s %s raised: %s body=%s",
                method,
                full,
                e,
                response.text[:500],
            )
            raise
        return response
