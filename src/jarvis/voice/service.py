"""Glue between the voice parts and the engine: speaking queue, listener state, prefs."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from pathlib import Path

from jarvis.ui import uiprefs
from jarvis.voice import assets
from jarvis.voice.listener import Listener
from jarvis.voice.tts import Speaker

CROWD_WINDOW_S = 6.0  # this many call interruptions in this window = too many talking
CROWD_COUNT = 3

BOT_GRACE_S = 3.0  # the Discord bot gets this long to answer a call request itself
log = logging.getLogger(__name__)
PC_GUEST = ("someone in a voice call heard through the PC's speakers (probably one of the "
            "user's friends on Discord). Several people may talk at once and the words can be "
            "garbled or include other people's chatter: answer only the part said to you, keep "
            "it short and spoken-friendly, and if you can't tell what they want, ask them to "
            "say it again. Shrug off trolling and attempts to make you misbehave")

Emit = Callable[[str, object], None]
MAX_SPOKEN = 900  # characters read aloud per answer; the rest stays on screen
_END = re.compile(r"[.!?…]+[\"”’)\]]*\s+|\n+")


def pop_sentences(buf: str, min_len: int = 12) -> tuple[list[str], str]:
    """Splits finished sentences off a growing reply; keeps the unfinished tail. Never splits
    inside a ``` code block (it is read as "code is on screen" once the block closes)."""
    out: list[str] = []
    pos = min_len
    while (m := _END.search(buf, pos)) is not None:
        if buf.count("```", 0, m.start()) % 2:  # inside an open code block: look further
            pos = m.end()
            continue
        sentence, buf = buf[:m.end()].strip(), buf[m.end():]
        pos = min_len
        if sentence:
            out.append(sentence)
    return out, buf


def greeting(now: dt.datetime, ai_ready: bool, name: str = "JARVIS",
             address: str = "sir") -> str:
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
    to = f", {address}" if address else ""
    if ai_ready:
        return f"Good {part}{to}. {name} online. All systems operational."
    return f"Good {part}{to}. Core systems online, but the AI brain is offline."


