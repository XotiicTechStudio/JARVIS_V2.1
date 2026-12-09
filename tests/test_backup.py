import sqlite3
from pathlib import Path

from jarvis.system.backup import backup_data, prune


def test_backup_copies_data_and_env_not_voice(tmp_path: Path) -> None:
    data = tmp_path / "data"
    (data / "voice").mkdir(parents=True)
    (data / "voice" / "big.onnx").write_bytes(b"x" * 10)
    (data / "ui.json").write_text("{}")
    db = sqlite3.connect(data / "jarvis.db")
    db.execute("create table t(x)")
    db.execute("insert into t values (42)")
    db.commit()
    db.close()
    (tmp_path / ".env").write_text("DISCORD_TOKEN=abc")
    out = backup_data(tmp_path, data, "before-0.3.1")
    assert (out / "data" / "ui.json").is_file() and (out / ".env").is_file()
    assert not (out / "data" / "voice").exists()
    got = sqlite3.connect(out / "data" / "jarvis.db").execute("select x from t").fetchone()
    assert got == (42,)


def test_prune_keeps_newest(tmp_path: Path) -> None:
    for n in ("20260101-a", "20260102-b", "20260103-c", "20260104-d"):
        (tmp_path / n).mkdir()
    prune(tmp_path, keep=3)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["20260102-b", "20260103-c",
                                                          "20260104-d"]
