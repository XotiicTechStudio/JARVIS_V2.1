

from fakes import fake_ollama
from jarvis.system.gamemode import GameWatch, fullscreen_app


async def test_needs_two_readings_and_switches_back() -> None:
    seen: list[tuple[bool, str]] = []
    now: list[str | None] = [None]

    async def change(active: bool, app: str) -> None:
        seen.append((active, app))

    w = GameWatch(change, probe=lambda: now[0], interval=0.01)
    now[0] = "RainbowSix.exe"
    await w.check()
    assert seen == []                      # one reading is not enough
    await w.check()
    assert seen == [(True, "RainbowSix.exe")] and w.active
    await w.check()
    assert len(seen) == 1                  # no repeats
    now[0] = None
    await w.check()
    await w.check()
    assert seen[-1] == (False, "") and not w.active


async def test_disabled_never_activates() -> None:
    seen: list[bool] = []

    async def change(active: bool, app: str) -> None:
        seen.append(active)

    w = GameWatch(change, probe=lambda: "game.exe")
    w.enabled = False
    for _ in range(3):
        await w.check()
    assert seen == []


def test_probe_runs_on_this_pc() -> None:
    r = fullscreen_app()             # whatever is in front now; must not raise
    assert r is None or isinstance(r, str)


async def test_router_unload_sends_keep_alive_zero(services) -> None:
    transport, seen = fake_ollama()
    from jarvis.models.ollama import OllamaClient
    from jarvis.models.router import ModelRouter
    r = ModelRouter(OllamaClient("http://x", transport=transport), services.bus, services.prefs,
                    services.audit, "qwen2.5:7b")
    await r.unload()
    assert ("/api/generate", {"model": "qwen2.5:7b", "keep_alive": "0"}) in seen
    await r.client.close()


