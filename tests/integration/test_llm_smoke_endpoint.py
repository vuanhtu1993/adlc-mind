from fastapi.testclient import TestClient

from src.main import app
from src.routers import llm_smoke
from src.routers.llm_smoke import get_llm_client_factory
from src.services.connections import (
    check_postgres_health,
    check_redis_health,
    get_langfuse_host,
    normalize_postgres_uri,
)
from src.services.llm.provider import LLMProviderError, LLMResponse


class _StubClient:
    def __init__(self, provider: str):
        self.provider = provider
        self.last_thinking = None

    def complete(self, messages, thinking=None, tools=None, temperature=None, max_tokens=1024):
        self.last_thinking = thinking
        return LLMResponse(
            content=f"{self.provider}:{messages[-1]['content']}",
            reasoning_content=None,
            tool_calls=[],
            model="test-model",
            provider=self.provider,
            usage={"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
        )


class _FailingClient:
    def complete(self, messages, thinking=None, tools=None, temperature=None, max_tokens=1024):
        raise LLMProviderError("upstream timeout")


def test_normalize_postgres_uri_and_langfuse_host():
    assert normalize_postgres_uri("postgres://user:pass@host:5432/db") == "postgresql+psycopg2://user:pass@host:5432/db"
    assert normalize_postgres_uri("postgresql://user:pass@host:5432/db") == "postgresql+psycopg2://user:pass@host:5432/db"
    assert (
        normalize_postgres_uri("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg2://user:pass@host:5432/db"
    )
    assert get_langfuse_host({"LANGFUSE_BASE_URL": "https://cloud.langfuse.com"}) == "https://cloud.langfuse.com"
    assert get_langfuse_host({"LANGFUSE_HOST": "https://us.cloud.langfuse.com"}) == "https://us.cloud.langfuse.com"
    assert (
        get_langfuse_host(
            {
                "LANGFUSE_BASE_URL": "https://primary.langfuse.com",
                "LANGFUSE_HOST": "https://fallback.langfuse.com",
            }
        )
        == "https://primary.langfuse.com"
    )
    assert get_langfuse_host({}) is None


def test_smoke_endpoint_supports_switching_hive_and_stu():
    app.dependency_overrides[get_llm_client_factory] = lambda: (lambda p: _StubClient(p or "hive"))
    try:
        client = TestClient(app)
        r1 = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "hive"})
        r2 = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "stu", "thinking": True})
        assert r1.status_code == 200
        assert r1.json() == {
            "provider": "hive",
            "model": "test-model",
            "content": "hive:ping",
            "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8},
        }
        assert r2.status_code == 200
        assert r2.json()["provider"] == "stu"
        assert r2.json()["content"] == "stu:ping"
    finally:
        app.dependency_overrides.clear()


def test_smoke_endpoint_returns_502_on_provider_error():
    app.dependency_overrides[get_llm_client_factory] = lambda: (lambda _p: _FailingClient())
    try:
        client = TestClient(app)
        res = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "hive"})
        assert res.status_code == 502
        assert "upstream timeout" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_smoke_endpoint_returns_500_on_config_value_error():
    def _broken_factory(_p):
        raise ValueError("Missing required environment variable(s) for hive provider: HIVE_API_KEY")

    app.dependency_overrides[get_llm_client_factory] = lambda: _broken_factory
    try:
        client = TestClient(app)
        res = client.post("/api/v1/llm/smoke", json={"prompt": "ping", "provider": "hive"})
        assert res.status_code == 500
        assert "HIVE_API_KEY" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint_is_always_available():
    client = TestClient(app)
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] in {"ok", "degraded"}


def test_ping_health_check_marks_ollama_optional_for_external_llm(monkeypatch):
    import asyncio
    import sys
    from contextlib import contextmanager
    from types import SimpleNamespace

    monkeypatch.setenv("LLM_PROVIDER", "hive")
    if "src.dependencies" not in sys.modules:
        monkeypatch.setitem(
            sys.modules,
            "src.dependencies",
            SimpleNamespace(DatabaseDep=object, OpenSearchDep=object, SettingsDep=object),
        )
    from src.routers import ping

    class _FakeSession:
        def execute(self, _stmt):
            return 1

    class _FakeDB:
        @contextmanager
        def get_session(self):
            yield _FakeSession()

    class _FakeOS:
        def health_check(self):
            return True

        def get_index_stats(self):
            return {"index_name": "arxiv-papers", "document_count": 0}

    fake_settings = SimpleNamespace(app_version="0.1.0", environment="development", service_name="rag-api")
    result = asyncio.run(ping.health_check(fake_settings, _FakeDB(), _FakeOS()))
    assert result.status == "ok"
    assert result.services["database"].status == "healthy"
    assert result.services["opensearch"].status == "healthy"
    assert result.services["ollama"].status == "optional"


def test_infra_health_endpoint_reports_ok_and_error_without_leaking_secrets(monkeypatch):
    # Case 1: All external infra healthy
    monkeypatch.setattr(llm_smoke, "check_postgres_health", lambda: "ok")
    monkeypatch.setattr(llm_smoke, "check_redis_health", lambda: "ok")
    monkeypatch.setattr(llm_smoke, "get_langfuse_host", lambda: "https://cloud.langfuse.com")

    client = TestClient(app)
    ok_res = client.get("/api/v1/infra/health")
    assert ok_res.status_code == 200
    assert ok_res.json() == {
        "postgres": "ok",
        "redis": "ok",
        "langfuse_host_configured": True,
    }

    # Case 2: Underlying connection helpers fail with secret-bearing exceptions
    def _boom_pg(*_args, **_kwargs):
        raise RuntimeError("could not connect to postgres://admin:s3cr3t_pg@db.internal:5432/prod")

    def _boom_redis(*_args, **_kwargs):
        raise RuntimeError("auth failed on redis://:s3cr3t_redis@cache.internal:6379/0")

    monkeypatch.setattr("src.services.connections.create_engine", _boom_pg)
    monkeypatch.setattr("src.services.connections.redis.from_url", _boom_redis)
    monkeypatch.setenv("POSTGRESQL_URI", "postgres://admin:s3cr3t_pg@db.internal:5432/prod")
    monkeypatch.setenv("REDIS_URL", "redis://:s3cr3t_redis@cache.internal:6379/0")
    monkeypatch.setattr(llm_smoke, "check_postgres_health", check_postgres_health)
    monkeypatch.setattr(llm_smoke, "check_redis_health", check_redis_health)
    monkeypatch.setattr(llm_smoke, "get_langfuse_host", lambda: None)

    err_res = client.get("/api/v1/infra/health")
    assert err_res.status_code == 200
    assert err_res.json() == {
        "postgres": "error",
        "redis": "error",
        "langfuse_host_configured": False,
    }
    assert "s3cr3t_pg" not in err_res.text
    assert "s3cr3t_redis" not in err_res.text
    assert "postgres://" not in err_res.text
    assert "redis://" not in err_res.text

