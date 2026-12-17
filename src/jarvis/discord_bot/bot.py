"""JARVIS's Discord bot. He joins a voice channel only when told: the app's Join button or
/jarvis-join. He leaves with /jarvis-leave, the Leave button, or when you (DISCORD_OWNER_ID)
leave his call. Nobody in Discord can use his PC tools (web search only); ignored people,
spammers and floods are handled in guard.py. Everyone in the channel is heard separately (your
own voice is skipped unless test mode is on: your mic already reaches JARVIS on the PC).
"Jarvis, ..." gets an answer spoken into the call.

Text: @mention him, reply to him, use /jarvis, or DM him (owner only): see text.py.
Intents: Guilds, Voice States, Guild/DM Messages (no privileged Message Content intent: Discord
only gives the bot the text of messages that mention it, reply to it, or are DMs)."""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import discord
import numpy as np

from jarvis.discord_bot import dave
from jarvis.discord_bot import server_settings as ss
from jarvis.discord_bot.ear import CallEar
from jarvis.discord_bot.guard import IGNORED, MUTED, OVERLOAD, RESTING, SPAM, CallGuard
from jarvis.discord_bot.images import (
    ASK_ABOUT,
    LOOK,
    pick_images,
    picture_request,
    shrink,
    with_pictures,
)
from jarvis.discord_bot.live import (
    WEB_TOOLS,
    LiveCard,
    LivePanel,
    post_text,
    should_post,
    sources,
    tool_words,
)
from jarvis.discord_bot.routing import call_picture
from jarvis.discord_bot.text import (
    FRIEND_TURNS,
    Cooldown,
    FriendChat,
    clean_prompt,
    says_name,
    split_message,
)

# view channels, send, embed links, attach files, read history, connect, speak, voice activity
INVITE_PERMISSIONS = 1024 | 2048 | 16384 | 32768 | 65536 | 1048576 | 2097152 | 33554432

log = logging.getLogger(__name__)

