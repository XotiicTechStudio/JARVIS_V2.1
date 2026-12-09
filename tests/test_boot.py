import wave

from jarvis.services import stop_services
from jarvis.ui import uiprefs
from jarvis.ui.boot import SOUNDS, STEPS, BootScreen
from jarvis.ui.uiprefs import UiPrefs

QUIET = UiPrefs(boot_sound=False, step_sound=False, ready_sound=False, reduced_motion=True)


def test_ui_prefs_validated(tmp_path):
    path = tmp_path / "ui.json"
    assert uiprefs.load(path) == UiPrefs()  # missing -> defaults
    path.write_text('{"volume": 999, "boot_sound": "yes", "reduced_motion": true, "x": 1}')
    p = uiprefs.load(path)
    assert p.volume == 100 and p.boot_sound is True and p.reduced_motion is True
    path.write_text("not json")
    assert uiprefs.load(path) == UiPrefs()
    uiprefs.save(path, UiPrefs(volume=-5, step_sound=False))
    assert uiprefs.load(path) == UiPrefs(volume=0, step_sound=False)


def test_sounds_are_real_wavs():
    for name in ("power_on", "tick", "ready"):
        with wave.open(str(SOUNDS / f"{name}.wav")) as w:
            assert w.getframerate() == 44100 and w.getnframes() > 1000


async def test_start_up_reports_every_step_in_order(tmp_path):
    from jarvis.config.settings import Settings
    from jarvis.services import start_services

    seen = []
    s = await start_services(Settings(base_dir=tmp_path),
                             progress=lambda k, text, ok: seen.append((k, ok)))
    try:
        assert [k for k, _ in seen] == [k for k, _ in STEPS]
        assert dict(seen)["audit"] is True and dict(seen)["core"] is True
    finally:
        await stop_services(s)


async def test_a_broken_progress_callback_never_stops_start_up(tmp_path):
    from jarvis.config.settings import Settings
    from jarvis.services import start_services

    def boom(*_):
        raise RuntimeError("display broke")

    s = await start_services(Settings(base_dir=tmp_path), progress=boom)
    await stop_services(s)


async def test_boot_screen_ticks_only_reported_steps(qtbot):
    boot = BootScreen(QUIET)
    qtbot.addWidget(boot)
    boot.start()
    boot.fast = True
    boot.step("core", "Core systems online")
    boot.step("ai", "AI model: Ollama offline", False)
    qtbot.waitUntil(lambda: not boot.queue, timeout=3000)
    shown = {ln.key: ln for ln in boot.lines if ln.shown_at is not None}
    assert set(shown) == {"core", "ai"} and shown["ai"].ok is False
    assert boot.status == "AI model: Ollama offline"
    await boot.finish()
    # steps start-up never reported are shown as not OK, never faked as done
    assert all(ln.shown_at is not None for ln in boot.lines)
    assert not next(ln for ln in boot.lines if ln.key == "memory").ok
    assert boot.done and boot.status.startswith("Welcome back") and not boot.isVisible()


def test_user_sounds_override_built_ins(tmp_path):
    import shutil

    from jarvis.ui.boot import Sound

    shutil.copy(SOUNDS / "tick.wav", tmp_path / "ready.wav")
    s = Sound("ready", 0.5, tmp_path)
    if s.effect is not None:  # QtMultimedia available
        assert s.effect.source().toLocalFile().endswith("/ready.wav")
        assert "assets" not in s.effect.source().toLocalFile()
    fallback = Sound("power_on", 0.5, tmp_path)
    if fallback.effect is not None:
        assert "assets" in fallback.effect.source().toLocalFile()
