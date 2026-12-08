import pytest

_ENV_VARS = [
    "JARVIS_HOME", "JARVIS_DATA_DIR", "JARVIS_LOG_DIR", "JARVIS_LOG_LEVEL", "OLLAMA_URL",
    "JARVIS_DEFAULT_MODEL", "JARVIS_MAX_CONCURRENT_AGENTS", "JARVIS_MAX_CONCURRENT_BOTS",
    "JARVIS_BACKUP_DIR",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Tests never see the developer's real JARVIS environment variables."""
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
