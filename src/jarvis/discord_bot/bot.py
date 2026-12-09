"""JARVIS's Discord bot. It follows you: when you (DISCORD_OWNER_ID) join a voice channel in a
server the bot is in, it joins too, and leaves when you leave. /jarvis-join and /jarvis-leave
work as well. Everyone else in the channel is heard separately (your own voice is skipped: your
mic already reaches JARVIS on the PC). "Jarvis, ..." gets an answer spoken into the call.

Intents: Guilds + Voice States only (no message content, no member list)."""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import numpy as np

from jarvis.discord_bot import dave
from jarvis.discord_bot.ear import CallEar

log = logging.getLogger(__name__)

Ask = Callable[[str, str], AsyncIterator[str]]   # (speaker name, request) -> answer chunks
Synth = Callable[[str], tuple[np.ndarray, int]]  # text -> (float audio, sample rate)
CROWD_N, CROWD_S = 3, 6.0  # this many requests this fast = too many people at once


def to_discord_pcm(audio: np.ndarray, rate: int) -> bytes:
    """float mono audio -> 48 kHz stereo int16 (what Discord plays)."""
    n = int(len(audio) * 48000 / rate)
    x = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
    s = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    return np.repeat(s, 2).tobytes()


def split_sentences(buf: str) -> tuple[list[str], str]:
    import re

    parts = re.split(r"(?<=[.!?])\s+|\n+", buf)
    return [p for p in parts[:-1] if p.strip()], parts[-1]


