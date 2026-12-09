"""Glue between the voice parts and the engine: speaking queue, listener state, prefs."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from jarvis.ui import uiprefs
from jarvis.voice import assets
from jarvis.voice.listener import Listener
from jarvis.voice.tts import Speaker

log = logging.getLogger(__name__)

Emit = Callable[[str, object], None]


def greeting(now: dt.datetime, ai_ready: bool) -> str:
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
    if ai_ready:
        return f"Good {part}, sir. JARVIS online. All systems operational."
    return f"Good {part}, sir. Core systems online, but the AI brain is offline."


class VoiceService:
    def __init__(self, data_dir: Path, emit: Emit,
                 on_command: Callable[[str], Awaitable[str]]) -> None:
        self.data_dir = data_dir
        self.prefs_path = data_dir / "ui.json"
        self.emit = emit
        self.on_command = on_command
        self.dir = assets.voice_dir(data_dir)
        self.speaker = Speaker(self.dir)
        self.state = "off"
        self._loop: asyncio.AbstractEventLoop | None = None
        self._speak_lock = asyncio.Lock()
        self.listener = Listener(self.dir, self._state_from_thread, self._heard_from_thread)
        self.apply_prefs()

    # --- prefs ----------------------------------------------------------------------------
    def prefs(self) -> uiprefs.UiPrefs:
        return uiprefs.load(self.prefs_path)

    def apply_prefs(self) -> None:
        p = self.prefs()
        self.speaker.volume = p.voice_volume / 100
        self.speaker.speed = p.voice_speed / 100

    def update(self, changes: dict[str, object]) -> uiprefs.UiPrefs:
        p = self.prefs()
        for key in ("voice_enabled", "wake_enabled", "speak_chat"):
            if key in changes:
                if not isinstance(changes[key], bool):
                    raise ValueError(f"'{key}' must be true or false")
                setattr(p, key, changes[key])
        for key in ("voice_volume", "voice_speed"):
            if key in changes:
                v = changes[key]
                if not isinstance(v, int) or isinstance(v, bool):
                    raise ValueError(f"'{key}' must be a whole number")
                setattr(p, key, v)
        p.clamp()
        uiprefs.save(self.prefs_path, p)
        self.apply_prefs()
        return p

    def status(self) -> dict[str, object]:
        p = self.prefs()
        return {
            "files": {g: assets.ready(self.data_dir, g) for g in ("tts", "wake", "stt")},
            "voice_enabled": p.voice_enabled, "wake_enabled": p.wake_enabled,
            "speak_chat": p.speak_chat, "voice_volume": p.voice_volume,
            "voice_speed": p.voice_speed, "state": self.state, "error": self.listener.error,
        }

    # --- lifecycle --------------------------------------------------------------------------
    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        await self.sync_listener()

    async def sync_listener(self) -> None:
        p = self.prefs()
        files = assets.ready(self.data_dir, "wake") and assets.ready(self.data_dir, "stt")
        want = p.wake_enabled and files
        if want and not self.listener.running:
            self.listener.start()
        elif not want and self.listener.running:
            await asyncio.to_thread(self.listener.stop)

    async def stop(self) -> None:
        self.speaker.stop()
        if self.listener.running:
            await asyncio.to_thread(self.listener.stop)

    # --- speaking ----------------------------------------------------------------------------
    async def say(self, text: str, force: bool = False) -> bool:
        if not self.speaker.available or not (force or self.prefs().voice_enabled):
            return False
        async with self._speak_lock:
            before = self.state
            self.listener.muted.set()
            self._set_state("speaking")
            try:
                return await asyncio.to_thread(self.speaker.say, text)
            except Exception as exc:  # audio device problems shouldn't break the engine
                log.warning("speech failed: %s", exc)
                return False
            finally:
                await asyncio.sleep(0.3)  # let the room go quiet before listening again
                self.listener.muted.clear()
                self._set_state("listening" if self.listener.running else
                                ("off" if before == "speaking" else before))

    def stop_speaking(self) -> None:
        self.speaker.stop()

    # --- listener callbacks (listener thread -> engine loop) ---------------------------------
    def _set_state(self, state: str) -> None:
        self.state = state
        self.emit("voice.state", {"state": state, "error": self.listener.error})

    def _state_from_thread(self, state: str) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._set_state, state)

    def _heard_from_thread(self, text: str) -> None:
        if self._loop is not None:
            asyncio.run_coroutine_threadsafe(self._handle(text), self._loop)

    async def _handle(self, text: str) -> None:
        if not text:  # just "Jarvis": answer, then take the request without the name
            self._set_state("awake")
            await self.say("Yes, sir?", force=True)
            self.listener.follow_up()
            return
        self.emit("voice.heard", {"text": text})
        self._set_state("thinking")
        try:
            reply = await self.on_command(text)
        except Exception as exc:
            log.warning("voice command failed: %s", exc)
            reply = "I'm sorry, sir, something went wrong with that request."
        await self.say(reply, force=True)
        self.listener.follow_up()  # a few seconds for a follow-up, no name needed
