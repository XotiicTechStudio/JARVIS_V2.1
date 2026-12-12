"""/jarvis-panel: one control panel in Discord. A crimson card with the animated arc reactor,
live stats (mode, brains, what's loaded, voice, call, AI friend) and icon buttons:
mode (normal / naughty / funny), main and fun brain pickers, refresh, AI-friend chat start/stop,
leave the call and delete Discord data (asks to confirm). Only the owner can press anything;
everyone else sees the card without controls.

Icons are the bot's own app emojis (uploaded once from assets/discord/icons), not Unicode emoji.
The card animates: a scanning bar while it refreshes itself for two minutes, and a loading bar
while a model switch is in progress."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import discord

if TYPE_CHECKING:
    from jarvis.discord_bot.bot import JarvisBot

log = logging.getLogger(__name__)

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "discord"
CRIMSON = 0xE8102C
LIVE_S = 120        # the card keeps itself fresh this long after opening
TICK_S = 6.0
BAR = 12


def scan_bar(step: int, width: int = BAR) -> str:
    """A moving scanner: ▱▱▰▰▱▱ ... (one bright block sweeping across)."""
    pos = step % (2 * width - 2)
    pos = pos if pos < width else 2 * width - 2 - pos
    return "".join("▰" if abs(i - pos) <= 1 else "▱" for i in range(width))


def load_bar(fraction: float, width: int = BAR) -> str:
    n = max(0, min(width, round(fraction * width)))
    return "▰" * n + "▱" * (width - n)


async def ensure_icons(client: discord.Client) -> dict[str, Any]:
    """Uploads any missing jv_* icons as app emojis; returns name -> emoji."""
    have: dict[str, Any] = {}
    try:
        for e in await client.fetch_application_emojis():
            have[e.name] = e
        for png in sorted((ASSETS / "icons").glob("jv_*.png")):
            if png.stem not in have:
                have[png.stem] = await client.create_application_emoji(
                    name=png.stem, image=png.read_bytes())
                log.info("uploaded app emoji %s", png.stem)
    except discord.HTTPException as exc:
        log.warning("couldn't set up panel icons: %s", exc)
    return have


def build_embed(s: dict[str, Any], bot: JarvisBot, step: int = 0,
                busy: str = "", progress: float | None = None) -> discord.Embed:
    mode = {"normal": "Normal", "naughty": "Naughty (unfiltered)", "funny": "Funny"}[s["mode"]]
    online = "ONLINE" if s["online"] else "OFFLINE"
    e = discord.Embed(title=f"{s['name']}  ·  control panel", colour=CRIMSON,
                      description=f"`{scan_bar(step)}`  **{online}**  ·  v{s['version']}")
    e.set_thumbnail(url="attachment://reactor.gif")
    e.add_field(name="Mode", value=f"**{mode}**", inline=True)
    e.add_field(name="Voice", value=f"`{s['voice']}`", inline=True)
    call = bot.status()
    e.add_field(name="Call", value=call["channel"] or "not in a call", inline=True)
    e.add_field(name="Main brain", value=f"`{s['main']}`", inline=True)
    e.add_field(name="Fun brain", value=f"`{s['fun'] or 'same as main'}`", inline=True)
    e.add_field(name="Coder · Eyes", value=f"`{s['coder']}`\n`{s['vision']}`", inline=True)
    loaded = "\n".join(f"`{m['name']}`  {m['gb']} GB{'  · GPU' if m['gpu'] else ''}"
                       for m in s["loaded"]) or "nothing loaded right now"
    e.add_field(name="Loaded in memory", value=loaded[:1000], inline=False)
    f = bot.friend
    friend = (f"{f.friend_name or 'set'}  ·  "
              + (f"chatting ({f.turns} replies)" if f.active else "idle")
              if f.friend_id else "not set (Settings → Discord bot)")
    e.add_field(name="AI friend", value=friend, inline=False)
    if busy:
        bar = load_bar(progress) if progress is not None else scan_bar(step * 2)
        e.add_field(name="Working", value=f"`{bar}`  {busy}", inline=False)
    e.set_footer(text="Live · only the owner can use the controls · XotiicTech")
    return e


class Panel(discord.ui.View):
    def __init__(self, bot: JarvisBot, stats: dict[str, Any], icons: dict[str, Any]) -> None:
        super().__init__(timeout=600)
        self.bot, self.stats, self.icons = bot, stats, icons
        self.message: discord.Message | None = None
        self.step = 0
        self.busy = ""
        self.progress: float | None = None
        self.confirm_delete = False
        self._build()

    # --- layout ----------------------------------------------------------------------------
    def _i(self, name: str) -> Any:
        return self.icons.get(name)

    def _build(self) -> None:
        self.clear_items()
        mode = self.stats["mode"]
        for key, label, icon in (("normal", "Normal", "jv_normal"),
                                 ("naughty", "Naughty", "jv_naughty"),
                                 ("funny", "Funny", "jv_funny")):
            b: Any = discord.ui.Button(label=label, emoji=self._i(icon), row=0,
                                  style=(discord.ButtonStyle.danger if mode == key
                                         else discord.ButtonStyle.secondary))
            b.callback = self._mode_cb(key)
            self.add_item(b)
        models = self.stats["installed"][:25]
        for row, role, current, label in ((1, "main", self.stats["main"], "Main brain"),
                                          (2, "fun", self.stats["fun"], "Fun brain"),
                                          (4, "discord", self.stats.get("discord", ""),
                                           "Discord brain")):
            if not models:
                continue
            sel: Any = discord.ui.Select(placeholder=f"{label}: {current or 'same as main'}"[:100],
                                    row=row, options=[
                discord.SelectOption(label=m[:100], value=m[:100], emoji=self._i("jv_brain"),
                                     default=(m == current)) for m in models])
            sel.callback = self._model_cb(role, sel)
            self.add_item(sel)
        f = self.bot.friend
        buttons: list[Any] = [
            ("Refresh", "jv_refresh", discord.ButtonStyle.secondary, self._refresh_cb)]
        if f.friend_id:
            if f.active:
                buttons.append(("Stop AI chat", "jv_stop", discord.ButtonStyle.secondary,
                                self._friend_stop_cb))
            else:
                buttons.append(("AI friend chat", "jv_friend", discord.ButtonStyle.primary,
                                self._friend_cb))
        if self.bot.vc is not None:
            buttons.append(("Leave call", "jv_leave", discord.ButtonStyle.secondary,
                            self._leave_cb))
        buttons.append(("Confirm delete" if self.confirm_delete else "Delete Discord data",
                        "jv_trash", discord.ButtonStyle.danger, self._delete_cb))
        for label, icon, style, cb in buttons:
            b2: Any = discord.ui.Button(label=label, emoji=self._i(icon), style=style, row=3)
            b2.callback = cb
            self.add_item(b2)

    async def interaction_check(self, inter: discord.Interaction) -> bool:
        if inter.user.id != self.bot.owner_id:
            await inter.response.send_message("Only my owner can use these controls.",
                                              ephemeral=True)
            return False
        return True

    async def redraw(self, inter: discord.Interaction | None = None, fetch: bool = True) -> None:
        if fetch and self.bot.stats is not None:
            self.stats = await self.bot.stats()
        self._build()
        embed = build_embed(self.stats, self.bot, self.step, self.busy, self.progress)
        if inter is not None and not inter.response.is_done():
            await inter.response.edit_message(embed=embed, view=self)
        elif self.message is not None:
            with contextlib.suppress(discord.HTTPException):
                await self.message.edit(embed=embed, view=self)

    async def live(self) -> None:
        """The card's animation: refreshes itself every few seconds for a while."""
        end = time.monotonic() + LIVE_S
        while time.monotonic() < end and not self.is_finished():
            await asyncio.sleep(TICK_S)
            self.step += 1
            if not self.busy:
                await self.redraw()

    # --- actions -----------------------------------------------------------------------------
    def _mode_cb(self, mode: str) -> Any:
        async def cb(inter: discord.Interaction) -> None:
            if self.bot.set_mode is not None:
                await self.bot.set_mode(mode)
            await self.redraw(inter)
        return cb

    def _model_cb(self, role: str, sel: Any) -> Any:
        async def cb(inter: discord.Interaction) -> None:
            name = sel.values[0]
            self.busy, self.progress = f"loading **{name}** as {role} brain…", 0.0
            await self.redraw(inter, fetch=False)
            task: Any = (asyncio.ensure_future(self.bot.set_model(role, name))
                         if self.bot.set_model else None)
            t0 = time.monotonic()
            while task is not None and not task.done():  # loading animation
                await asyncio.sleep(1.2)
                self.progress = min(0.95, (time.monotonic() - t0) / 25)
                self.step += 1
                await self.redraw(fetch=False)
            try:
                said = task.result() if task is not None else "Not available."
            except Exception as exc:
                said = f"Couldn't: {exc}"
            self.busy, self.progress = "", None
            await self.redraw()
            with contextlib.suppress(discord.HTTPException):
                await inter.followup.send(said, ephemeral=True)
        return cb

    async def _refresh_cb(self, inter: discord.Interaction) -> None:
        self.step += 1
        await self.redraw(inter)

    async def _friend_cb(self, inter: discord.Interaction) -> None:
        await inter.response.send_modal(TopicModal(self))

    async def _friend_stop_cb(self, inter: discord.Interaction) -> None:
        self.bot.friend.stop()
        await self.redraw(inter)

    async def _leave_cb(self, inter: discord.Interaction) -> None:
        await inter.response.defer()
        await self.bot.leave()
        await self.redraw()

    async def _delete_cb(self, inter: discord.Interaction) -> None:
        if not self.confirm_delete:
            self.confirm_delete = True  # second press deletes
            await self.redraw(inter, fetch=False)
            return
        self.confirm_delete = False
        await inter.response.defer()
        await self.bot.forget_everything()
        await self.redraw()
        await inter.followup.send("Deleted: every Discord chat, the call's conversation and "
                                  "anything heard.", ephemeral=True)


