"""App settings from env vars and `.env`. No secrets here: keys live in the keychain."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _user_data_dir() -> Path:
    """The usual per-user app folder on macOS and Linux."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "JARVIS"
    xdg = os.environ.get("XDG_DATA_HOME", "")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "jarvis"


def _default_base_dir() -> Path:
    # src/jarvis/config/settings.py -> project root when running from the source tree
    root = Path(__file__).resolve().parents[3]
    if (root / "pyproject.toml").exists():
        return root
    if sys.platform != "win32":  # a packed Mac/Linux app starts in "/" (not writable)
        return _user_data_dir()
    return Path.cwd()


def _storage(name: str) -> Path:
    """Everything JARVIS creates goes on D: (C: is kept for programs); a PC without a D:
    drive uses Documents instead. macOS and Linux use Documents."""
    if sys.platform == "win32" and Path("D:/").exists():
        return Path("D:/") / name
    return Path.home() / "Documents" / name


_MODEL_NAME = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", populate_by_name=True)

    base_dir: Path = Field(default_factory=_default_base_dir, validation_alias="JARVIS_HOME")
    data_dir: Path = Field(Path("data"), validation_alias="JARVIS_DATA_DIR")
    log_dir: Path = Field(Path("logs"), validation_alias="JARVIS_LOG_DIR")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        "INFO", validation_alias="JARVIS_LOG_LEVEL"
    )
    ollama_url: str = Field("http://127.0.0.1:11434", validation_alias="OLLAMA_URL")
    default_model: str = Field("qwen2.5:7b", validation_alias="JARVIS_DEFAULT_MODEL")
    max_concurrent_agents: int = Field(
        2, ge=1, le=16, validation_alias="JARVIS_MAX_CONCURRENT_AGENTS"
    )
    max_concurrent_bots: int = Field(4, ge=1, le=32, validation_alias="JARVIS_MAX_CONCURRENT_BOTS")
    backup_dir: Path | None = Field(None, validation_alias="JARVIS_BACKUP_DIR")
    # Everything JARVIS creates goes on D: (C: is kept for programs): code, notes, screenshots.
    # The Discord bot (optional): token from the Developer Portal and your own user id, so it
    # can follow you into voice channels. Only ever in .env, never in code.
    discord_token: SecretStr | None = Field(None, validation_alias="DISCORD_TOKEN")
    discord_owner_id: int | None = Field(None, validation_alias="DISCORD_OWNER_ID")
    code_dir: Path = Field(default_factory=lambda: _storage("JARVIS Code"),
                           validation_alias="JARVIS_CODE_DIR")
    files_dir: Path = Field(default_factory=lambda: _storage("JARVIS Files"),
                            validation_alias="JARVIS_FILES_DIR")
    max_concurrent_inference: int = Field(
        1, ge=1, le=4, validation_alias="JARVIS_MAX_CONCURRENT_INFERENCE"
    )
    num_ctx: int = Field(8192, ge=2048, le=131072, validation_alias="JARVIS_NUM_CTX")
    toast_level: Literal["info", "warning", "critical", "off"] = Field(
        "warning", validation_alias="JARVIS_TOAST_LEVEL"
    )
    metrics_interval: float = Field(
        2.0, ge=0.5, le=60.0, validation_alias="JARVIS_METRICS_INTERVAL"
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_level(cls, v: object) -> object:
        return v.strip().upper() if isinstance(v, str) else v

    @field_validator("backup_dir", mode="before")
    @classmethod
    def _empty_is_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("ollama_url")
    @classmethod
    def _check_url(cls, v: str) -> str:
        parsed = urlparse(v.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("OLLAMA_URL must be an http(s) URL with a host")
        if parsed.username or parsed.password:
            raise ValueError("OLLAMA_URL must not contain credentials")
        return v.strip().rstrip("/")

    @field_validator("default_model")
    @classmethod
    def _check_model(cls, v: str) -> str:
        if not _MODEL_NAME.match(v.strip()):
            raise ValueError("JARVIS_DEFAULT_MODEL has invalid characters")
        return v.strip()

    @field_validator("discord_token", "discord_owner_id", mode="before")
    @classmethod
    def _blank_is_none(cls, v: Any) -> Any:
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def _resolve_paths(self) -> Settings:
        base = self.base_dir.expanduser().resolve()
        self.base_dir = base
        self.data_dir = self._under(base, self.data_dir)
        self.log_dir = self._under(base, self.log_dir)
        if self.backup_dir is not None:
            self.backup_dir = self._under(base, self.backup_dir)
        return self

    @staticmethod
    def _under(base: Path, p: Path) -> Path:
        p = p.expanduser()
        return (p if p.is_absolute() else base / p).resolve()

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jarvis.db"


def load_settings(env_file: Path | None = None, **overrides: Any) -> Settings:
    """Load settings. `env_file` defaults to `<project>/.env` if it exists."""
    if env_file is None:
        import os

        # an installed JARVIS keeps its .env with its data (JARVIS_HOME)
        homes = [Path(h) for h in [os.environ.get("JARVIS_HOME", "")] if h] + [_default_base_dir()]
        env_file = next((h / ".env" for h in homes if (h / ".env").exists()), None)
    return Settings(_env_file=env_file, _env_file_encoding="utf-8", **overrides)  # type: ignore[call-arg]
