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
                    "Stock World", "Agent World", "NEXORA", "stock_world", "Approvals",
                    f"version {__version__}"):
        assert feature in t, feature
    # bumping the version without telling him what's new fails here
    assert f"New in {__version__}:" in WHATS_NEW
    assert "only carry one out yourself if a tool above does it" in t


def test_the_app_manual_comes_only_when_the_message_is_about_the_app():
    """The manual (about 5,500 characters) pushed a small model's prompt past its context:
    it's sent only for questions about JARVIS and his app."""
    from jarvis.core.persona import ABOUT_APP

    lean = system_prompt("m", about_app=False)
    full = system_prompt("m")
    assert "Linked PCs" in full and "Linked PCs" not in lean
    assert len(full) - len(lean) > 4000 and "left out of this message" in lean
    for s in ("how do I link my laptop", "what's new in this version", "where is the bot lab",
              "can you open chrome", "what can you do", "send jarvis to my other pc"):
        assert ABOUT_APP.search(s), s
    for s in ("who wrote pride and prejudice", "what time is it", "hi jarvis",
              "make a timeline of the apollo missions"):
        assert not ABOUT_APP.search(s), s
    # the rules that make him smarter are always there
    for rule in ("Facts you know well", "usually one search", "use calculate",
                 "language the user writes in"):
        assert rule in lean, rule


def test_whats_new_is_answered_from_the_real_list():
    from jarvis.core.persona import ABOUT_APP, asks_whats_new, whats_new_reply

    for t in ("What was added to you recently", "what's new",
              "did you learn about the 3d printer update", "what's in the latest update"):
        assert asks_whats_new(t), t
    for t in ("what's new with you today?", "tell me something new"):
        assert not asks_whats_new(t), t
    r = whats_new_reply("0.3.19")
    assert "0.3.19" in r and "learns from your corrections" in r and "\n- " in r
    assert ABOUT_APP.search("so you're not able to connect to my printer")
