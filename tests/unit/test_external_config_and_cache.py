from unittest.mock import MagicMock

from src.config import LangfuseSettings, RedisSettings, Settings
from src.services.cache.factory import make_redis_client


def test_settings_picks_up_external_postgres_redis_and_langfuse_env(monkeypatch):
    # Clear any pre-existing double-underscore or single-underscore overrides in os.environ
    for key in (
        "POSTGRES_DATABASE_URL",
        "POSTGRESQL_URI",
        "REDIS_URL",
        "REDIS__URL",
        "LANGFUSE__PUBLIC_KEY",
        "LANGFUSE__SECRET_KEY",
        "LANGFUSE__HOST",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_BASE_URL",
        "LANGFUSE_HOST",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("POSTGRESQL_URI", "postgres://user:pass@db.supabase.co:5432/postgres")
    monkeypatch.setenv("REDIS_URL", "rediss://default:token@demo.upstash.io:6379")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://jp.cloud.langfuse.com")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")

    settings = Settings(
        _env_file=None,
        langfuse=LangfuseSettings(_env_file=None),
        redis=RedisSettings(_env_file=None),
    )

    assert settings.postgres_database_url == "postgresql+psycopg2://user:pass@db.supabase.co:5432/postgres"
    assert settings.redis.url == "rediss://default:token@demo.upstash.io:6379"
    assert settings.langfuse.host == "https://jp.cloud.langfuse.com"
    assert settings.langfuse.public_key == "pk-lf-test"
    assert settings.langfuse.secret_key == "sk-lf-test"


def test_langfuse_settings_falls_back_when_double_underscore_env_is_empty(monkeypatch):
    monkeypatch.setenv("LANGFUSE__PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE__SECRET_KEY", "")
    monkeypatch.setenv("LANGFUSE__HOST", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-single")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-single")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    lf = LangfuseSettings(_env_file=None)
    assert lf.public_key == "pk-single"
    assert lf.secret_key == "sk-single"
    assert lf.host == "https://cloud.langfuse.com"


def test_make_redis_client_uses_from_url_when_redis_url_is_set(monkeypatch):
    fake_client = MagicMock()
    fake_client.ping.return_value = True
    from_url_mock = MagicMock(return_value=fake_client)
    redis_cls_mock = MagicMock()

    monkeypatch.setattr("src.services.cache.factory.redis.from_url", from_url_mock)
    monkeypatch.setattr("src.services.cache.factory.redis.Redis", redis_cls_mock)

    redis_url = "rediss://default:secret@demo.upstash.io:6379"
    settings = Settings(
        _env_file=None,
        redis=RedisSettings(_env_file=None, url=redis_url),
    )

    client = make_redis_client(settings)
    assert client is fake_client
    from_url_mock.assert_called_once()
    args, kwargs = from_url_mock.call_args
    assert args[0] == redis_url
    assert kwargs["decode_responses"] is True
    assert kwargs["socket_timeout"] == settings.redis.socket_timeout
    assert kwargs["socket_connect_timeout"] == settings.redis.socket_connect_timeout
    fake_client.ping.assert_called_once()
    redis_cls_mock.assert_not_called()
