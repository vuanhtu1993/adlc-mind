import pytest


async def test_health_check(client):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "service_name" in data
    assert "version" in data
    assert "services" in data


async def test_health_check_skips_ollama_when_external_llm_provider_active(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "hive")
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["services"]["ollama"]["status"] == "optional"
    assert "hive" in data["services"]["ollama"]["message"]