class JarvisBot:
    def __init__(self, token: str, owner_id: int | None, transcribe: Callable[[np.ndarray], str],
                 ask: Ask, synth: Synth, emit: Callable[[str, object], None],
                 on_left: Callable[[], Awaitable[None]] | None = None) -> None:
        self.token, self.owner_id = token, owner_id
        self.ask, self.synth, self.emit, self.on_left = ask, synth, emit, on_left
        self.ear = CallEar(transcribe, self._request_from_thread, self._called_from_thread)
        self.client: Any = None
        self.vc: Any = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.state = "off"
        self.error = ""
        self._answer: asyncio.Task[None] | None = None
        self._crowd: deque[float] = deque(maxlen=10)
        self._crowd_said = 0.0
        self._speaking = False

    # --- status -----------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        ch = getattr(self.vc, "channel", None)
        user = getattr(self.client, "user", None)
        return {"state": self.state, "error": self.error, "bot": str(user) if user else "",
                "channel": f"{ch.guild.name} / {ch.name}" if ch is not None else "",
                "people": [m.display_name for m in getattr(ch, "members", [])
                           if not m.bot and m.id != self.owner_id] if ch is not None else [],
                "heard": [f"{n}: {t}" for n, t in self.ear.heard],
                "decrypted": dave.stats["ok"], "decrypt_failed": dave.stats["fail"]}

    def _set(self, state: str, error: str = "") -> None:
        self.state, self.error = state, error
        self.emit("discord.bot", self.status())

    # --- lifecycle --------------------------------------------------------------------------
    async def run(self) -> None:
        import discord
        from discord import app_commands
        from discord.ext import voice_recv

        dave.install()
        self.loop = asyncio.get_running_loop()
        intents = discord.Intents.none()
        intents.guilds = True
        intents.voice_states = True
        client = discord.Client(intents=intents)
        tree = app_commands.CommandTree(client)
        self.client = client
        bot = self

        class Sink(voice_recv.AudioSink):  # type: ignore[misc]
            def wants_opus(self) -> bool:
                return False

            def write(self, user: Any, data: Any) -> None:
                if user is None or getattr(user, "bot", False) or user.id == bot.owner_id:
                    return
                bot.ear.feed(user.id, getattr(user, "display_name", str(user)), data.pcm)

            def cleanup(self) -> None:
                pass

        self._sink_cls = Sink

        @tree.command(name="jarvis-join", description="JARVIS joins your voice channel")
        async def join(inter: discord.Interaction) -> None:
            ch = getattr(getattr(inter.user, "voice", None), "channel", None)
            if ch is None:
                await inter.response.send_message("Join a voice channel first.", ephemeral=True)
                return
            await inter.response.send_message(f"Joining {ch.name}.", ephemeral=True)
            await self.join(ch)

        @tree.command(name="jarvis-leave", description="JARVIS leaves the voice channel")
        async def leave(inter: discord.Interaction) -> None:
            await inter.response.send_message("Leaving.", ephemeral=True)
            await self.leave()

        @client.event
        async def on_ready() -> None:
            log.info("Discord bot online as %s", client.user)
            try:
                await tree.sync()
            except discord.HTTPException as exc:
                log.warning("couldn't register slash commands: %s", exc)
            self._set("online")
            owner_ch = self._owner_channel()
            if owner_ch is not None:
                await self.join(owner_ch)

        @client.event
        async def on_voice_state_update(member: Any, before: Any, after: Any) -> None:
            if member.id == self.owner_id and before.channel != after.channel:
                if after.channel is not None:
                    await self.join(after.channel)  # follow you
                elif self.vc is not None:
                    await self.leave()
            elif self.vc is not None and member.id != getattr(client.user, "id", None):
                if before.channel == self.vc.channel and after.channel != self.vc.channel:
                    self.ear.forget(member.id)
                self.emit("discord.bot", self.status())

        self.ear.start()
        self._set("connecting")
        try:
            await client.start(self.token)
        except discord.LoginFailure:
            self._set("error", "Discord rejected the token: reset it in the Developer Portal "
                               "and put the new one in .env as DISCORD_TOKEN")
        except Exception as exc:
            self._set("error", f"{exc.__class__.__name__}: {exc}")
            log.exception("Discord bot stopped")
        finally:
            self.ear.stop()
            if self.state != "error":
                self._set("off")

    async def close(self) -> None:
        await self.leave()
        if self.client is not None:
            await self.client.close()

    def _owner_channel(self) -> Any:
        if self.owner_id is None or self.client is None:
            return None
        for g in self.client.guilds:
            m = g.get_member(self.owner_id)
            vs = getattr(m, "voice", None) if m is not None else None
            if vs is not None and vs.channel is not None:
                return vs.channel
        return None

    async def join(self, channel: Any) -> None:
        from discord.ext import voice_recv

        if self.vc is not None and self.vc.channel == channel and self.vc.is_connected():
            return
        await self.leave()
        try:
            self.vc = await channel.connect(cls=voice_recv.VoiceRecvClient, self_deaf=False)
            self.vc.listen(self._sink_cls())
            self._set("in-call")
            log.info("joined %s / %s", channel.guild.name, channel.name)
        except Exception as exc:
            self.vc = None
            self._set("error", f"couldn't join {channel.name}: {exc}")
            log.exception("voice join failed")

    async def leave(self) -> None:
        self.stop_talking()
        if self.vc is not None:
            vc, self.vc = self.vc, None
            with contextlib.suppress(Exception):  # already stopped
                vc.stop_listening()
            await vc.disconnect(force=True)
            await self.forget()
            self._set("online")

    async def forget(self) -> None:
        """Nothing from a call is kept after leaving: audio, what was heard, the conversation."""
        self.ear.clear()
        self._crowd.clear()
        if self.on_left is not None:
            try:
                await self.on_left()
            except Exception:
                log.exception("couldn't delete the call's conversation")

    # --- hearing (ear worker thread -> loop) ------------------------------------------------
    def _request_from_thread(self, uid: int, name: str, text: str) -> None:
        if self.loop is not None:
            asyncio.run_coroutine_threadsafe(self.handle(uid, name, text), self.loop)

    def _called_from_thread(self, uid: int, name: str) -> None:
        if self.loop is not None and self._speaking:
            self.loop.call_soon_threadsafe(self.stop_talking)

    def stop_talking(self) -> None:
        if self.vc is not None and self.vc.is_playing():
            self.vc.stop()
        if self._answer is not None and not self._answer.done():
            self._answer.cancel()

    async def handle(self, uid: int, name: str, text: str) -> None:
        """One request: cuts off the answer in progress; a crowd gets told to take turns."""
        now = time.monotonic()
        self._crowd.append(now)
        self.emit("discord.heard", {"name": name})
        if sum(now - t < CROWD_S for t in self._crowd) >= CROWD_N:
            if now - self._crowd_said > 10:
                self._crowd_said = now
                self.stop_talking()
                await self._say_all(["Too many people talking at once. One at a time, please."])
            return
        self.stop_talking()
        self._answer = asyncio.current_task()  # type: ignore[assignment]
        try:
            await self._speak_stream(self.ask(name, text))
            self.ear.follow_up(uid)
        except asyncio.CancelledError:
            log.info("answer to %s cut off", name)

    async def _speak_stream(self, chunks: AsyncIterator[str]) -> None:
        buf = ""
        async for c in chunks:
            buf += c
            done, buf = split_sentences(buf)
            await self._say_all(done)
        if buf.strip():
            await self._say_all([buf])

    async def _say_all(self, sentences: list[str]) -> None:
        import discord

        for s in sentences:
            from jarvis.voice.tts import speakable

            t = speakable(s)
            if not t or self.vc is None or not self.vc.is_connected():
                continue
            audio, rate = await asyncio.to_thread(self.synth, t)
            done = asyncio.Event()
            loop = asyncio.get_running_loop()
            src = discord.PCMAudio(io.BytesIO(to_discord_pcm(audio, rate)))
            self._speaking = True
            try:
                self.vc.play(src, after=lambda _e, d=done, lp=loop: lp.call_soon_threadsafe(d.set))
                await done.wait()
            finally:
                self._speaking = False


async def run_bot(bot: JarvisBot, on_exit: Callable[[], Awaitable[None]] | None = None) -> None:
    try:
        await bot.run()
    finally:
        if on_exit is not None:
            await on_exit()
