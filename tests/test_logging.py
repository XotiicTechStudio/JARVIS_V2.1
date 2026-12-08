import json
import logging

from jarvis.logging_setup import redact, setup_logging


def test_redact_hides_secrets():
    text = 'api_key=abc123 token: "xyz" password=hunter2 key sk-ABCDEFGHIJKLMNOPQRST ok'
    out = redact(text)
    for secret in ("abc123", "xyz", "hunter2", "sk-ABCDEFGHIJKLMNOPQRST"):
        assert secret not in out
    assert out.endswith("ok")


def test_setup_writes_json_lines_and_is_idempotent(tmp_path):
    log_file = setup_logging(tmp_path, "INFO")
    setup_logging(tmp_path, "INFO")  # second call must not duplicate handlers
    marked = [h for h in logging.getLogger().handlers if getattr(h, "_jarvis_handler", False)]
    assert len(marked) == 2

    logging.getLogger("jarvis.test").info("hello token=supersecret")
    for h in marked:
        h.flush()
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    record = json.loads(lines[-1])
    assert record["logger"] == "jarvis.test"
    assert record["level"] == "INFO"
    assert "supersecret" not in record["msg"]

    for h in marked:  # release the file so tmp_path can be cleaned on Windows
        logging.getLogger().removeHandler(h)
        h.close()
