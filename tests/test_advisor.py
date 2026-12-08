from pathlib import Path

import pytest

from fakes import fake_ollama
from jarvis.core.actors import USER, agent
from jarvis.core.approvals import NotAllowed
from jarvis.models.advisor import CATALOG, Fit, Hardware, best_pick, rate, recommend
from jarvis.models.ollama import MODEL_NAME, OllamaClient
from jarvis.ui.widgets.model_setup import ModelSetup

RTX3070 = Hardware("NVIDIA GeForce RTX 3070", 8.0, 16.0, Path("C:/m"), 200.0)


def m(name):
    return next(c for c in CATALOG if c.name == name)


def test_fit_rules_for_an_8gb_gpu():
    assert rate(m("qwen3:8b"), RTX3070) is Fit.GPU          # 5.2 + 1.2 <= 7.6
    assert rate(m("qwen2.5:7b"), RTX3070) is Fit.GPU
    assert rate(m("mistral-nemo:12b"), RTX3070) is Fit.SPLIT  # 8.3 > 7.6
    assert rate(m("qwen3:14b"), RTX3070) is Fit.SPLIT
    assert rate(m("qwen3:32b"), RTX3070) is Fit.TOO_BIG      # 21.2 - 7.6 > 8
    tiny_disk = Hardware("x", 8.0, 16.0, Path("C:/m"), 6.0)
    assert rate(m("qwen3:8b"), tiny_disk) is Fit.NO_DISK
    no_gpu = Hardware(None, None, 16.0, Path("C:/m"), 200.0)
    assert rate(m("qwen3:4b"), no_gpu) is Fit.SPLIT
    assert rate(m("qwen3:14b"), no_gpu) is Fit.TOO_BIG


def test_recommend_orders_best_first_and_picks():
    rated = recommend(RTX3070, {"qwen2.5:7b"})
    smarts = [r.model.smarts for r in rated]
    assert smarts == sorted(smarts, reverse=True) and rated[0].model.name == "qwen3:32b"
    pick = best_pick(rated)
    assert pick is not None and pick.model.name == "qwen3:8b"
    assert best_pick(rated, "uncensored").model.name == "huihui_ai/qwen3-abliterated:8b"
    assert next(r for r in rated if r.model.name == "qwen2.5:7b").installed
    full_disk = Hardware("x", 8.0, 16.0, Path("C:/m"), 4.0)
    pick = best_pick(recommend(full_disk, set()))
    assert pick.model.name == "qwen3:8b"
    assert pick.fit is Fit.NO_DISK and pick.hw_fit is Fit.GPU
    have = next(r for r in recommend(full_disk, {"qwen2.5:7b"}) if r.model.name == "qwen2.5:7b")
    assert have.fit is Fit.GPU  # already installed: disk space doesn't matter


def test_model_names_validated():
    for ok in ("qwen3:8b", "huihui_ai/qwen3-abliterated:8b", "llama3.2"):
        assert MODEL_NAME.match(ok)
    for bad in ("", "../x", "a b", "x;rm", ":8b", "x:" + "y" * 80):
        assert not MODEL_NAME.match(bad)


async def test_pull_user_only_and_audited(services):
    transport, _ = fake_ollama()
    services.models.client = OllamaClient("http://x", transport=transport)
    with pytest.raises(NotAllowed):
        [p async for p in services.models.pull(agent("forge"), "qwen3:8b")]
    assert (await services.audit.recent(1))[0].outcome == "denied"
    with pytest.raises(ValueError):
        [p async for p in services.models.pull(USER, "../evil")]


async def test_setup_panel_scans(services, qtbot):
    panel = ModelSetup(services)
    qtbot.addWidget(panel)
    await panel.scan()
    assert panel.rated and "Your PC:" in panel.pc_line.text()
    assert panel.best.text().startswith(("SMARTEST FOR YOUR PC", "No model"))
    if services.models.status.online:
        assert "is running" in panel.ollama_line.text()
        assert not panel.start_btn.isVisibleTo(panel)
