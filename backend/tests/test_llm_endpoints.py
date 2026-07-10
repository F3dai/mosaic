from fastapi.testclient import TestClient

from mosaic.api.app import app

client = TestClient(app)


def test_llm_models_returns_four_providers():
    r = client.get("/api/llm/models")
    assert r.status_code == 200
    providers = r.json()["providers"]
    assert set(providers) == {"openrouter", "ollama", "claude_code", "mock"}
    assert providers["claude_code"] == ["sonnet", "opus", "haiku"]
    assert providers["mock"] == ["mock"]
    # ollama is best-effort/dynamic but must always be a non-empty list
    assert providers["ollama"] and isinstance(providers["ollama"], list)
    assert providers["openrouter"] and isinstance(providers["openrouter"], list)
