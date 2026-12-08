import pytest
from pydantic import ValidationError

from jarvis.config.settings import Settings, load_settings


def test_defaults_resolve_under_base(tmp_path):
    s = Settings(base_dir=tmp_path)
    assert s.data_dir == tmp_path.resolve() / "data"
    assert s.db_path == tmp_path.resolve() / "data" / "jarvis.db"
    assert s.default_model == "qwen2.5:7b"
    assert s.backup_dir is None


def test_env_file_is_read(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "JARVIS_DATA_DIR=mydata\nJARVIS_LOG_LEVEL=debug\nOLLAMA_URL=http://localhost:11434/\n"
        "JARVIS_MAX_CONCURRENT_AGENTS=3\nJARVIS_BACKUP_DIR=\n",
        encoding="utf-8",
    )
    s = load_settings(env_file=env, base_dir=tmp_path)
    assert s.data_dir == tmp_path.resolve() / "mydata"
    assert s.log_level == "DEBUG"
    assert s.ollama_url == "http://localhost:11434"
    assert s.max_concurrent_agents == 3
    assert s.backup_dir is None


def test_os_env_overrides_env_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("JARVIS_DEFAULT_MODEL=llama3.2:3b\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_DEFAULT_MODEL", "qwen2.5:14b")
    assert load_settings(env_file=env, base_dir=tmp_path).default_model == "qwen2.5:14b"


@pytest.mark.parametrize(
    "field,value",
    [
        ("ollama_url", "ftp://localhost"),
        ("ollama_url", "http://user:pw@localhost:11434"),
        ("ollama_url", "not a url"),
        ("default_model", "qwen; rm -rf /"),
        ("max_concurrent_agents", 0),
        ("max_concurrent_bots", 99),
        ("log_level", "LOUD"),
    ],
)
def test_invalid_values_rejected(tmp_path, field, value):
    with pytest.raises(ValidationError):
        Settings(base_dir=tmp_path, **{field: value})
