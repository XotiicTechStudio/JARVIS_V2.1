"""The PC-use loop with a fake desktop, a scripted brain and a fake window."""

import json

import pytest

from jarvis.screen import autopilot as A
from jarvis.screen.pointing import Control


class Desk:
    def __init__(self):
        self.did = []

    def click(self, x, y, button, double):
        self.did.append(("click", x, y, button, double))

    def type_text(self, text):
        self.did.append(("type", text))

    def keys(self, vks):
        self.did.append(("keys", vks))

    def scroll(self, n):
        self.did.append(("scroll", n))

    def focus(self, t):
        return None


WINDOW = ("Untitled - Notepad", [
    Control("File", "MenuItem", "", (0, 0, 40, 20)),
    Control("Text editor", "Edit", "", (0, 40, 800, 600)),
    Control("", "Pane", "", (0, 0, 10, 10)),           # nameless pane: not listed
    Control("Send", "Button", "", (900, 10, 60, 30)),
    Control("Password", "Edit", "", (100, 700, 200, 30)),
])


def brain(*steps):
    replies = iter(json.dumps(s) for s in steps)
    prompts = []

    async def think(system, prompt):
        prompts.append(prompt)
        return "Sure. " + next(replies)
    return think, prompts


async def reader():
    return WINDOW


def pilot(think, approve=None, **kw):
    async def ok(summary, details):
        return True
    return A.Autopilot(Desk(), think, reader, approve or ok, pause=0, **kw)


def test_listing_numbers_only_usable_controls():
    text, pick = A.listing(*WINDOW)
    assert "1. MenuItem 'File'" in text and "2. Edit 'Text editor'" in text
    assert [c.name for c in pick.values()] == ["File", "Text editor", "Send", "Password"]


def test_parse_step_takes_json_and_rejects_rubbish():
    assert A.parse_step('ok {"action": "KEYS", "keys": "ctrl+s"} bye')["action"] == "keys"
    for bad in ("no json", '{"action": "format_disk"}'):
        with pytest.raises(ValueError):
            A.parse_step(bad)


async def test_loop_looks_acts_and_checks_until_done():
    think, prompts = brain({"action": "type", "text": "milk", "target": 2},
                           {"action": "keys", "keys": "ctrl+s"},
                           {"action": "done", "summary": "saved the list"})
    p = pilot(think)
    out = await p.run("write milk and save")
    assert "Done: saved the list" in out
    assert p.desk.did[0] == ("click", 400, 340, "left", False)      # the editor, clicked first
    assert p.desk.did[1] == ("type", "milk") and p.desk.did[2][0] == "keys"
    assert "1. type 4 chars 'Text editor' -> typed" in prompts[1]  # it sees what it did


async def test_risky_step_waits_for_approval_and_stops_when_refused():
    asked = []

    async def no(summary, details):
        asked.append(summary)
        return False
    think, _ = brain({"action": "click", "target": 3})
    p = pilot(think, no)
    out = await p.run("send it")
    assert asked == ["PC: click 'Send'"] and "Stopped" in out and p.desk.did == []


async def test_never_types_into_password_fields_and_caps_steps():
    think, _ = brain(*[{"action": "type", "text": "hunter2", "target": 4}] * 3)
    p = pilot(think)
    out = await p.run("log in", max_steps=3)
    assert p.desk.did == [] and "never types into password" in out
    assert "Stopped" in out                       # stuck, never typed


async def test_caps_the_number_of_steps():
    think, _ = brain(*[{"action": "scroll", "amount": i} for i in range(1, 9)])
    out = await pilot(think).run("scroll around", max_steps=3)
    assert "Stopped after 3 steps" in out


async def test_esc_stops_before_anything_happens():
    think, _ = brain({"action": "keys", "keys": "enter"})
    p = pilot(think, stop_pressed=lambda: True)
    assert "pressed Esc" in await p.run("anything") and p.desk.did == []


async def test_installed_tool_is_off_until_full_control(services):
    tb = services.tools
    async def off():
        return False
    think, _ = brain({"action": "done", "summary": "x"})
    A.install(tb, off, Desk(), think, reader)
    assert "full PC control is off" in await tb.tools["pc_do"].run({"goal": "open notepad"})
    assert A.STEP_TOOL not in tb.tools          # the approval step is never offered to the AI


async def test_a_repeated_step_is_not_run_twice_and_stops_when_stuck():
    think, prompts = brain(*[{"action": "keys", "keys": "enter"}] * 5)
    p = pilot(think)
    out = await p.run("anything")
    assert "stuck repeating" in out and len(p.desk.did) == 1
    assert "Do the NEXT part" in prompts[2]


async def test_doesnt_reopen_the_app_in_front_and_types_next():
    opened = []

    async def apps(name):
        opened.append(name)
        return "opened"
    think, prompts = brain({"action": "open_app", "name": "Notepad"},
                           {"action": "type", "text": "hello", "target": 2},
                           {"action": "done", "summary": "typed hello"})
    p = pilot(think, apps=apps)
    out = await p.run("write hello in Notepad")
    assert opened == [] and "already open" in prompts[1]      # Notepad is in front already
    assert p.desk.did[-1] == ("type", "hello") and "Done" in out


def test_pc_jobs_and_false_claims_are_recognised():
    from jarvis.core.chat import claims_action, pc_job

    for t in ("open notepad type hello", "Open notepad and type alone",
              "jarvis, open chrome then search cats", "please open spotify and click play"):
        assert pc_job(t), t
    for t in ("how do I open a jar", "open question: what is AI?", "type of dog?"):
        assert not pc_job(t), t
    assert claims_action('Notepad is open. I have typed "hello" into it.')
    assert claims_action("I've cleared the content of the note.")
    assert not claims_action("Notepad is a text editor. Want me to open it?")
    assert not claims_action("I've saved you a seat.", "tell me a story")


def test_simple_jobs_are_read_without_the_ai():
    assert A.simple_job("Open notepad and type hello") == ("notepad", "hello")
    assert A.simple_job("jarvis, open notepad type: \"buy milk\"") == ("notepad", "buy milk")
    assert A.simple_job("can you open word then write Dear Sam.") == ("word", "Dear Sam")
    assert A.simple_job("open chrome and search cats") is None


async def test_simple_job_opens_waits_and_types_without_thinking():
    class FocusDesk(Desk):
        def focus(self, t):
            return "Untitled - Notepad"

    async def think(system, prompt):
        raise AssertionError("the AI isn't needed for this")

    async def apps(name):
        return "Opened Notepad."
    p = A.Autopilot(FocusDesk(), think, reader, lambda s, d: None, apps=apps, pause=0)
    out = await p.run("open notepad and type hello")
    assert "Done: opened notepad" in out and p.desk.did == [("type", "hello")]
