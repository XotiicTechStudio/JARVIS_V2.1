import pytest

_ENV_VARS = [
    "JARVIS_HOME", "JARVIS_DATA_DIR", "JARVIS_LOG_DIR", "JARVIS_LOG_LEVEL", "OLLAMA_URL",
    "JARVIS_DEFAULT_MODEL", "JARVIS_MAX_CONCURRENT_AGENTS", "JARVIS_MAX_CONCURRENT_BOTS",
    "JARVIS_BACKUP_DIR", "JARVIS_TOAST_LEVEL", "JARVIS_METRICS_INTERVAL",
    "JARVIS_MAX_CONCURRENT_INFERENCE", "JARVIS_NUM_CTX",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Tests never see the developer's real JARVIS environment variables."""
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_real_worlds(tmp_path_factory, monkeypatch):
    """Tests never reach the user's real Worlds server or read its sign-in key: an empty Worlds
    folder (no key) and a dead address. A test with its own server sets both itself."""
    from jarvis import worlds_link as W

    monkeypatch.setenv("WORLDS_DATA", str(tmp_path_factory.mktemp("worlds")))
    monkeypatch.setattr(W, "ORIGIN", "http://127.0.0.1:9")


@pytest.fixture
async def services(tmp_path):
    """Real started services on a temp folder; stopped and log files released afterwards."""
    import logging

    from jarvis.config.settings import Settings
    from jarvis.services import start_services, stop_services

    s = await start_services(Settings(base_dir=tmp_path, files_dir=tmp_path / "files",
                                      code_dir=tmp_path / "code"))
    try:
        yield s
    finally:
        await stop_services(s)
        root = logging.getLogger()
        for h in list(root.handlers):
            if getattr(h, "_jarvis_handler", False):
                root.removeHandler(h)
                h.close()


@pytest.fixture(autouse=True)
def _no_builtin_face(tmp_path_factory, monkeypatch):
    """Tests start like a PC without a face (the built-in one is tested on its own)."""
    from jarvis import avatar

    monkeypatch.setattr(avatar, "DEFAULT_DIR", tmp_path_factory.mktemp("noface"))
