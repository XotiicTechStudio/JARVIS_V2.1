from pathlib import Path

import pytest

from jarvis.config.envfile import set_values
from jarvis.core.persona import TEMPLATES, Persona, persona_from, system_prompt
from jarvis.voice import listener


def test_default_is_jarvis() -> None:
    t = system_prompt("m")
    assert t.startswith("You are J.A.R.V.I.S.") and '"sir"' in t


def test_custom_persona_in_prompt() -> None:
    p = Persona(name="Friday", call_name="Friday", address="boss",
                manner="- Sharp Irish wit. Call the user \"{address}\".").checked()
    t = system_prompt("m", persona=p)
    assert t.startswith("You are Friday,") and '"boss"' in t and "butler" not in t


def test_templates_are_valid() -> None:
    for key in TEMPLATES:
        assert Persona.from_template(key).checked().template == key


@pytest.mark.parametrize("bad", [
    {"name": ""}, {"name": "x" * 31}, {"call_name": "two words"}, {"call_name": "J"},
    {"manner": "short"}, {"voice": "../../evil"}])
def test_bad_input_rejected(bad: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        Persona(**{**Persona().to_dict(), **bad}).checked()


def test_broken_pref_falls_back() -> None:
    assert persona_from({"name": ""}).name == "J.A.R.V.I.S."
    assert persona_from("nonsense").call_name == "Jarvis"


def test_custom_wake_name() -> None:
    try:
        listener.set_call_name("Friday")
        assert listener.split_wake("Friday, open Chrome") == (True, "open Chrome")
        assert listener.split_wake("Jarvis, open Chrome")[0] is False
        assert not listener.uses_wake_model()
    finally:
        listener.set_call_name("Jarvis")
    assert listener.split_wake("jarvus open chrome")[0] and listener.uses_wake_model()


def test_envfile_keeps_other_lines(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("# my notes\nOLLAMA=x\nDISCORD_TOKEN=old\n", encoding="utf-8")
    set_values(env, {"DISCORD_TOKEN": "new", "DISCORD_OWNER_ID": "123"})
    assert env.read_text(encoding="utf-8") == (
        "# my notes\nOLLAMA=x\nDISCORD_TOKEN=new\nDISCORD_OWNER_ID=123\n")
    set_values(env, {"DISCORD_TOKEN": None})
    assert "DISCORD_TOKEN" not in env.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        set_values(env, {"X": "a\nEVIL=1"})


def test_he_knows_his_app_features_and_whats_new_in_this_version():
    from jarvis import __version__
    from jarvis.core.persona import WHATS_NEW

    t = system_prompt("m")
    for feature in ("Linked PCs", "Send JARVIS to another PC", "Call JARVIS back", "Live view",
                    "Stock Market World", "Agent World", "Approvals", f"version {__version__}"):
        assert feature in t, feature
    # bumping the version without telling him what's new fails here
    assert f"New in {__version__}:" in WHATS_NEW
    assert "only carry one out yourself if a tool above does it" in t
