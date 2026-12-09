import shutil
import wave

from jarvis.services import stop_services
from jarvis.ui import uiprefs
from jarvis.ui.boot import STEPS, BootScreen
from jarvis.ui.sounds import ASSETS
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
    for name in ("power_on", "tick", "ready", "kenney/power_jarvis", "kenney/ready_warm"):
        with wave.open(str(ASSETS / f"{name}.wav")) as w:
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


def test_sound_choices_and_user_override(tmp_path):
    from jarvis.ui.sounds import CHOICES, DEFAULTS, path_for

    for slot, options in CHOICES.items():
        for choice in options:
            assert path_for(slot, choice).is_file(), (slot, choice)
        assert path_for(slot, "nonsense") == path_for(slot, DEFAULTS[slot])
    shutil.copy(path_for("tick", "soft"), tmp_path / "ready.wav")
    assert path_for("ready", "warm", tmp_path) == tmp_path / "ready.wav"
    assert path_for("power", "jarvis", tmp_path).parent.name == "kenney"


def test_startup_settings_save(services, qtbot):
    from jarvis.ui.widgets.startup_settings import StartupSettings

    w = StartupSettings(services)
    qtbot.addWidget(w)
    w.calm.setChecked(True)
    w.choice["ready"].setCurrentIndex(w.choice["ready"].findData("bright"))
    w.enabled["power"].setChecked(False)
    p = uiprefs.load(services.settings.data_dir / "ui.json")
    assert p.reduced_motion and p.ready_choice == "bright" and not p.boot_sound
