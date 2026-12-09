from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from fakes import fake_ollama
from jarvis.core.actors import USER, agent
from jarvis.core.approvals import NotAllowed
from jarvis.models.advisor import Fit, Hardware, best_pick, custom_hardware, rate, recommend
from jarvis.models.catalog import (
    SNAPSHOT,
    entries,
    estimate_gb,
    fetch_library,
    load_library,
    params_of,
    parse_library,
    smarts_of,
)
from jarvis.models.ollama import MODEL_NAME, OllamaClient
from jarvis.ui.widgets.model_setup import ModelSetup

RTX3070 = Hardware("NVIDIA GeForce RTX 3070", 8.0, 16.0, Path("C:/m"), 200.0)
CATALOG = entries(load_library(Path("missing.json")).models)


def m(name):
    return next(c for c in CATALOG if c.name == name)


def card(name, sizes, caps=(), updated="Oct 10, 2025 8:18 PM UTC"):
    spans = "".join(f'<span  class="inline-flex rounded-md bg-indigo-50">{c}</span>' for c in caps)
    spans += "".join(f'<span  class="inline-flex rounded-md bg-[#ddf4ff]">{s}</span>'
                     for s in sizes)
    return (f'<li><a href="/library/{name}" class="x"><p class="y">{name} does things</p>'
            f'{spans}<span >1.5M</span> <span class="h">&nbsp;Pulls</span>'
            f'<span class="f" title="{updated}"><span>Updated</span></span></a></li>')


def test_parse_library_page():
    page = card("qwen9", ["8b", "70b"], ["tools", "thinking"]) + card("bad name!", ["1b"])
    page += card("embedme", [], ["embedding"]) + card("cloudy", [], ["cloud"])
    page += card("newbie", [])
    models = parse_library(page)
    assert [x.name for x in models] == ["qwen9", "embedme", "cloudy", "newbie"]
    q = models[0]
    assert q.sizes == ("8b", "70b") and q.capabilities == ("tools", "thinking")
    assert q.pulls == 1_500_000 and q.updated == "2025-10-10" and "does things" in q.description
    es = {e.name: e for e in entries(models)}
    assert "cloudy" not in es and es["newbie"].size_gb is None  # cloud-only skipped
    assert es["qwen9:70b"].size_gb == estimate_gb(70) and not es["qwen9:70b"].exact
    assert es["embedme"].kind == "embedding" and es["qwen9:8b"].kind == "reasoning"


def test_sizes_params_and_smarts():
    assert params_of("8b") == 8 and params_of("270m") == 0.27 and params_of("1t") == 1000
    assert 46 < params_of("8x7b") < 47 and params_of("e4b") == 10 and params_of("latest") is None
    assert abs(estimate_gb(8) - 5.2) < 0.2 and abs(estimate_gb(671) - 404) < 5
    now = datetime(2026, 12, 8, tzinfo=UTC)
    assert smarts_of(70, "") > smarts_of(8, "")
    assert smarts_of(8, "2026-11-01", now) > smarts_of(8, "2024-01-01", now)


def test_snapshot_has_the_whole_library():
    assert SNAPSHOT.exists()
    names = {e.name for e in CATALOG}
    assert len(CATALOG) > 300
    for n in ("qwen3:8b", "llama3.1:405b", "deepseek-r1:671b", "gemma3:270m",
              "huihui_ai/qwen3-abliterated:8b"):
        assert n in names
    assert m("qwen3:8b").exact and m("qwen3:8b").size_gb == 5.2


def test_fit_rules():
    assert rate(m("qwen3:8b"), RTX3070) is Fit.GPU          # 5.2 + 1.2 <= 7.6
    assert rate(m("qwen3:14b"), RTX3070) is Fit.SPLIT       # spill 2.9 <= 9.6
    assert rate(m("qwen3:32b"), RTX3070) is Fit.TOO_BIG     # spill 13.6 > 9.6
    assert rate(m("llama3.1:70b"), RTX3070) is Fit.TOO_BIG
    assert rate(m("qwen3:8b"), Hardware("x", 8.0, 16.0, Path("C:/m"), 6.0)) is Fit.NO_DISK
    no_gpu = Hardware(None, None, 16.0, Path("C:/m"), 200.0)
    assert rate(m("qwen3:4b"), no_gpu) is Fit.CPU
    server = custom_hardware(RTX3070, 4 * 80, 1024)          # 4x 80 GB GPUs
    assert rate(m("deepseek-r1:671b"), server) is Fit.SPLIT
    assert rate(m("llama3.1:405b"), server) is Fit.GPU


def test_recommend_and_picks():
    rated = recommend(CATALOG, RTX3070, {"qwen2.5:7b"})
    smarts = [r.model.smarts for r in rated if r.model.smarts is not None]
    assert smarts == sorted(smarts, reverse=True)
    assert all(r.model.kind != "embedding" for r in rated)
    pick = best_pick(rated)
    assert pick is not None and pick.hw_fit is Fit.GPU and "tools" in pick.model.capabilities
    assert pick.model.size_gb + 1.2 <= 7.6
    fun = best_pick(rated, "uncensored")
    assert fun is not None and fun.model.kind == "uncensored"
    assert next(r for r in rated if r.model.name == "qwen2.5:7b").installed
    big = best_pick(recommend(CATALOG, custom_hardware(RTX3070, 640, 2048), set()))
    assert big.model.size_gb > 100  # a server gets a huge model


async def test_fetch_library_caches_and_rejects_junk(tmp_path):
    page = "".join(card(f"m{i}", ["7b"]) for i in range(25))
    ok = httpx.MockTransport(lambda req: httpx.Response(200, text=page))
    lib = await fetch_library(tmp_path / "lib.json", transport=ok)
    assert len(lib.models) == 25 and lib.source == "ollama.com"
    assert load_library(tmp_path / "lib.json").source == "ollama.com"
    junk = httpx.MockTransport(lambda req: httpx.Response(200, text="<html>nope</html>"))
    with pytest.raises(ValueError):
        await fetch_library(tmp_path / "lib.json", transport=junk)
    assert len(load_library(tmp_path / "lib.json").models) == 25  # old list kept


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


async def test_setup_panel_filters_and_custom_plan(services, qtbot):
    panel = ModelSetup(services)
    qtbot.addWidget(panel)
    await panel.scan()
    assert panel.rated and "This PC:" in panel.pc_line.text()
    runnable = panel.table.rowCount()
    panel.show_all.setChecked(True)
    assert panel.table.rowCount() > runnable  # too-big models appear only when asked
    panel.search.setText("deepseek-r1")
    panel.show_rows()
    assert all("deepseek-r1" in r.model.name or "deepseek-r1" in r.model.note.lower()
               for r in panel.visible)
    panel.plan.setCurrentIndex(1)
    panel.vram.setValue(640)
    panel.ram.setValue(2048)
    assert "Planning for" in panel.pc_line.text() and panel.hw.custom
    assert panel.best.text().startswith("SMARTEST IT CAN RUN")