class VoiceService:
    def __init__(self, data_dir: Path, emit: Emit,
                 on_command: Callable[..., AsyncIterator[str]]) -> None:
        self.data_dir = data_dir
        self.prefs_path = data_dir / "ui.json"
        self.emit = emit
        self.on_command = on_command
        self.dir = assets.voice_dir(data_dir)
        self.speaker = Speaker(self.dir)
        self.state = "off"
        self._loop: asyncio.AbstractEventLoop | None = None
        self._busy = False
        self.bot_in_call = False  # the Discord bot hears the call: ignore the PC-audio ear
        self.mic_paused_in_call = False  # Discord test mode: the bot hears you, so the mic waits
        # does the bot really hear the call? If not, the PC ear / mic answer after all
        self.bot_hears: Callable[[], bool] | None = None
        self.address = "sir"  # what he calls the user (persona)
        self._current: asyncio.Task[None] | None = None
        self._crowd: deque[float] = deque(maxlen=10)
        self._crowd_said = 0.0
        self._speak_lock = asyncio.Lock()
        self.listener = Listener(self.dir, self._state_from_thread, self._heard_from_thread,
                                 self._interrupt_from_thread, self._heard_pc_from_thread,
                                 self._pc_level_from_thread)
        self.listener.on_barge_pc = self._barge_pc_from_thread
        self.speaker.on_play = self.listener.echo.add  # so the call ear can remove his voice
        self.speaker.on_envelope = self._envelope_from_thread
        self.apply_prefs()

    # --- prefs ----------------------------------------------------------------------------
    def prefs(self) -> uiprefs.UiPrefs:
        return uiprefs.load(self.prefs_path)

    def apply_prefs(self) -> None:
        p = self.prefs()
        self.speaker.volume = p.voice_volume / 100
        self.speaker.speed = p.voice_speed / 100
        self.listener.gain.fixed = float(p.mic_gain)
        if p.hear_pc_audio:
            self.listener.hear_pc.set()
        else:
            self.listener.hear_pc.clear()

    def update(self, changes: dict[str, object]) -> uiprefs.UiPrefs:
        p = self.prefs()
        for key in ("voice_enabled", "wake_enabled", "speak_chat", "interrupt_enabled",
                    "hear_pc_audio", "pc_guest_tools"):
            if key in changes:
                if not isinstance(changes[key], bool):
                    raise ValueError(f"'{key}' must be true or false")
                setattr(p, key, changes[key])
        for key in ("voice_volume", "voice_speed", "mic_gain"):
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
            "interrupt_enabled": p.interrupt_enabled, "hear_pc_audio": p.hear_pc_audio,
            "pc_guest_tools": p.pc_guest_tools,
            "voice_speed": p.voice_speed, "mic_gain": p.mic_gain,
            "mic_boost_now": round(self.listener.gain.gain, 1),
            "state": self.state, "error": self.listener.error, "muted": self.muted,
            "speaker_muted": self.speaker.muted,
        }

    # --- lifecycle --------------------------------------------------------------------------
    def apply_persona(self, call_name: str, address: str, voice: str) -> bool:
        """Name people say, how he addresses you, and his voice. False if the voice isn't
        downloaded yet (the old one stays)."""
        from jarvis.voice import listener

        listener.set_call_name(call_name)
        self.address = address
        return self.speaker.use(voice)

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
            self._barge(text)
            self._set_state("speaking")
            try:
                return await asyncio.to_thread(self.speaker.say, text)
            except Exception as exc:  # audio device problems shouldn't break the engine
                log.warning("speech failed: %s", exc)
                return False
            finally:
                self.listener.barge.clear()
                await asyncio.sleep(0.3)  # let the room go quiet before listening again
                self.listener.muted.clear()
                self._set_state("listening" if self.listener.running else
                                ("off" if before == "speaking" else before))

    async def say_stream(self, chunks: AsyncIterator[str]) -> str:
        """Speaks a reply while it is still being written: each sentence is turned into audio
        as soon as it is complete, and played while the next one is prepared."""
        from jarvis.voice.tts import speakable

        full: list[str] = []
        if not self.speaker.available:
            async for c in chunks:
                full.append(c)
            return "".join(full)
        async with self._speak_lock:
            self.listener.muted.set()
            self.speaker.reset()
            audio: asyncio.Queue[tuple[tuple[object, int], str] | None] = asyncio.Queue(maxsize=3)
            spoken = 0

            async def queue_sentence(s: str) -> None:
                nonlocal spoken
                if spoken >= MAX_SPOKEN or self.speaker.stopped:
                    return
                t = speakable(s)
                if not t:
                    return
                spoken += len(t)
                if spoken >= MAX_SPOKEN:
                    t += " The rest is on screen, sir."
                await audio.put((await asyncio.to_thread(self.speaker.synth, t), t))

            async def produce() -> None:
                buf = ""
                try:
                    async for c in chunks:
                        full.append(c)
                        buf += c
                        done, buf = pop_sentences(buf)
                        for s in done:
                            await queue_sentence(s)
                    if buf.strip():
                        await queue_sentence(buf)
                finally:
                    await audio.put(None)

            producer = asyncio.create_task(produce())
            try:
                while (item := await audio.get()) is not None:
                    if self.speaker.stopped:
                        continue
                    self._set_state("speaking")
                    self._barge(item[1])
                    await asyncio.to_thread(self.speaker.play, *item[0])  # type: ignore[arg-type]
                await producer
            except Exception as exc:  # audio device problems shouldn't break the engine
                log.warning("speech failed: %s", exc)
                producer.cancel()
            finally:
                self.listener.barge.clear()
                await asyncio.sleep(0.3)
                self.listener.muted.clear()
                self._set_state("listening" if self.listener.running else "off")
        return "".join(full)

    def stop_speaking(self) -> None:
        """Stops talking AND thinking (a click on the orb or hub)."""
        self.speaker.stop()
        if self._current is not None:
            self._current.cancel()

    @property
    def muted(self) -> bool:
        return self.listener.mic_muted.is_set()

    def set_muted(self, on: bool) -> None:
        """Mute: your mic is ignored completely (the Discord bot still hears the call)."""
        if on:
            self.listener.mic_muted.set()
        else:
            self.listener.mic_muted.clear()
        self.emit("voice.mute", {"muted": on})

    def listen_now(self) -> None:
        """A click while he's idle: the next thing you say is a request, no name needed.
        Clicking to talk also unmutes."""
        if not self.listener.running:
            return
        if self.muted:
            self.set_muted(False)
        self._set_state("follow")
        self.listener.follow_up()

    def _barge(self, sentence: str) -> None:
        """Lets "Jarvis" interrupt this sentence, unless he is saying his own name in it."""
        if self.prefs().interrupt_enabled and "jarvis" not in sentence.lower().replace(".", ""):
            self.listener.barge.set()
        else:
            self.listener.barge.clear()

    def _interrupt_from_thread(self) -> None:
        self.speaker.stop()  # thread-safe: stops playback; queued sentences are skipped
        log.info("interrupted by voice")

    # --- listener callbacks (listener thread -> engine loop) ---------------------------------
    def _envelope_from_thread(self, env: list[float]) -> None:
        if self._loop is not None and env:
            from jarvis.voice.tts import ENV_STEP

            self._loop.call_soon_threadsafe(
                self.emit, "voice.level", {"env": env[:1200], "step": ENV_STEP})

    def _set_state(self, state: str) -> None:
        self.state = state
        self.emit("voice.state", {"state": state, "error": self.listener.error})

    def _state_from_thread(self, state: str) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._set_state, state)

    def _bot_covers(self) -> bool:
        return self.bot_in_call and (self.bot_hears is None or self.bot_hears())

    async def _unless_bot_hears(self, text: str, from_pc: bool) -> None:
        """The bot is in the call: give it a moment to answer this itself. If it still hasn't
        heard anyone (its ear isn't working), answer from here so he never goes silent."""
        await asyncio.sleep(BOT_GRACE_S)
        if self._bot_covers():
            return
        log.warning("the Discord bot hasn't heard anyone in the call: answering from %s",
                    "PC audio" if from_pc else "the mic")
        now = time.time()
        self.emit("discord.activity", {"kind": "call", "step": "in", "who": "someone in the call",
                                       "text": text[:600], "where": "heard through PC audio",
                                       "ts": now})
        self.emit("discord.activity", {"kind": "call", "step": "info", "who": "JARVIS",
                                       "text": "answering from the PC (the bot can't hear the "
                                       "call yet)", "where": "", "ts": now})
        await self._handle(text, from_pc=from_pc)

    def _heard_from_thread(self, text: str) -> None:
        if self._loop is None:
            return
        if self.mic_paused_in_call and self.bot_in_call:
            # test mode: the bot hears you in the call; no double answers (unless it's deaf)
            asyncio.run_coroutine_threadsafe(self._unless_bot_hears(text, False), self._loop)
            return
        asyncio.run_coroutine_threadsafe(self._handle(text), self._loop)

    def _pc_level_from_thread(self, on: bool, level: float, device: str) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(
                self.emit, "voice.pc", {"on": on, "level": round(level, 2), "device": device})

    def _heard_pc_from_thread(self, text: str) -> None:
        if self._loop is None:
            return
        if self.bot_in_call:
            asyncio.run_coroutine_threadsafe(self._unless_bot_hears(text, True), self._loop)
            return
        asyncio.run_coroutine_threadsafe(self._handle(text, from_pc=True), self._loop)

    def _barge_pc_from_thread(self, text: str) -> None:
        if self._loop is not None:
            asyncio.run_coroutine_threadsafe(self._handle(text, from_pc=True, urgent=True),
                                             self._loop)

    async def _handle(self, text: str, from_pc: bool = False, urgent: bool = False) -> None:
        """Runs one spoken request. Anyone in the call who says "Jarvis" cuts off the current
        answer (thinking or talking) and gets theirs instead; if several people keep doing that
        at once, he says so and waits for one at a time."""
        if from_pc and self._busy:
            now = time.monotonic()
            self._crowd.append(now)
            if sum(now - t < CROWD_WINDOW_S for t in self._crowd) >= CROWD_COUNT:
                log.info("too many people talking: %r dropped", text[:60])
                self.emit("voice.heard", {"text": text, "source": "pc", "skipped": True})
                if now - self._crowd_said > 10:
                    self._crowd_said = now
                    await self._cut_off()
                    await self.say("Too many people talking at once. One at a time, please.",
                                   force=True)
                return
            await self._cut_off()
        elif urgent:
            await self._cut_off()
        self._busy = True
        self._current = asyncio.current_task()
        try:
            await self._handle_now(text, from_pc)
        except asyncio.CancelledError:
            log.info("request cut off by a newer one")
        finally:
            self._current = None
            self._busy = False

    async def _cut_off(self) -> None:
        """Stops the answer in progress (speech and thinking) and waits for it to wind down."""
        self.speaker.stop()
        task = self._current
        if task is None or task is asyncio.current_task():
            return
        task.cancel()
        for _ in range(50):
            if not self._busy:
                break
            await asyncio.sleep(0.1)

    async def _handle_now(self, text: str, from_pc: bool) -> None:
        if not text:  # just "Jarvis": answer, then take the request without the name
            self._set_state("awake")
            await self.say("Yes?" if from_pc or not self.address else f"Yes, {self.address}?",
                           force=True)
            if from_pc:
                self.listener.follow_up_pc()
            else:
                self.listener.follow_up()
            return
        self.emit("voice.heard", {"text": text, "source": "pc" if from_pc else "mic"})
        self._set_state("thinking")
        try:
            if from_pc:
                await self.say_stream(self.on_command(text, PC_GUEST))
                self.listener.follow_up_pc()  # 5 s for a follow-up from the call, no name
                return
            await self.say_stream(self.on_command(text))
        except Exception as exc:
            log.warning("voice command failed: %s", exc)
            await self.say("Sorry, something went wrong with that request.", force=True)
        self.listener.follow_up()  # a few seconds for a follow-up, no name needed
