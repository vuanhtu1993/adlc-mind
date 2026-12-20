from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_airflow_service_uses_external_postgres_and_mounts_docling_cache():
    compose = yaml.safe_load((ROOT / "compose.yml").read_text())
    airflow = compose["services"]["airflow"]

    assert "local-airflow" in airflow.get("profiles", [])
    depends_on = airflow.get("depends_on", {})
    assert "postgres" not in depends_on

    env_items = airflow.get("environment", [])
    env_keys = {item.split("=", 1)[0] for item in env_items}
    assert "POSTGRES_DATABASE_URL" not in env_keys
    assert "HF_HOME=/opt/airflow/.cache/huggingface" in env_items

    dockerfile = (ROOT / "airflow" / "Dockerfile").read_text()
    assert ".cache/huggingface" in dockerfile

    volumes = airflow.get("volumes", [])
    assert any("docling_cache:/opt/airflow/.cache" in v for v in volumes)
    assert "docling_cache" in compose.get("volumes", {})


def test_airflow_requirements_include_pydantic_settings():
    reqs = (ROOT / "airflow" / "requirements-airflow.txt").read_text().lower()
    assert "pydantic-settings" in reqs


def test_gitignore_blocks_arxiv_pdf_directory():
    gitignore_lines = [
        line.strip()
        for line in (ROOT / ".gitignore").read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert "data/" in gitignore_lines or "data/arxiv_pdfs/" in gitignore_lines

