"""FastAPI endpoints for dual-provider LLM smoke testing and external infra health."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.services.connections import (
    HealthStatus,
    check_postgres_health,
    check_redis_health,
    get_langfuse_host,
)
from src.services.llm.provider import LLMClient, LLMConfig, LLMProviderError

router = APIRouter(prefix="/api/v1", tags=["LLM Smoke & Infra"])


class SmokeRequest(BaseModel):
    """Request payload for ``POST /api/v1/llm/smoke``."""

    prompt: str = Field(..., min_length=1)
    provider: Literal["hive", "stu"] | None = None
    thinking: bool = False


class SmokeResponse(BaseModel):
    """Normalized response payload for ``POST /api/v1/llm/smoke``."""

    provider: str
    model: str
    content: str
    usage: dict[str, int]


class InfraHealthResponse(BaseModel):
    """Sanitized connectivity status for external infrastructure services."""

    postgres: HealthStatus
    redis: HealthStatus
    langfuse_host_configured: bool


def get_llm_client_factory() -> Callable[[str | None], Any]:
    """FastAPI dependency returning a factory that builds an ``LLMClient`` per provider."""

    def _factory(provider: str | None) -> LLMClient:
        config = LLMConfig.from_env(provider=provider)
        return LLMClient(config)

    return _factory


@router.post("/llm/smoke", response_model=SmokeResponse)
def llm_smoke_test(
    payload: SmokeRequest,
    client_factory: Callable[[str | None], Any] = Depends(get_llm_client_factory),
) -> SmokeResponse:
    """Execute a single-turn completion against the selected LLM provider (``hive`` or ``stu``)."""
    try:
        client = client_factory(payload.provider)
        result = client.complete(
            messages=[{"role": "user", "content": payload.prompt}],
            thinking=payload.thinking,
        )
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return SmokeResponse(
        provider=result.provider,
        model=result.model,
        content=result.content,
        usage=result.usage,
    )


@router.get("/infra/health", response_model=InfraHealthResponse)
def infra_health() -> InfraHealthResponse:
    """Report external Postgres, Redis, and Langfuse configuration health without leaking secrets."""
    return InfraHealthResponse(
        postgres=check_postgres_health(),
        redis=check_redis_health(),
        langfuse_host_configured=bool(get_langfuse_host()),
    )

