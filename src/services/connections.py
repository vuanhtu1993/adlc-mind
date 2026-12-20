"""External infrastructure connection normalization and health checks."""

from __future__ import annotations

from collections.abc import Mapping
import os
from typing import Literal

try:
    import redis
except ModuleNotFoundError:  # Why: Airflow worker uses normalize_postgres_uri without needing redis client
    redis = None  # type: ignore[assignment]
from sqlalchemy import create_engine, text

HealthStatus = Literal["ok", "error"]


def normalize_postgres_uri(uri: str) -> str:
    """Normalize legacy ``postgres://`` URIs to ``postgresql://`` for SQLAlchemy 2.x.

    Why: Managed Postgres providers (e.g., Supabase, Neon, Render, Heroku) often issue
    ``postgres://`` connection strings, which SQLAlchemy 2.x rejects unless rewritten
    to ``postgresql://``.
    """
    cleaned = uri.strip()
    for prefix in ("postgres://", "postgresql://", "postgresql+psycopg://"):
        if cleaned.startswith(prefix):
            # Why: SQLAlchemy 2.1 defaults bare postgresql:// to psycopg v3, while
            # jamwithai ships psycopg2-binary; pinning postgresql+psycopg2:// works
            # on both SQLAlchemy 2.0 (Docker) and 2.1 (local venv).
            return "postgresql+psycopg2://" + cleaned[len(prefix) :]
    return cleaned


def get_langfuse_host(env: Mapping[str, str] | None = None) -> str | None:
    """Resolve the configured Langfuse host URL, preferring ``LANGFUSE_BASE_URL``."""
    source = os.environ if env is None else env
    for key in ("LANGFUSE_BASE_URL", "LANGFUSE_HOST"):
        value = (source.get(key) or "").strip()
        if value:
            return value
    return None


def check_postgres_health(
    uri: str | None = None,
    timeout_seconds: float = 3.0,
) -> HealthStatus:
    """Run a lightweight ``SELECT 1`` ping against external PostgreSQL.

    Why: Returns strictly ``"ok"`` or ``"error"`` so connection exceptions (which
    frequently embed credentials or hostnames) can never leak to API callers.
    """
    raw_uri = (uri if uri is not None else os.environ.get("POSTGRESQL_URI", "")).strip()
    if not raw_uri:
        return "error"

    engine = None
    try:
        normalized = normalize_postgres_uri(raw_uri)
        engine = create_engine(
            normalized,
            connect_args={"connect_timeout": max(1, int(timeout_seconds))},
            pool_pre_ping=True,
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "error"
    finally:
        if engine is not None:
            try:
                engine.dispose()
            except Exception:
                pass


def check_redis_health(
    url: str | None = None,
    timeout_seconds: float = 3.0,
) -> HealthStatus:
    """Run a lightweight ``PING`` against external Redis.

    Why: Returns strictly ``"ok"`` or ``"error"`` so credentials in ``REDIS_URL``
    are never exposed in error responses.
    """
    raw_url = (url if url is not None else os.environ.get("REDIS_URL", "")).strip()
    if not raw_url or redis is None:
        return "error"

    client = None
    try:
        client = redis.from_url(
            raw_url,
            socket_connect_timeout=timeout_seconds,
            socket_timeout=timeout_seconds,
        )
        return "ok" if client.ping() else "error"
    except Exception:
        return "error"
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