# (speaker name, request, speaker's Discord id, tool callback) -> answer chunks
Ask = Callable[[str, str, int, Callable[[dict[str, Any]], None] | None], AsyncIterator[str]]
Synth = Callable[[str], tuple[np.ndarray, int]]  # text -> (float audio, sample rate)
# (channel id, where e.g. "Server / #general", author name, text, is the owner) -> the answer
AskText = Callable[[int, str, str, str, bool], Awaitable[str]]
See = Callable[[bytes, str], Awaitable[str]]  # (picture, question) -> what the eyes see
IgnoreSaved = Callable[[dict[int, str]], Awaitable[None]]  # the ignore list changed: save it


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
                 on_left: Callable[[], Awaitable[None]] | None = None,
                 ask_text: AskText | None = None,
                 forget_all: Callable[[], Awaitable[None]] | None = None) -> None:
        self.token, self.owner_id = token, owner_id
        self.ask, self.synth, self.emit, self.on_left = ask, synth, emit, on_left
        self.ask_text, self.forget_all = ask_text, forget_all
        self.see: See | None = None  # the vision model, for pictures people post
        self._typing_lock = asyncio.Lock()  # one text answer at a time (one local brain)
        self._cool = Cooldown()
        self.friend = FriendChat()
        self.ask_friend: AskText | None = None  # set by the engine: talking to the AI friend
        # set by the engine: /jarvis-status (anyone), /jarvis-mode and /jarvis-model (owner)
        self.stats: Callable[[], Awaitable[dict[str, Any]]] | None = None
        self.set_mode: Callable[[str], Awaitable[str]] | None = None
        self.set_model: Callable[[str, str], Awaitable[str]] | None = None
        self.icons: dict[str, Any] = {}  # the panel's app-emoji icons
        self.muted = False  # muted in Discord: he stays in the call but says nothing
        self.hear_owner = False  # test mode: hear you in the call too (your PC mic waits)
        # answer server messages that just say "jarvis" (not only @mentions). Needs the
        # privileged Message Content intent, switched on in the Discord Developer Portal.
        self.name_trigger = False
        # (prompt) -> saved picture file; raises ValueError with a reason (set by the engine)
        self.make_picture: Callable[[str], Awaitable[Path]] | None = None
        # (what) -> (JPEG, credit) from the web; (what) -> (PNG of the Paint canvas, result)
        # the owner's server setup (Discord page): server, where he may talk, what he may do
        self.settings: dict[str, Any] = ss.clean(None)
        self.on_ready_setup: Callable[[], Awaitable[None]] | None = None  # auto setup
        self.web_picture: Callable[[str], Awaitable[tuple[bytes, str]]] | None = None
        self.paint_picture: Callable[[str], Awaitable[tuple[bytes | None, str]]] | None = None
        self.card: LiveCard | None = None  # the live status card in the call's text chat
        self.panel = LivePanel(self._members)
        self._ticker: asyncio.Task[None] | None = None
        # call audio counters (for the log every 20 s in a call; no audio or words kept)
        self.audio = {"frames": 0, "no_user": 0, "owner": 0, "fed": 0}
        self.ear = CallEar(transcribe, self._request_from_thread, self._called_from_thread)
        self.client: Any = None
        self.vc: Any = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.state = "off"
        self.error = ""
        self._answer: asyncio.Task[None] | None = None
        # ignore list, spam and overload limits (see guard.py)
        self.guard = CallGuard()
        self.on_ignored: IgnoreSaved | None = None  # set by the engine: saves the ignore list
        self._said_at: dict[str, float] = {}  # when each warning was last said (no repeats)
        self._speaking = False

    # --- status -----------------------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        ch = getattr(self.vc, "channel", None)
        user = getattr(self.client, "user", None)
        return {"state": self.state, "error": self.error, "bot": str(user) if user else "",
                "channel": f"{ch.guild.name} / {ch.name}" if ch is not None else "",
                "people": [m.display_name + (" (you)" if m.id == self.owner_id else "")
                           for m in getattr(ch, "members", []) if not m.bot]
                          if ch is not None else [],
                "heard": [f"{n}: {t}" for n, t in self.ear.heard],
                "decrypted": dave.stats["ok"], "decrypt_failed": dave.stats["fail"],
                "test_mode": self.hear_owner, "muted": self.muted,
                "ignored": [{"id": str(k), "name": v} for k, v in self.guard.ignored.items()],
                # ids as text: JavaScript can't hold Discord's 64-bit ids as numbers
                "members": [{"id": str(m.id), "name": m.display_name}
                            for m in getattr(ch, "members", [])
                            if not m.bot and m.id != self.owner_id] if ch is not None else []}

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
        intents.guild_messages = True  # only mentions/replies carry text (no privileged intent)
        intents.dm_messages = True
        intents.guild_typing = True  # to see when the AI friend is typing
        if self.name_trigger:
            intents.message_content = True  # privileged: on in the Developer Portal too
        client = discord.Client(intents=intents)
        tree = app_commands.CommandTree(client)
        self.client = client
        bot = self

        class Sink(voice_recv.AudioSink):  # type: ignore[misc]
            def wants_opus(self) -> bool:
                return False

            def write(self, user: Any, data: Any) -> None:
                a = bot.audio
                a["frames"] += 1
                uid = getattr(user, "id", None)
                if uid is None:  # Discord hasn't said whose voice this is yet: ask by ssrc
                    try:
                        uid = bot.vc._get_id_from_ssrc(data.packet.ssrc)  # type: ignore[union-attr]
                    except Exception:
                        uid = None
                    if uid is None:
                        a["no_user"] += 1
                        return
                    user = bot.vc.guild.get_member(uid) if bot.vc is not None else None
                if getattr(user, "bot", False) or bot.guard.is_ignored(uid):
                    return
                if uid == bot.owner_id and not bot.hear_owner:
                    a["owner"] += 1
                    return
                a["fed"] += 1
                bot.ear.feed(uid, getattr(user, "display_name", None) or "someone", data.pcm)

            def cleanup(self) -> None:
                pass

        self._sink_cls = Sink

        @tree.command(name="jarvis-join", description="JARVIS joins your voice channel (or, "
                      "for his owner, any voice channel)")
        @discord.app_commands.describe(channel="Owner only: a voice channel to join without "
                                               "being in it")
        async def join(inter: discord.Interaction,
                       channel: discord.VoiceChannel | None = None) -> None:
            if channel is not None and inter.user.id != self.owner_id:
                await inter.response.send_message("Only my owner can send me to another call.",
                                                  ephemeral=True)
                return
            ch = channel or getattr(getattr(inter.user, "voice", None), "channel", None)
            if ch is None:
                await inter.response.send_message("Join a voice channel first.", ephemeral=True)
                return
            await inter.response.send_message(f"Joining {ch.name}.", ephemeral=True)
            await self.join(ch)

        @tree.command(name="jarvis-leave", description="JARVIS leaves the voice channel")
        async def leave(inter: discord.Interaction) -> None:
            await inter.response.send_message("Leaving.", ephemeral=True)
            await self.leave()

        @tree.command(name="jarvis", description="Ask JARVIS something")
        @app_commands.describe(question="What do you want to ask?")
        async def ask_cmd(inter: discord.Interaction, question: str) -> None:
            await inter.response.defer(thinking=True)
            answer = await self._answer_text(inter.channel_id or 0, _where(inter.channel),
                                             inter.user.display_name, question[:1500],
                                             inter.user.id)
            parts = split_message(answer) or ["(no answer)"]
            none = discord.AllowedMentions.none()
            await inter.followup.send(parts[0], allowed_mentions=none)
            for p in parts[1:]:
                await inter.followup.send(p, allowed_mentions=none)

        @tree.command(name="jarvis-ignore", description="JARVIS ignores someone (owner)")
        @app_commands.describe(who="The person he should not listen to")
        async def ignore_cmd(inter: discord.Interaction, who: discord.Member) -> None:
            if inter.user.id != self.owner_id:
                await inter.response.send_message("Only my owner can do that.", ephemeral=True)
                return
            if who.id == self.owner_id:
                await inter.response.send_message("I can't ignore you.", ephemeral=True)
                return
            await self.set_ignored(who.id, who.display_name, True)
            await inter.response.send_message(f"Ignoring {who.display_name}.", ephemeral=True)

        @tree.command(name="jarvis-unignore", description="JARVIS listens to someone again (owner)")
        @app_commands.describe(who="The person he should listen to again")
        async def unignore_cmd(inter: discord.Interaction, who: discord.Member) -> None:
            if inter.user.id != self.owner_id:
                await inter.response.send_message("Only my owner can do that.", ephemeral=True)
                return
            await self.set_ignored(who.id, who.display_name, False)
            await inter.response.send_message(f"Listening to {who.display_name} again.",
                                              ephemeral=True)

        @tree.command(name="jarvis-panel", description="JARVIS control panel")
        async def panel_cmd(inter: discord.Interaction) -> None:
            from jarvis.discord_bot.panel import open_panel

            await open_panel(self, inter)

        @tree.command(name="jarvis-friend", description="Start a chat with your AI friend (owner)")
        @app_commands.describe(topic="What should they talk about? (anything)")
        async def friend_cmd(inter: discord.Interaction, topic: str = "anything you like") -> None:
            if inter.user.id != self.owner_id:
                await inter.response.send_message("Only my owner can do that.", ephemeral=True)
                return
            if self.friend.friend_id is None:
                await inter.response.send_message(
                    "Set your AI friend's bot ID in JARVIS → Settings → Discord bot first.",
                    ephemeral=True)
                return
            await inter.response.send_message(f"Starting a chat about: {topic[:200]}",
                                              ephemeral=True)
            await self.start_friend_chat(inter.channel, topic)

        @client.event
        async def on_typing(channel: Any, user: Any, when: Any) -> None:
            if (self.friend.friend_id is not None and user.id == self.friend.friend_id
                    and channel.id == self.friend.channel_id):
                self.friend.saw_typing()

        @client.event
        async def on_message(msg: Any) -> None:
            me = client.user
            if me is None or msg.author.id == me.id:
                return
            if self.friend.friend_id is not None and msg.author.id == self.friend.friend_id:
                await self._from_friend(msg, me.id)
                return
            if msg.author.bot or self.guard.is_ignored(msg.author.id):
                return
            if (msg.author.id == self.owner_id and self.friend.active
                    and re.search(r"\bjarvis\W+stop\b", msg.content or "", re.I)):
                self.friend.stop()
                await msg.reply("Stopped the AI chat.", mention_author=False)
                return
            is_dm = msg.guild is None
            if is_dm and msg.author.id != self.owner_id:
                return  # DMs: only you
            ref = getattr(getattr(msg, "reference", None), "resolved", None)
            to_me = (is_dm or me in msg.mentions
                     or getattr(getattr(ref, "author", None), "id", None) == me.id
                     or (self.name_trigger and says_name(msg.content or "")))
            if not to_me:
                return
            if not is_dm and msg.author.id != self.owner_id and (
                    not self.settings["text_replies"]
                    or ss.mode_of(msg.channel.id, getattr(msg.channel, "name", ""),
                                  self.settings) == ss.NEVER):
                return  # the owner keeps him quiet there
            text = clean_prompt(msg.content or "", me.id)
            pictures = pick_images(msg.attachments) or pick_images(
                getattr(ref, "attachments", None))  # or the message they replied to
            if not text and pictures:
                text = ASK_ABOUT
            if not text:
                await msg.reply("Yes? Ask me anything.", mention_author=False)
                return
            if not self._cool.ready(msg.author.id):
                with contextlib.suppress(discord.HTTPException):
                    await msg.add_reaction("⏳")  # hourglass: slow down
                return
            want = picture_request(text) if not pictures else None
            if want and self.make_picture is not None:
                await self._send_picture(msg, want)
                return
            async with msg.channel.typing():
                if pictures:
                    text = await self._look(pictures, text, _where(msg.channel))
                answer = await self._answer_text(msg.channel.id, _where(msg.channel),
                                                 msg.author.display_name, text, msg.author.id)
            none = discord.AllowedMentions.none()
            for i, part in enumerate(split_message(answer) or ["(no answer)"]):
                if i == 0:
                    await msg.reply(part, mention_author=False, allowed_mentions=none)
                else:
                    await msg.channel.send(part, allowed_mentions=none)

        @client.event
        async def on_ready() -> None:
            log.info("Discord bot online as %s", client.user)
            try:
                await tree.sync()
            except discord.HTTPException as exc:
                log.warning("couldn't register slash commands: %s", exc)
            from jarvis.discord_bot.panel import ensure_icons

            self.icons = await ensure_icons(client)
            self._set("online")  # he joins a call only when told (Join button, /jarvis-join)
            if self.on_ready_setup is not None:
                try:
                    await self.on_ready_setup()   # first time: finds the owner's server
                except Exception:
                    log.exception("Discord auto setup failed")

        @client.event
        async def on_voice_state_update(member: Any, before: Any, after: Any) -> None:
            if self.vc is not None and before.channel != after.channel:
                self.emit("discord.bot", self.status())  # who's in the call changed
            if member.id == self.owner_id and before.channel != after.channel:
                # you left his call: he leaves too (he never joins or follows on his own)
                if self.vc is not None and before.channel == self.vc.channel:
                    await self.leave()
            elif self.vc is not None and member.id != getattr(client.user, "id", None):
                if before.channel == self.vc.channel and after.channel != self.vc.channel:
                    self.ear.forget(member.id)
                self.emit("discord.bot", self.status())

        self.ear.start()
        keep = asyncio.create_task(self._keep_going())
        presence = asyncio.create_task(self._presence_loop())
        diag = asyncio.create_task(self._audio_log_loop())
        self._set("connecting")
        try:
            await client.start(self.token)
        except discord.PrivilegedIntentsRequired:
            self._set("error", "Discord refused 'answer when someone says jarvis': switch on "
                               "Message Content Intent for the bot in the Discord Developer "
                               "Portal (Bot page), or turn that setting off in JARVIS")
        except discord.LoginFailure:
            self._set("error", "Discord rejected the token: reset it in the Developer Portal "
                               "and put the new one in .env as DISCORD_TOKEN")
        except Exception as exc:
            self._set("error", f"{exc.__class__.__name__}: {exc}")
            log.exception("Discord bot stopped")
        finally:
            keep.cancel()
            presence.cancel()
            diag.cancel()
            self.ear.stop()
            if self.state != "error":
                self._set("off")

    def act(self, kind: str, step: str, who: str, text: str = "", where: str = "") -> None:
        """One line for the Discord page's live feed (kept in memory only).
        kind: text | friend | call; step: in | thinking | out | info."""
        self.emit("discord.activity", {"kind": kind, "step": step, "who": who,
                                       "text": text[:600], "where": where,
                                       "ts": time.time()})

    async def _send_picture(self, msg: Any, want: str) -> None:
        """Someone asked for a picture: make it (free service, strict prompt check) and post
        it as a reply. A refusal or a busy service is said plainly."""
        import discord

        none = discord.AllowedMentions.none()
        assert self.make_picture is not None
        try:
            async with msg.channel.typing():
                path = await self.make_picture(want)
        except ValueError as e:
            await msg.reply(f"Can't make that picture: {e}.", mention_author=False,
                            allowed_mentions=none)
            return
        await msg.reply(file=discord.File(str(path), filename="jarvis-picture" + path.suffix),
                        mention_author=False, allowed_mentions=none)

    async def _look(self, pictures: list[Any], text: str, where: str) -> str:
        """Their message with what his eyes saw in the pictures (nothing is saved)."""
        if self.see is None:
            return (f"{text}\n\n[They attached a picture, but you have no eyes here (no vision "
                    "model is set up). Say so briefly and answer what you can.]")
        self.act("text", "info", "JARVIS", f"looking at {len(pictures)} picture(s)", where)
        seen = []
        for a in pictures:
            try:
                small = await asyncio.to_thread(shrink, await a.read())
                seen.append(await self.see(small, LOOK.format(q=text[:300])))
            except (ValueError, discord.HTTPException) as e:
                seen.append(f"(couldn't open this picture: {e})")
            except Exception:  # the vision model failed: answer without it
                log.exception("looking at a picture failed")
                seen.append("(couldn't look at this picture)")
        return with_pictures(text, seen)

    async def _answer_text(self, channel_id: int, where: str, name: str, text: str,
                           user_id: int) -> str:
        if self.ask_text is None:
            return "Text chat isn't available."
        owner = self.owner_id is not None and user_id == self.owner_id
        self.act("text", "in", f"{name} (you)" if owner else name, text, where)
        async with self._typing_lock:
            self.act("text", "thinking", "JARVIS", "", where)
            try:
                answer = (await self.ask_text(channel_id, where, name, text, owner)).strip()
            except Exception:
                log.exception("text answer failed")
                answer = "Sorry, something went wrong on my side."
        self.act("text", "out", "JARVIS", answer, where)
        return answer

    async def start_friend_chat(self, channel: Any, topic: str) -> None:
        """Owner asked: JARVIS opens a chat with the AI friend in this channel."""
        if channel is None or self.friend.friend_id is None:
            return
        self.friend.start(channel.id)
        opener = await self._answer_friend(
            channel.id, _where(channel),
            f"(Your owner asked you to start a conversation with "
            f"{self.friend.friend_name or 'the other AI'} about: {topic[:300]}. "
            "Say hi and open the topic with a question.)")
        await self._send_friend(channel, opener)

    async def _answer_friend(self, channel_id: int, where: str, text: str) -> str:
        if self.ask_friend is None:
            return ""
        async with self._typing_lock:
            self.act("friend", "thinking", "JARVIS",
                     "keeping it going" if text.startswith("(") else "", where)
            try:
                return (await self.ask_friend(channel_id, where, self.friend.friend_name
                                              or "the other AI", text, False)).strip()
            except Exception:
                log.exception("friend answer failed")
                return ""

    async def _from_friend(self, msg: Any, my_id: int) -> None:
        """Your friend's AI wrote: answer it while a chat is on (owner started it), after a
        short pause, until the turn limit."""
        f = self.friend
        if not f.active or msg.channel.id != f.channel_id:
            return
        f.heard()
        text = clean_prompt(msg.content or "", my_id)
        if not text:
            return
        self.act("friend", "in", f.friend_name or "AI friend", text, _where(msg.channel))
        await asyncio.sleep(f.wait_s())
        await self._wait_while_typing()
        async with msg.channel.typing():
            answer = await self._answer_friend(msg.channel.id, _where(msg.channel), text)
        if not answer or not f.active:
            return
        await self._send_friend(msg.channel, answer, reply_to=msg)
        if f.turns >= FRIEND_TURNS:
            f.stop()
            await msg.channel.send(f"(Pausing the AI chat after {FRIEND_TURNS} replies. My owner "
                                   "can type /jarvis-friend to keep going.)")

    def hears_people(self) -> bool:
        """True once the bot has turned someone's call audio into words (so it really hears)."""
        return self.ear.words > 0

    async def _audio_log_loop(self) -> None:
        """While in a call: one line every 20 s saying what audio arrives and what happens to it
        (counts only), so "he doesn't answer in Discord" can be traced."""
        last = None
        while True:
            await asyncio.sleep(20)
            if self.vc is None or not self.vc.is_connected():
                continue
            now = (dict(self.audio), dict(dave.stats), self.ear.pieces, self.ear.words,
                   self.ear.echoes)
            if now != last:
                log.info("call audio: %s | dave %s | speech pieces %d, with words %d, "
                         "his own voice heard back %d", now[0], now[1], now[2], now[3], now[4])
                last = now

    async def _presence_loop(self) -> None:
        """The bot's Discord status shows the brain he's running right now."""
        import discord

        shown = ""
        while True:
            await asyncio.sleep(5 if not shown else 30)
            if self.client is None or not self.client.is_ready() or self.stats is None:
                continue
            try:
                s = await self.stats()
                text = presence_text(s)
                if text != shown:
                    await self.client.change_presence(
                        status=discord.Status.online if s["online"] else discord.Status.idle,
                        activity=discord.CustomActivity(name=text))
                    shown = text
            except Exception:
                log.debug("presence update failed", exc_info=True)

    async def _wait_while_typing(self, limit: float = 30.0) -> None:
        """Don't talk over them: wait while the friend bot is typing (up to `limit`)."""
        waited = 0.0
        while self.friend.typing() and waited < limit:
            await asyncio.sleep(1.0)
            waited += 1.0

    async def _keep_going(self) -> None:
        """Runs while the bot is online: if the AI friend went quiet after his message (and
        isn't typing), he adds a thought or a new question, up to FRIEND_NUDGES times."""
        while True:
            await asyncio.sleep(5)
            f = self.friend
            if not f.should_nudge() or self.client is None:
                continue
            channel = self.client.get_channel(f.channel_id)
            if channel is None:
                continue
            f.nudges += 1
            text = await self._answer_friend(
                channel.id, _where(channel),
                "(They have gone quiet. Keep the conversation going: add a new thought, a fun "
                "fact or a question about the topic, or move to a related topic. Don't repeat "
                "anything already said.)")
            if text and f.active and not f.typing():
                await self._send_friend(channel, text)

    async def _send_friend(self, channel: Any, text: str, reply_to: Any = None) -> None:
        """Sends to the AI friend with a ping of only that bot, so it gets the text."""
        import discord

        f = self.friend
        if not text or f.friend_id is None or channel is None:
            return
        f.took_turn()
        self.act("friend", "out", "JARVIS", text, _where(channel))
        ping = discord.AllowedMentions(everyone=False, roles=False, replied_user=True,
                                       users=[discord.Object(id=f.friend_id)])
        parts = split_message(f"<@{f.friend_id}> {text}")
        for i, part in enumerate(parts):
            if i == 0 and reply_to is not None:
                await reply_to.reply(part, allowed_mentions=ping)
            else:
                await channel.send(part, allowed_mentions=ping)

    def set_friend(self, friend_id: int | None, name: str) -> None:
        self.friend.friend_id, self.friend.friend_name = friend_id, name
        if friend_id is None:
            self.friend.stop()

    async def forget_everything(self) -> None:
        """"Delete Discord data": call audio and what was heard, plus every text chat."""
        self.ear.clear()
        self.guard.reset()
        self._cool.last.clear()
        if self.on_left is not None:
            with contextlib.suppress(Exception):
                await self.on_left()
        if self.forget_all is not None:
            await self.forget_all()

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

    def active_calls(self) -> list[dict[str, Any]]:
        """Voice channels with people in them, in every server the bot is in."""
        out: list[dict[str, Any]] = []
        if self.client is None:
            return out
        homes = self.settings.get("servers") or []
        for g in self.client.guilds:
            if homes and g.id not in homes:
                continue
            for ch in getattr(g, "voice_channels", []) + list(getattr(g, "stage_channels", [])):
                people = [m.display_name for m in ch.members if not m.bot]
                if people:
                    out.append({"id": ch.id, "name": ch.name, "guild": g.name,
                                "people": people, "here": self.vc is not None
                                and getattr(self.vc, "channel", None) == ch})
        return sorted(out, key=lambda c: -len(c["people"]))

    async def join_id(self, channel_id: int) -> str:
        """Joins that voice channel (the owner doesn't have to be in it)."""
        if self.client is None or self.state not in ("online", "in-call"):
            raise RuntimeError("the bot isn't online yet")
        ch = self.client.get_channel(channel_id)
        if ch is None or str(getattr(ch, "type", "")) not in ("voice", "stage_voice"):
            raise RuntimeError("that isn't a voice channel the bot can see")
        await self.join(ch)
        return f"{ch.guild.name} / {ch.name}"

    async def join_owner(self) -> str:
        """Joins the voice channel the owner is in (the control panel's Join button)."""
        if self.client is None or self.state not in ("online", "in-call"):
            raise RuntimeError("the bot isn't online yet")
        ch = self._owner_channel()
        if ch is None:
            raise RuntimeError("join a voice channel in Discord first, then press Join")
        await self.join(ch)
        return f"{ch.guild.name} / {ch.name}"

    async def join(self, channel: Any) -> None:
        from discord.ext import voice_recv

        if self.vc is not None and self.vc.channel == channel and self.vc.is_connected():
            return
        await self.leave()
        try:
            self.vc = await channel.connect(cls=voice_recv.VoiceRecvClient, self_deaf=False)
            self.vc.listen(self._sink_cls())
            self._set("in-call")
            self._start_card(channel)
            log.info("joined %s / %s", channel.guild.name, channel.name)
        except Exception as exc:
            self.vc = None
            self._set("error", f"couldn't join {channel.name}: {exc}")
            log.exception("voice join failed")

    def _start_card(self, channel: Any) -> None:
        """The live panel: one message in the call's text chat, edited about every second,
        showing what he is doing, who he heard and what they said, and who is in the call."""
        import discord

        none = discord.AllowedMentions.none()

        def parts(payload: Any) -> tuple[str, Any]:
            if isinstance(payload, tuple):
                return payload[0], discord.Embed.from_dict(payload[1])
            return str(payload), None

        async def send(payload: Any) -> Any:
            text, embed = parts(payload)
            return await channel.send(text, embed=embed, allowed_mentions=none)

        async def edit(msg: Any, payload: Any) -> Any:
            text, embed = parts(payload)
            return await msg.edit(content=text, embed=embed)

        self.panel = LivePanel(self._members)
        if not self.settings["live_panel"]:
            return
        self.card = LiveCard(send, edit)
        self._show("listening")
        self._ticker = asyncio.get_running_loop().create_task(self._tick())

    def _members(self) -> list[str]:
        try:
            ch = self.vc.channel if self.vc is not None else None
            me = self.client.user.id if self.client is not None and self.client.user else None
            return [str(getattr(m, "display_name", m)) for m in getattr(ch, "members", [])
                    if getattr(m, "id", None) != me]
        except Exception:
            return []

    async def _tick(self) -> None:
        # keeps the panel moving while he works (spinner, "heard 5 s ago")
        while self.card is not None:
            await asyncio.sleep(2.0)
            if self.card is not None and (self.panel.active() or self.panel.heard_name):
                self.card.show(self.panel.render())

    def _show(self, state: str, who: str = "", what: str = "") -> None:
        self.panel.set(state, who, what)
        if self.card is not None:
            with contextlib.suppress(RuntimeError):  # no running loop (tests)
                self.card.show(self.panel.render())

    async def leave(self) -> None:
        self.stop_talking()
        if self._ticker is not None:
            self._ticker.cancel()
            self._ticker = None
        if self.card is not None:
            c, self.card = self.card, None
            await c.close()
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
        self.guard.reset()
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
        # someone said his name: he stops to listen, unless they are ignored or spamming
        if self.loop is None or self.guard.quiet(uid):
            return
        if self._speaking:
            self.loop.call_soon_threadsafe(self.stop_talking)
        self.loop.call_soon_threadsafe(self._show, "hearing", name)

    async def set_ignored(self, user_id: int, name: str, on: bool) -> None:
        """The owner's ignore list: ignored people are never heard or answered."""
        if user_id == self.owner_id:
            raise ValueError("you can't ignore yourself")
        if on:
            self.guard.ignored[user_id] = name[:60]
            self.ear.forget(user_id)
        else:
            self.guard.ignored.pop(user_id, None)
        self.act("call", "info", "JARVIS", f"{'ignoring' if on else 'listening to'} {name}")
        if self.on_ignored is not None:
            await self.on_ignored(dict(self.guard.ignored))
        self.emit("discord.bot", self.status())

    async def _warn(self, key: str, text: str) -> None:
        """Says a short warning, at most once every 20 s per kind."""
        now = time.monotonic()
        if now - self._said_at.get(key, -1e9) < 20:
            return
        self._said_at[key] = now
        self.act("call", "info", "JARVIS", text)
        try:
            await self._say_all([text])
        except Exception:
            log.exception("couldn't say the warning")

    def set_muted(self, on: bool) -> None:
        self.muted = on
        if on and self.vc is not None and self.vc.is_playing():
            self.vc.stop_playing()  # stop what he is saying (stop() would also stop hearing)

    def stop_talking(self) -> None:
        if self.vc is not None and self.vc.is_playing():
            self.vc.stop_playing()  # not stop(): that also stops hearing the call
        if self._answer is not None and not self._answer.done():
            self._answer.cancel()

    async def handle(self, uid: int, name: str, text: str) -> None:
        """One request: cuts off the answer in progress. Ignored people are dropped; someone
        calling him too often is ignored for a minute; too much at once and he takes a break."""
        verdict = self.guard.check(uid)
        if verdict in (IGNORED, MUTED, RESTING):
            return
        if verdict == SPAM:
            self.act("call", "info", "JARVIS", f"{name} called too often: ignored for a minute")
            self.stop_talking()
            await self._warn("spam:" + str(uid), f"{name}, slow down. I'll ignore you for a "
                                                 "minute.")
            return
        if verdict == OVERLOAD:
            self.stop_talking()
            self.ear.clear()
            await self._warn("overload", "That's too much at once. Give me a few seconds.")
            return
        self.emit("discord.heard", {"name": name})
        self.panel.heard(name, text)
        self.act("call", "in", name, text, self.status()["channel"])
        self.stop_talking()
        self._answer = asyncio.current_task()  # type: ignore[assignment]
        pic = call_picture(text)
        if pic is not None:
            await self._call_picture(uid, name, text, *pic)
            return
        tools: list[str] = []
        results: list[str] = []

        def on_tool(extra: dict[str, Any]) -> None:
            tool = str(extra.get("tool") or "")
            if extra.get("state") == "running":
                tools.append(tool)
                args = extra.get("args") if isinstance(extra.get("args"), dict) else {}
                self._show("tool", name, tool_words(tool, args or {}))
            elif extra.get("state") == "done" and tool in WEB_TOOLS:
                results.append(str(extra.get("result") or ""))

        try:
            self.act("call", "thinking", "JARVIS", "", "")
            self._show("thinking", name, text)
            said = await self._speak_stream(self.ask(name, text, uid, on_tool), name)
            self.act("call", "out", "JARVIS", said, "")
            self.ear.follow_up(uid)
            if self.settings["post_answers"] and should_post(text, said, tools):
                await self._post_to_call(uid, name, text, said, sources(results))
        except asyncio.CancelledError:
            log.info("answer to %s cut off", name)
            self.act("call", "info", "JARVIS", f"cut off by {name}")
        except Exception:  # one bad answer must never stop him for the rest of the call
            log.exception("call answer failed")
            self.act("call", "info", "JARVIS", "that answer failed; still listening")
        finally:
            self._show("listening")

    async def _call_picture(self, uid: int, name: str, asked: str, kind: str, what: str) -> None:
        """A picture asked for in the call: made, found on the web, or drawn in Paint (the
        owner only: that moves the owner's mouse), then posted in the call's chat."""
        import discord

        if kind == "paint" and (uid != self.owner_id or not self.settings["paint"]):
            kind = "make"       # only the owner's PC can be drawn on; others get a picture
        if kind == "web" and not self.settings["web_pictures"]:
            kind = "make"
        if uid != self.owner_id and not self.settings["guest_pictures"]:
            with contextlib.suppress(Exception):
                await self._say_all([f"Sorry {name}, pictures are only for my owner here."])
            return
        doing = {"make": "Making a picture of", "web": "Finding a picture of",
                 "paint": "Drawing in Paint:"}[kind]
        self._show("tool", name, f"{doing} {what}")
        try:
            with contextlib.suppress(Exception):
                await self._say_all([f"{doing.split(' ')[0]} it, {name}."])
            data: bytes | None
            if kind == "web" and self.web_picture is not None:
                data, note = await self.web_picture(what)
                filename = "jarvis-web.jpg"
            elif kind == "paint" and self.paint_picture is not None:
                data, note = await self.paint_picture(what)
                filename = "jarvis-paint.png"
            elif self.make_picture is not None:
                path = await self.make_picture(what)
                data, note, filename = path.read_bytes(), "", "jarvis-picture" + path.suffix
            else:
                raise ValueError("pictures aren't set up")
            ch = getattr(self.vc, "channel", None)
            if data is None or ch is None:
                raise ValueError(note or "nothing to send")
            caption = f"<@{uid}> asked: “{asked[:200]}”" + (f"\n-# {note[:300]}" if note else "")
            import io

            await ch.send(caption, file=discord.File(io.BytesIO(data), filename=filename),
                          allowed_mentions=discord.AllowedMentions(
                              everyone=False, roles=False, users=[discord.Object(id=uid)]))
            self.act("call", "info", "JARVIS", f"posted a picture for {name} in the call chat")
            self.panel.log(f"🖼️ Posted a picture for {name}: {what[:60]}")
        except Exception as e:  # noqa: BLE001 - said and logged; the call goes on
            log.info("call picture failed", exc_info=True)
            with contextlib.suppress(Exception):
                await self._say_all([f"Sorry {name}, I couldn't get that picture."])
            self.act("call", "info", "JARVIS", f"picture for {name} failed: {e}")
        finally:
            self._show("listening")

    async def _post_to_call(self, uid: int, name: str, request: str, answer: str,
                            links: list[str]) -> None:
        """A search or plan goes into the call's text chat too, @mentioning who asked."""
        import discord

        ch = getattr(self.vc, "channel", None)
        if ch is None:
            return
        ping = discord.AllowedMentions(everyone=False, roles=False,
                                       users=[discord.Object(id=uid)])
        try:
            for part in split_message(post_text(uid, name, request, answer, links)):
                await ch.send(part, allowed_mentions=ping)
            self.act("call", "info", "JARVIS", f"posted the answer for {name} in the call chat")
        except Exception:
            log.info("couldn't post the answer in the call chat", exc_info=True)

    # --- the owner's server: channels, posting, pictures --------------------------------------
    def channel_list(self) -> list[dict[str, Any]]:
        """Every channel the bot can see: name, category, server, voice or text, and whether
        it may post there (its real Discord permissions)."""
        out: list[dict[str, Any]] = []
        if self.client is None:
            return out
        homes = self.settings.get("servers") or []
        for g in getattr(self.client, "guilds", []):
            if homes and g.id not in homes:
                continue                       # only the owner's chosen servers
            me = getattr(g, "me", None)
            for ch in getattr(g, "channels", []):
                kind = str(getattr(ch, "type", ""))
                if kind not in ("text", "voice", "news", "stage_voice"):
                    continue
                try:
                    perms = ch.permissions_for(me)
                    can = bool(perms.view_channel and perms.send_messages)
                except Exception:
                    can = False
                cat = getattr(ch, "category", None)
                mode = ss.mode_of(ch.id, ch.name, self.settings)
                out.append({"id": ch.id, "name": ch.name, "guild": g.name, "guild_id": g.id,
                            "category": getattr(cat, "name", "") or "",
                            "voice": kind in ("voice", "stage_voice"), "mode": mode,
                            "can_send": can and mode != ss.NEVER,
                            "position": getattr(ch, "position", 0)})
        return out

    async def _owner_in(self, g: Any) -> bool:
        """The owner is a member of this server (no roles needed)."""
        if self.owner_id is None:
            return False
        m = g.get_member(self.owner_id)
        if m is None:
            with contextlib.suppress(Exception):   # one member by REST: no special intent
                m = await g.fetch_member(self.owner_id)
        return m is not None

    def invite_url(self) -> str:
        """Discord's own page for adding this bot to a server. Anyone who manages a server can
        use it, so the owner can send it to another server's admin."""
        me = getattr(self.client, "user", None) if self.client is not None else None
        if me is None:
            return ""
        return (f"https://discord.com/oauth2/authorize?client_id={me.id}"
                f"&scope=bot%20applications.commands&permissions={INVITE_PERMISSIONS}")

    def call_guild(self) -> int | None:
        """The server of the call he's in, if any."""
        ch = getattr(self.vc, "channel", None) if self.vc is not None else None
        return getattr(getattr(ch, "guild", None), "id", None)

    def servers(self) -> list[dict[str, Any]]:
        """The servers the bot is in (for the setup page)."""
        if self.client is None:
            return []
        homes = self.settings.get("servers") or []
        return [{"id": g.id, "name": g.name, "members": getattr(g, "member_count", 0) or 0,
                 "on": not homes or g.id in homes,
                 "owner_here": self.owner_id is not None and g.get_member(self.owner_id)
                 is not None} for g in getattr(self.client, "guilds", [])]

    async def auto_setup(self) -> dict[str, Any]:
        """Ticks every server the bot is in that the owner is in too (other servers can be
        ticked by hand). It picks no
        channel: he talks where the owner tells him. Channel choices are kept. Returns the
        new settings (the caller saves them)."""
        if self.client is None or not getattr(self.client, "guilds", None):
            raise RuntimeError("the bot isn't in any server yet: invite it first")
        if self.owner_id is None:
            raise RuntimeError("save your Discord user ID first")
        mine = [g for g in self.client.guilds if await self._owner_in(g)]
        if not mine:
            raise RuntimeError("you aren't in any server the bot was added to: tick servers "
                               "by hand, or send the invite link to a server's admin")
        self.settings = ss.clean({**self.settings, "servers": [g.id for g in mine]})
        log.info("Discord auto setup: %d server(s): %s", len(mine),
                 ", ".join(g.name for g in mine)[:300])
        return self.settings

    async def _mention(self, guild: Any, name: str) -> tuple[str, Any]:
        """'<@id>' and the member for a name (voice members, cached members, then a server
        search); the plain name when nobody matches."""
        want = name.strip().lstrip("@").lower()
        if not want or guild is None:
            return name, None
        pool = [m for vc in getattr(guild, "voice_channels", []) for m in vc.members]
        pool += list(getattr(guild, "members", []))

        def hit(m: Any) -> bool:
            names = {str(getattr(m, k, "") or "").lower()
                     for k in ("display_name", "name", "global_name", "nick")}
            return want in names or any(n.startswith(want) for n in names if n)

        m = next((m for m in pool if hit(m)), None)
        if m is None:
            with contextlib.suppress(Exception):   # needs the Server Members intent
                found = await guild.query_members(query=want, limit=5)
                m = next((x for x in found if hit(x)), found[0] if found else None)
        return (f"<@{m.id}>", m) if m is not None else (name, None)

    async def _channel(self, channel_id: int | None) -> Any:
        if channel_id is None:
            return getattr(self.vc, "channel", None) if self.vc is not None else None
        assert self.client is not None
        ch = self.client.get_channel(channel_id)
        return ch if ch is not None else await self.client.fetch_channel(channel_id)

    async def say_in_channel(self, channel_id: int, words: str, to: str = "") -> str:
        """The owner asked him to say something in a text channel: posted by the bot (never
        from the owner's account), @mentioning that person."""
        import discord

        from jarvis.core.decency import harmful

        words = words.strip()[:1800]
        if not words:
            return "Nothing to say."
        if harmful(words):
            return "Not saying that one: no slurs or telling people to hurt themselves."
        ch = await self._channel(channel_id)
        mention, member = (await self._mention(getattr(ch, "guild", None), to)
                           if to and self.settings["ping_people"] else ("", None))
        text = f"{mention} {words}".strip() if member is not None else words
        ping = discord.AllowedMentions(everyone=False, roles=False,
                                       users=[member] if member is not None else False)
        await ch.send(text, allowed_mentions=ping)
        self.act("text", "out", "JARVIS", text, f"#{getattr(ch, 'name', channel_id)}")
        where = f"#{getattr(ch, 'name', channel_id)}"
        if to and member is None:
            return f"Posted it in {where}, but I couldn't find {to} to ping."
        return f"Posted it in {where}{' and pinged ' + to if member is not None else ''}."

    async def post_picture(self, channel_id: int | None, data: bytes, filename: str,
                           caption: str) -> str:
        """A picture into a text channel, or the call's chat when channel_id is None."""
        import io

        import discord

        ch = await self._channel(channel_id)
        if ch is None:
            return "I'm not in a call: say which channel to send it to."
        await ch.send(caption[:1900], file=discord.File(io.BytesIO(data), filename=filename),
                      allowed_mentions=discord.AllowedMentions.none())
        where = "the call chat" if channel_id is None else f"#{getattr(ch, 'name', '?')}"
        self.act("text", "out", "JARVIS", f"[picture] {caption[:200]}", where)
        if channel_id is None:
            self._show("tool", "you", f"Posted a picture: {caption[:80]}")
        return f"Sent it to {where}."

    async def say_to_call(self, words: str, to: str = "") -> str:
        """The owner (at the PC) asked him to say something in the call."""
        if self.vc is None or not self.vc.is_connected():
            return "I'm not in a Discord call right now."
        from jarvis.core.decency import harmful

        words = words.strip()[:1500]
        if not words:
            return "Nothing to say."
        if harmful(words):
            return "Not saying that one: no slurs or telling people to hurt themselves."
        self.act("call", "out", "JARVIS", words, "")
        self._show("speaking", to)
        try:
            done, rest = split_sentences(words + " ")
            await self._say_all(done + ([rest] if rest.strip() else []))
        finally:
            self._show("listening")
        return f"Said it in the call{' to ' + to if to else ''}."

    async def friend_chat_in(self, channel_id: int, topic: str) -> str:
        """The owner asked (by voice or at the desktop) to talk to the AI friend: starts the
        friend chat in that channel of their server."""
        if self.client is None or self.friend.friend_id is None:
            return "No AI friend is set up (JARVIS → Settings → Discord bot)."
        ch = self.client.get_channel(channel_id)
        if ch is None:
            try:
                ch = await self.client.fetch_channel(channel_id)
            except Exception:
                return "I can't open that Discord channel (is the bot in that server?)."
        await self.start_friend_chat(ch, topic)
        return (f"Started a chat with {self.friend.friend_name or 'your AI friend'} in "
                f"#{getattr(ch, 'name', channel_id)}.")

    async def _speak_stream(self, chunks: AsyncIterator[str], who: str = "") -> str:
        buf, said = "", list[str]()
        async for c in chunks:
            if not said and who:
                self._show("answering", who)
            said.append(c)
            buf += c
            done, buf = split_sentences(buf)
            await self._say_all(done)
        if buf.strip():
            await self._say_all([buf])
        return "".join(said)

    async def _say_all(self, sentences: list[str]) -> None:
        import discord

        for s in sentences:
            from jarvis.core.decency import REFUSED, harmful
            from jarvis.voice.tts import speakable

            t = speakable(s)
            if harmful(t):   # said once, not for every bad sentence of one answer
                if time.monotonic() - getattr(self, "_refused_at", -99.0) < 15:
                    continue
                self._refused_at, t = time.monotonic(), REFUSED
            if not t or self.muted or self.vc is None or not self.vc.is_connected():
                continue
            audio, rate = await asyncio.to_thread(self.synth, t)
            self.ear.said(t)  # so his own voice coming back through a mic isn't a request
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


def _where(channel: Any) -> str:
    guild = getattr(channel, "guild", None)
    name = getattr(channel, "name", None)
    if guild is None:
        return "a private DM with my owner"
    return f"{guild.name} / #{name}" if name else guild.name


def presence_text(s: dict[str, Any]) -> str:
    """Status line: the live model (the fun brain while naughty/funny mode is on)."""
    if not s.get("online"):
        return "Brain offline"
    fun = s.get("mode") in ("naughty", "funny") and s.get("fun")
    model = (s.get("fun") if fun else s.get("main")) or "no model"
    mode = {"naughty": " · naughty", "funny": " · funny"}.get(s.get("mode", ""), "")
    return f"Running {model}{mode}"[:128]