class TopicModal(discord.ui.Modal, title="AI friend chat"):
    topic: discord.ui.TextInput = discord.ui.TextInput(  # type: ignore[type-arg]
        label="What should they talk about?", placeholder="anything you like",
        required=False, max_length=200)

    def __init__(self, panel: Panel) -> None:
        super().__init__()
        self.panel = panel

    async def on_submit(self, inter: discord.Interaction) -> None:
        await inter.response.defer()
        await self.panel.bot.start_friend_chat(inter.channel, str(self.topic.value or
                                                                  "anything you like"))
        await self.panel.redraw()


async def open_panel(bot: JarvisBot, inter: discord.Interaction) -> None:
    if bot.stats is None:
        await inter.response.send_message("Not available.", ephemeral=True)
        return
    await inter.response.defer(ephemeral=True, thinking=True)
    stats = await bot.stats()
    owner = inter.user.id == bot.owner_id
    gif = discord.File(ASSETS / "reactor.gif", filename="reactor.gif")
    embed = build_embed(stats, bot)
    if not owner:
        await inter.followup.send(embed=embed, file=gif, ephemeral=True)
        return
    view = Panel(bot, stats, bot.icons)
    view.message = await inter.followup.send(embed=embed, file=gif, view=view, wait=True,
                                             ephemeral=True)
    asyncio.create_task(view.live())
