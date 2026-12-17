"""The webcam joined to the rest of JARVIS: speech, chat, approvals, tools and the UI.

Settings (prefs, all off until the owner turns the camera on, except the clap greeting):
  camera_on, camera_index, camera_mood, camera_signs, camera_presence, camera_printer_watch,
  clap_welcome (works without a camera too: a double clap after a quiet while).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from jarvis.camera import briefing
from jarvis.camera.clap import DoubleClap
from jarvis.camera.service import CameraService

log = logging.getLogger(__name__)

PREFS = {"camera_on": False, "camera_index": 0, "camera_mood": True, "camera_signs": True,
         "camera_presence": True, "camera_printer_watch": False, "clap_welcome": True}
CLAP_COOLDOWN = 20.0          # seconds: one briefing per double clap
PRINTER_EVERY = 90.0
NO_CAMERA = ("The camera is off or there's no webcam. Turn it on in Settings > Camera "
             "(a webcam has to be plugged in).")
RISKY_TAGS = ("destructive", "install", "system_settings", "money", "trade")

MOOD_NOTES = {
    "tired": "The user looks tired ({d}). Keep answers short and easy; you may suggest a break "
             "once, kindly, if it fits.",
    "stressed": "The user looks stressed ({d}). Be calm, brief and helpful; no jokes at their "
                "expense, no extra questions.",
    "angry": "The user looks annoyed. Be brief, fix the problem, don't be cheeky.",
    "sad": "The user looks a bit down. Be warm and gentle.",
    "happy": "The user looks happy. Match the good mood.",
    "focused": "The user looks focused. Be brief so you don't break their flow.",
    "confused": "The user looks confused. Explain more simply, step by step.",
    "surprised": "", "scared": "", "disgusted": "", "neutral": "",
}

PRINTER_LOOK = (
    "This webcam picture should show a 3D printer while it prints. Is the print failing? "
    "Answer only JSON: {\"printer_visible\": true/false, \"problem\": \"none\" | \"spaghetti\" "
    "| \"detached\" | \"empty_spool\" | \"blob\" | \"other\", \"sure\": 0.0-1.0, \"what\": "
    "\"one short sentence\"}. spaghetti = loose tangled strands in the air; detached = the "
    "part moved or came off the bed; empty_spool = no filament left on the spool; blob = "
    "plastic stuck around the nozzle.")
MEASURE_LOOK = (
    "Measure {thing} in this webcam picture. Use a known object in view for scale (a coin, "
    "a credit card 85.6 x 54 mm, a ruler, an A4 sheet 210 x 297 mm, a phone) and say which. "
    "Give length, width and height in millimetres, how sure you are, and what could be off. "
    "If nothing in view gives the scale, say so and give a rough guess only.")


class CameraHub:
    def __init__(self, data_dir: Any, prefs: Any, voice: Any, emit: Callable[[str, Any], None],
                 describe: Callable[[bytes, str], Awaitable[str]] | None,
                 notify: Callable[[str, str, str], Awaitable[Any]],
                 approvals: Any, user: Any, audit: Any,
                 recent_notes: Callable[[], Awaitable[list[Any]]] | None = None) -> None:
        self.prefs = prefs
        self.voice = voice
        self.emit = emit
        self.describe = describe
        self.notify = notify
        self.approvals = approvals
        self.user = user
        self.audit = audit
        self.recent_notes = recent_notes
        self.loop: asyncio.AbstractEventLoop | None = None
        self.camera = CameraService(data_dir, self._from_thread)
        self.clap = DoubleClap(self._clap_from_thread)
        self.last_talk = time.time()   # the owner's last chat or voice request
        self.last_brief = 0.0
        self.mood = ""
        self.mood_detail = ""
        self.settings: dict[str, Any] = dict(PREFS)
        self._printer: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[Any]] = set()

    # --- start / settings -------------------------------------------------------------------
    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        for k, v in PREFS.items():
            self.settings[k] = await self.prefs.get(k, v)
        self.voice.listener.on_block = self.clap.feed
        await self._apply()

    async def close(self) -> None:
        self.voice.listener.on_block = None
        if self._printer is not None:
            self._printer.cancel()
        await asyncio.to_thread(self.camera.stop)

    async def set(self, changes: dict[str, Any]) -> dict[str, Any]:
        for k, v in changes.items():
            if k not in PREFS:
                raise ValueError(f"unknown camera setting '{k}'")
            want = type(PREFS[k])
            if want is bool and not isinstance(v, bool):
                raise ValueError(f"'{k}' must be true or false")
            if want is int and (not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 9):
                raise ValueError(f"'{k}' must be a camera number 0-9")
            self.settings[k] = v
            await self.prefs.set(k, v)
        await self._apply()
        return self.view()

    async def _apply(self) -> None:
        o = self.camera.options
        restart = o.index != int(self.settings["camera_index"]) and self.camera.running
        o.index = int(self.settings["camera_index"])
        o.mood = bool(self.settings["camera_mood"])
        o.gestures = bool(self.settings["camera_signs"])
        o.presence = bool(self.settings["camera_presence"])
        if not o.mood:
            self.mood, self.mood_detail = "", ""
        if restart or not self.settings["camera_on"]:
            await asyncio.to_thread(self.camera.stop)
        if self.settings["camera_on"]:
            self.camera.start()
        watch = self.settings["camera_on"] and self.settings["camera_printer_watch"]
        if watch and (self._printer is None or self._printer.done()):
            self._printer = asyncio.ensure_future(self._printer_watch())
        elif not watch and self._printer is not None:
            self._printer.cancel()
            self._printer = None
        self.emit("camera.status", self.view())

    def view(self) -> dict[str, Any]:
        return {**self.camera.view(), "settings": dict(self.settings), "mood": self.mood,
                "mood_detail": self.mood_detail}

    # --- for chat -----------------------------------------------------------------------------
    def mood_note(self) -> str:
        if not self.camera.status.owner_here or not self.mood:
            return ""
        note = MOOD_NOTES.get(self.mood, "")
        return note.format(d=self.mood_detail or "from their face") if note else ""

    def talked(self) -> None:
        self.last_talk = time.time()

    # --- events from the camera thread --------------------------------------------------------
    def _from_thread(self, kind: str, data: dict[str, Any]) -> None:
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._on_event, kind, data)

    def _clap_from_thread(self) -> None:
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._spawn, self.on_double_clap())

    def _spawn(self, coro: Awaitable[Any]) -> None:
        t = asyncio.ensure_future(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    def _on_event(self, kind: str, data: dict[str, Any]) -> None:
        if kind == "camera.status":
            self.emit("camera.status", self.view())
        elif kind == "camera.on":
            self.emit("camera.status", self.view())
        elif kind == "camera.mood":
            self.mood, self.mood_detail = str(data["mood"]), str(data.get("detail") or "")
            self.emit("camera.mood", {"mood": self.mood, "detail": self.mood_detail})
        elif kind == "camera.presence":
            self.emit("camera.presence", data)
        elif kind == "camera.sign":
            self._spawn(self.on_sign(str(data["sign"])))

    # --- double clap: welcome back, boss -----------------------------------------------------
    async def on_double_clap(self) -> None:
        if not self.settings["clap_welcome"]:
            return
        now = time.time()
        if now - self.last_brief < CLAP_COOLDOWN:
            return
        # any time: it covers the time since you left (the camera saw it), else since you last
        # talked to him or the last briefing, and at least the last hour
        since = None
        away = now - max(self.last_talk, self.last_brief)
        if self.camera.running and self.camera.faceid.enrolled and self.settings[
                "camera_presence"]:
            since = self.camera.presence.clap()
            if since is not None:
                away = now - since
        if since is None:
            since = min(max(self.last_talk, self.last_brief), now - 3600)
        self.last_brief = now
        text = await self.welcome_text(since, now, away)
        await self.audit.record(self.user, "camera.welcome_back", "ok",
                                {"away_minutes": int((now - since) // 60)})
        self.emit("camera.welcome", {"text": text})
        await self.notify("info", "Welcome back", text)
        await self.voice.say(text)

    async def welcome_text(self, since: float, now: float, away: float | None = None) -> str:
        from jarvis.tools import worlds

        nexora: str | None = None
        if briefing.is_market_day():
            wl = None
            svc = worlds.service()
            if svc is not None:
                import httpx

                try:
                    async with httpx.AsyncClient(timeout=6) as c:
                        r = await c.get(svc[0] + "/api/watchlist",
                                        headers={"X-Nexora": svc[1]})
                        r.raise_for_status()
                        wl = r.json()
                except (httpx.HTTPError, ValueError):
                    wl = None
            nexora = briefing.nexora_text(wl)
        agents = await asyncio.to_thread(briefing.agents_since, briefing.agent_world_db(), since)
        cutoff = dt.datetime.fromtimestamp(since, dt.UTC).replace(tzinfo=None)
        entries = await self.audit.recent(300)
        acts = [(e.action, e.outcome) for e in entries if e.ts >= cutoff
                and str(e.actor).startswith("system:jarvis")]
        notes = await self._notes_since(cutoff)
        return briefing.compose("boss", now - since if away is None else away, nexora,
                                briefing.agents_text(agents), briefing.own_text(acts, notes),
                                period_s=now - since)

    async def _notes_since(self, cutoff: dt.datetime) -> list[str]:
        if self.recent_notes is None:
            return []
        try:
            recent = await self.recent_notes()
        except Exception:  # a briefing without notices is still a briefing
            return []
        return [n.title + (f": {n.body}" if n.body else "") for n in recent
                if n.ts.replace(tzinfo=None) >= cutoff and n.title != "Welcome back"]

    # --- hand signs ---------------------------------------------------------------------------
    async def on_sign(self, sign: str) -> None:
        self.emit("camera.sign", {"sign": sign})
        if sign == "stop":
            self.voice.speaker.stop()
            return
        pending = await self.approvals.pending()
        if len(pending) != 1:  # a sign never guesses which approval you meant
            return
        a = pending[0]
        if any(t in json.dumps(a.details, default=str).lower() for t in RISKY_TAGS):
            await self.voice.say("That one needs a click in Approvals, boss.")
            return
        await self.approvals.decide(self.user, a.id, sign == "yes")
        await self.audit.record(self.user, "camera.sign", "ok",
                                {"sign": sign, "approval_id": a.id})
        await self.voice.say(("Approved: " if sign == "yes" else "Rejected: ") + a.summary[:80])

    # --- 3D printer watch ---------------------------------------------------------------------
    async def _printer_watch(self) -> None:
        strikes, said = 0, 0.0
        while True:
            await asyncio.sleep(PRINTER_EVERY)
            if self.describe is None or not self.camera.running:
                continue
            jpeg = await asyncio.to_thread(self.camera.snapshot_jpeg)
            if jpeg is None:
                continue
            seen = parse_printer(await self.describe(jpeg, PRINTER_LOOK))
            bad = (seen.get("printer_visible") and seen.get("problem") not in (None, "none")
                   and float(seen.get("sure") or 0) >= 0.6)
            strikes = strikes + 1 if bad else 0
            # two looks in a row (3 minutes apart) before warning: one odd frame isn't a fail
            if strikes >= 2 and time.time() - said > 15 * 60:
                said = time.time()
                what = str(seen.get("what") or seen.get("problem"))[:160]
                await self.notify("warning", "Your print may be failing", what)
                await self.voice.say(f"Boss, your print may be failing: {what}. "
                                     "Have a look at the printer.", force=True)

    # --- tools --------------------------------------------------------------------------------
    async def look(self, question: str) -> str:
        if self.describe is None:
            return "No vision model is set up, so I can't see through the camera."
        jpeg = await asyncio.to_thread(self.camera.snapshot_jpeg)
        if jpeg is None:
            return NO_CAMERA
        return (await self.describe(jpeg, question)).strip() or "The vision model gave no answer."


_JSON = re.compile(r"\{.*\}", re.S)


def parse_printer(reply: str) -> dict[str, Any]:
    m = _JSON.search(reply or "")
    if not m:
        return {}
    try:
        out = json.loads(m.group(0))
    except ValueError:
        return {}
    return out if isinstance(out, dict) else {}


def install_tools(box: Any, hub: CameraHub, picture_look: str) -> None:
    from jarvis.core.permissions import Risk
    from jarvis.tools.base import Param, Tool

    async def camera_look(a: dict[str, Any]) -> str:
        q = str(a.get("question") or "What is the person holding up to the camera? Name it, "
                "read any text or labels on it, and add anything useful.")
        return await hub.look(q)

    async def camera_measure(a: dict[str, Any]) -> str:
        return await hub.look(MEASURE_LOOK.format(thing=str(a.get("thing") or "the object")))

    async def camera_model(a: dict[str, Any]) -> str:
        seen = await hub.look(picture_look)
        if seen.startswith(("The camera is off", "No vision")):
            return seen
        return (f"From the webcam, the vision model sees: {seen}\nTo make it, call model_make "
                "with these shapes and sizes and say which sizes are guesses.")

    async def camera_status(a: dict[str, Any]) -> str:
        v = hub.view()
        if not v["running"]:
            return "The camera is off. " + (v["error"] or "Turn it on in Settings > Camera.")
        who = "you're here" if v["owner_here"] else (
            f"I see {v['faces']} face(s), not you" if v["faces"] else "nobody in view")
        face = "" if v["enrolled"] else " I haven't learned your face yet (Settings > Camera)."
        mood = f" You look {v['mood']}." if v["mood"] and v["mood"] != "neutral" else ""
        return f"The camera is on: {who}.{mood}{face}"

    box.add(Tool("camera_look",
                 "Look through the webcam right now: 'what's this?', read a label or a receipt "
                 "the user holds up (do the maths yourself from what's read), or answer a "
                 "question about what's in front of the camera.", Risk.MONITOR, camera_look,
                 {"question": Param("string", "what to look for or answer")},
                 summary=lambda a: "Look through the webcam"))
    box.add(Tool("camera_measure",
                 "Measure a real object the user holds to the webcam (needs a coin, card, ruler "
                 "or sheet of paper in view for scale), e.g. before modelling a case for it.",
                 Risk.MONITOR, camera_measure,
                 {"thing": Param("string", "what to measure")}, ("thing",),
                 summary=lambda a: f"Measure {a.get('thing', 'an object')} on the webcam"))
    box.add(Tool("camera_model",
                 "Get the shapes and sizes of the object in front of the webcam, to build it "
                 "as a 3D model with model_make.", Risk.MONITOR, camera_model,
                 summary=lambda a: "Look at an object to model it"))
    box.add(Tool("camera_status",
                 "Whether the webcam is on, whether the user is in view, and their mood.",
                 Risk.SAFE, camera_status, summary=lambda a: "Camera status"))
