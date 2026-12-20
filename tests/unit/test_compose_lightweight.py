from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_compose_default_services_exclude_heavy_and_externalized_services():
    compose_data = yaml.safe_load((ROOT / "compose.yml").read_text(encoding="utf-8"))
    services = compose_data.get("services", {})
    default_services = [
        name for name, cfg in services.items() if not cfg.get("profiles")
    ]
    gated = (
        "ollama",
        "postgres",
        "redis",
        "langfuse",
        "langfuse-web",
        "langfuse-worker",
        "clickhouse",
        "minio",
    )
    for svc in gated:
        assert svc not in default_services, f"{svc} must be gated behind an optional profile"
    assert set(default_services) == {"opensearch", "api"}


def test_compose_airflow_profile_excludes_local_postgres_dependency():
    compose_data = yaml.safe_load((ROOT / "compose.yml").read_text(encoding="utf-8"))
    services = compose_data.get("services", {})
    assert "local-airflow" in services["airflow"].get("profiles", [])
    assert "local-airflow" not in services["postgres"].get("profiles", [])
    assert "postgres" not in services["airflow"].get("depends_on", {})


def test_gitignore_and_env_example_match_configured_resources():
    gitignore_lines = [
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    ]
    assert ".env" in gitignore_lines

    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    required_keys = [
        "REDIS_URL=",
        "POSTGRESQL_URI=",
        "LANGFUSE_BASE_URL=",
        "LANGFUSE_PUBLIC_KEY=",
        "LANGFUSE_SECRET_KEY=",
        "HIVE_BASE_URL=",
        "HIVE_API_KEY=",
        "HIVE_MODEL=",
        "STU_ANTHROPIC_BASE_URL=",
        "STU_ANTHROPIC_API_KEY=",
        "STU_ANTHROPIC_AUTH_TOKEN=",
        "STU_ANTHROPIC_MODEL=",
        "LLM_PROVIDER=",
        "LLM_THINKING=",
    ]
    for key in required_keys:
        assert key in env_example, f"Missing {key} in .env.example"
    for forbidden in ("sk-ant-", "sk-lf-", "pk-lf-live"):
        assert forbidden not in env_example
