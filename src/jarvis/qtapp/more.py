"""The rest of the Windows app's pages for the native (Mac) app: Settings, System Monitor,
Activity Log, Updates, the full Discord page, and the pages whose features come in later
milestones (honest empty states, buttons disabled, same text as Windows)."""

from __future__ import annotations

import sys
import time
from collections import deque
from typing import Any

from PySide6.QtCore import QPointF, QProcess, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from jarvis import __version__
from jarvis.qtapp import icons, theme
from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import (
    STATE_TEXT,
    ApprovalsPage,
    Page,
    button,
    clear,
    pct,
    row,
)
from jarvis.qtapp.theme import rgb
from jarvis.qtapp.widgets import PANEL_ICONS, Panel, Stat, empty_state, label

RELEASES_URL = "https://github.com/XotiicTechStudio/JARVIS-Releases/releases/latest"


def _gb(n: Any) -> str:
    return f"{n / 1e9:.1f} GB" if isinstance(n, (int, float)) else "–"


def scroll(inner: QWidget) -> QScrollArea:
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(inner)
    return s


def restart_app() -> None:
    """Starts a new JARVIS and closes this one (the new look loads on start)."""
    args = sys.argv[1:] if getattr(sys, "frozen", False) else ["-m", "jarvis.qtapp", *sys.argv[1:]]
    QProcess.startDetached(sys.executable, args)
    from PySide6.QtWidgets import QApplication

    QApplication.quit()


# ---------------------------------------------------------------------------------- later pages
class SoonPage(Page):
    """A page whose feature arrives in a later milestone: the layout, honest empty states and
    disabled buttons that say when (no made-up data)."""

    sections: list[tuple[str, str, str, str]] = []  # panel title, heading, text, when
    soon: list[tuple[str, str]] = []  # disabled button text, milestone
    stats: list[tuple[str, str, str, str]] = []  # tile title, value, note, icon
    tag = ""
    icons_for: dict[str, str] = {}  # empty-state icon per panel title

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        if self.tag:
            t = label(self.tag, muted=True)
            t.setStyleSheet(f"color: {theme.WARN};")
            self.header.addWidget(t)
        for text, when in self.soon:
            b = button(text, tip=f"Arrives in {when}")
            b.setIcon(icons.qicon("plus", "#ffffff", size=12))
            b.setEnabled(False)
            self.header.addWidget(b)
        if self.stats:
            tiles = QHBoxLayout()
            tiles.setSpacing(2)
            self.tiles = {}
            for title, value, note, icon in self.stats:
                self.tiles[title] = Stat(title, value, note, icon)
                tiles.addWidget(self.tiles[title])
            self.content.addLayout(tiles)
        grid = QHBoxLayout()
        grid.setSpacing(2)
        for title, head, text, when in self.sections:
            p = Panel(title)
            p.body.addStretch(1)
            icon = self.icons_for.get(title) or PANEL_ICONS.get(title.lower(), "info")
            p.body.addWidget(empty_state(icon, head, text, when))
            p.body.addStretch(1)
            grid.addWidget(p)
        self.content.addLayout(grid, 1)


class AgentsPage(SoonPage):
    title, subtitle = "Agent HQ", "Your AI workforce: who is working on what."
    soon = [("New agent", "M6")]
    stats = [("Agents", "1", "JARVIS", "people"), ("Working now", "0", "no tasks running", "bolt"),
             ("Tasks today", "0", "", "tasks"), ("Budgets", "n/a", "J-COINS start in M6", "star")]
    sections = [("Roster", "JARVIS is your only agent for now",
                 "Agents you create will be listed here with their job and status.",
                 "Arrives in M6"),
                ("Agent messages", "No messages yet",
                 "What agents tell each other and you will show up here.", "")]


class TasksPage(SoonPage):
    title, subtitle = "Tasks", "Every task, its status and its log."
    soon = [("New task", "M6")]
    sections = [("Tasks", "No tasks yet", "When you or an agent starts work, each task appears "
                 "here with its progress, log and J-COIN cost.", "Arrives in M6")]


class ResearchPage(SoonPage):
    title = "Research"
    subtitle = "Ask a question; a research agent reads real sources and writes a report."
    sections = [("Requests", "No research yet",
                 "Your research requests and their progress will be listed here.", ""),
                ("Report", "Reports appear here", "Every claim links to the page it came from. "
                 "JARVIS never invents sources.", "Arrives in M6")]


class AutomationsPage(SoonPage):
    title, subtitle = "Automations", "Schedules for agents, bots and reports."
    soon = [("New schedule", "M7")]
    sections = [("Schedules", "Nothing scheduled", "Run a bot every morning, a research report "
                 "every week, a backup every night. Each schedule shows its last result here.",
                 "Arrives in M7")]


class FilesPage(SoonPage):
    title = "File Manager"
    subtitle = "Search and organise your files, with your approval for every change."
    sections = [("Results", "File tools come after v1", "JARVIS will find, sort and tidy files. "
                 "Moving or deleting anything always asks you first.", "After v1")]


# ---------------------------------------------------------------------------------- monitor
class Chart(QWidget):
    """The last few minutes of CPU, RAM and GPU load as lines."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(170)
        self.series: dict[str, deque[float]] = {k: deque(maxlen=150) for k in ("cpu", "ram",
                                                                                "gpu")}

    def add(self, m: dict[str, Any]) -> None:
        for k, d in self.series.items():
            v = m.get(k)
            d.append(float(v) if isinstance(v, (int, float)) else 0.0)
        self.update()

    def paintEvent(self, e: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -18)
        p.setPen(QPen(rgb(255, 90, 110, 40), 1))
        for i in range(5):
            y = r.top() + r.height() * i / 4
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        colors = {"cpu": rgb(255, 60, 85), "ram": rgb(255, 170, 185), "gpu": rgb(255, 120, 60)}
        x = r.left()
        for k, d in self.series.items():
            if len(d) < 2:
                continue
            path = QPainterPath()
            for i, v in enumerate(d):
                pt = QPointF(r.left() + r.width() * i / (len(d) - 1),
                             r.bottom() - r.height() * max(0.0, min(100.0, v)) / 100)
                path.lineTo(pt) if i else path.moveTo(pt)
            p.setPen(QPen(colors[k], 2))
            p.drawPath(path)
            p.drawText(QPointF(x, self.height() - 3), f"■ {k.upper()} {round(d[-1])}%")
            x += 110
        p.end()


class MonitorPage(Page):
    title, subtitle = "System Monitor", "Live readings from this computer. Nothing is made up."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        top = QGridLayout()
        self.stats = {k: Stat(n, "–") for k, n in (("cpu", "CPU"), ("ram", "RAM"),
                                                   ("gpu", "GPU"), ("vram", "VRAM"),
                                                   ("net", "Network"), ("up", "Uptime"))}
        for i, s in enumerate(self.stats.values()):
            top.addWidget(s, 0, i)
        self.content.addLayout(top)
        load = Panel("Load history")
        self.chart = Chart()
        load.body.addWidget(self.chart)
        self.content.addWidget(load)
        cols = QHBoxLayout()
        self.gpu = Panel("Graphics card")
        self.gpu_text = label("", muted=False)
        self.gpu.body.addWidget(self.gpu_text)
        self.disks = Panel("Disks")
        self.disks_text = label("", muted=False)
        self.disks.body.addWidget(self.disks_text)
        self.procs = Panel("Top processes")
        self.procs_text = label("", muted=False)
        self.procs.body.addWidget(self.procs_text)
        for w in (self.gpu, self.disks, self.procs):
            w.body.addStretch(1)  # text at the top
            cols.addWidget(w, 1)
        self.content.addLayout(cols, 1)
        self._t = QTimer(self)
        self._t.timeout.connect(self._full)
        self._loaded = False

    def shown(self) -> None:
        if not self._loaded:
            self.bridge.call("metrics.history", done=self._history)
        self._full()
        self._t.start(4000)

    def _history(self, r: Any, e: str | None) -> None:
        if isinstance(r, list):
            self._loaded = True
            for m in r:
                if isinstance(m, dict):
                    self.chart.add(m)

    def _full(self) -> None:
        if not self.isVisible():
            self._t.stop()
            return
        self.bridge.call("metrics.full", done=self._show_full)

    def _show_full(self, m: Any, e: str | None) -> None:
        if not isinstance(m, dict):
            return
        gpus = m.get("gpus") or []
        g = gpus[0] if gpus and isinstance(gpus[0], dict) else {}
        lines = [str(g.get("name") or m.get("gpu_name") or "No graphics card readings")]
        if g:
            lines += [f"Load: {pct(g.get('util_percent'))}",
                      f"Memory: {_gb(g.get('mem_used'))} of {_gb(g.get('mem_total'))}",
                      f"Temperature: {g.get('temp_c') if g.get('temp_c') is not None else '–'} °C"]
        if m.get("gpu_note"):
            lines.append(str(m["gpu_note"]))
        self.gpu_text.setText("\n".join(lines))
        self.disks_text.setText("\n".join(
            f"{d.get('mount')}: {_gb(d.get('used'))} of {_gb(d.get('total'))}"
            for d in m.get("disks") or [] if isinstance(d, dict)) or "–")
        self.procs_text.setText("\n".join(
            f"{x.get('name', '?')[:28]}  CPU {pct(x.get('cpu_percent'))}  "
            f"RAM {_gb(x.get('mem_bytes'))}"
            for x in (m.get("procs") or [])[:10] if isinstance(x, dict)) or "–")

    def on_event(self, name: str, d: Any) -> None:
        if name != "metrics" or not isinstance(d, dict):
            return
        self.chart.add(d)
        for k in ("cpu", "ram", "gpu", "vram"):
            self.stats[k].set(pct(d.get(k)))
        down, up = d.get("net_down"), d.get("net_up")
        if isinstance(down, (int, float)) and isinstance(up, (int, float)):
            self.stats["net"].set(f"↓{down / 1e6:.1f} ↑{up / 1e6:.1f} MB/s")
        u = d.get("uptime")
        if isinstance(u, (int, float)):
            self.stats["up"].set(f"{int(u // 3600)}h {int(u % 3600 // 60)}m")


# ---------------------------------------------------------------------------------- activity
class ActivityPage(Page):
    title = "Activity Log"
    subtitle = "Everything JARVIS and you have done, recorded and tamper-checked."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        p = Panel()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the log…")
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(self.shown)
        self.search.textChanged.connect(lambda: self._t.start(300))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        p.body.addWidget(self.search)
        p.body.addWidget(self.log, 1)
        self.content.addWidget(p, 1)

    def shown(self) -> None:
        def show(r: Any, e: str | None) -> None:
            if e:
                self.log.setPlainText(e)
                return
            self.log.setPlainText("\n".join(
                f"{str(a.get('ts', ''))[:19].replace('T', ' ')}   {a.get('actor', ''):<8} "
                f"{a.get('action', '')}   {a.get('outcome', '')}" for a in r or [])
                or "Nothing found.")

        self.bridge.call("activity.recent", {"limit": 300, "text": self.search.text().strip()},
                         done=show)


# ---------------------------------------------------------------------------------- updates
class UpdatesPage(Page):
    title, subtitle = "Updates", "New versions come from the official JARVIS releases page."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        p = Panel("Version")
        self.text = label(f"This is J.A.R.V.I.S. v{__version__}.", muted=False)
        check = button("Check for updates", True)
        check.clicked.connect(self.check)
        self.get = button("Download", True, tip="Downloads it and checks its SHA-256 fingerprint")
        self.get.clicked.connect(self.download)
        self.install = button("Install", True, tip="Backs up your data, then opens the new "
                              "version")
        self.install.clicked.connect(self.do_install)
        self.page = button("Open the download page")
        self.page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        for b in (self.get, self.install, self.page):
            b.hide()
        p.body.addWidget(self.text)
        p.body.addLayout(row(check, self.get, self.install, self.page))
        p.body.addWidget(label("Your chats, memories and settings are backed up before every "
                               "update and stay where they are. On a Mac the new version opens "
                               "as a .dmg: drag JARVIS to Applications.", muted=True))
        self.content.addWidget(p)
        self.content.addStretch(1)
        self._rid = 0

    def check(self) -> None:
        self.text.setText("Checking…")

        def got(r: Any, e: str | None) -> None:
            if e or not isinstance(r, dict) or r.get("error"):
                self.text.setText(e or str((r or {}).get("error", "Couldn't check")))
            elif r.get("newer"):
                self.text.setText(f"Version {r.get('latest')} is out (you have v{__version__}).")
                self.get.show()
                self.page.show()
            else:
                self.text.setText(f"You have the newest version (v{__version__}).")

        self.bridge.call("updates.check", {"current": __version__}, done=got)

    def download(self) -> None:
        self.get.setEnabled(False)
        self.text.setText("Downloading…")

        def started(r: Any, e: str | None) -> None:
            if e:
                self.text.setText(e)
                self.get.setEnabled(True)

        self._rid = self.bridge.call("updates.download", done=started)

    def do_install(self) -> None:
        self.bridge.call("updates.install", done=lambda r, e: self.text.setText(
            e or "Opened the new version. Close JARVIS, then drag it to Applications."))

    def on_event(self, name: str, d: Any) -> None:
        if name != "updates.download" or not isinstance(d, dict):
            return
        if d.get("error"):
            self.text.setText("Download failed: " + str(d["error"]))
            self.get.setEnabled(True)
        elif d.get("finished"):
            self.text.setText("Downloaded and checked. Click Install.")
            self.install.show()
        elif d.get("total"):
            self.text.setText(f"Downloading… {round(100 * d['done'] / d['total'])}%")


# ---------------------------------------------------------------------------------- discord
class DiscordPage(Page):
    title = "Discord"
    subtitle = ("Run the bot from here: put it in your call, change how it talks, set it up. "
                "In Discord, people can only ask questions and search the web.")

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        stats = QHBoxLayout()
        self.stat = {k: Stat(n, "–", note) for k, n, note in (
            ("bot", "Bot", ""), ("call", "Voice call", ""), ("text", "Text", "in / answers"),
            ("friend", "AI friend", "in / replies"),
            ("calls", "Call requests", "heard / answered"))}
        for s in self.stat.values():
            stats.addWidget(s)
        self.content.addLayout(stats)
        cols = QHBoxLayout()
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 0, 0)

        ctl = Panel("Bot control")
        self.state = label("…")
        ctl.body.addWidget(self.state)
        self.join, self.leave, self.stop = button("Join my call", True), button("Leave call"), \
            button("Stop talking")
        self.mute = button("Mute in Discord", tip="He stays in the call but says nothing there")
        for b, m in ((self.join, "discord.join"), (self.leave, "discord.leave"),
                     (self.stop, "discord.stop"), (self.mute, "discord.mute")):
            b.clicked.connect(lambda _=False, mm=m: self._do(mm))
        ctl.body.addLayout(row(self.join, self.leave, self.stop, self.mute))
        ctl.body.addWidget(label("In the call", "panel"))
        self.people = QVBoxLayout()
        ctl.body.addLayout(self.people)
        ctl.body.addWidget(label("Ignored", "panel"))
        self.ignored = QVBoxLayout()
        ctl.body.addLayout(self.ignored)
        lay.addWidget(ctl)

        talk = Panel("How he talks")
        self.modes: dict[str, QPushButton] = {}
        for key, text in (("normal", "Normal"), ("funny", "Funny"), ("naughty", "Unfiltered")):
            b = button(text)
            b.clicked.connect(lambda _=False, k=key: self._mode(k))
            self.modes[key] = b
        talk.body.addLayout(row(*self.modes.values()))
        talk.body.addWidget(label("Applies to the bot and to JARVIS everywhere. Unfiltered never "
                                  "skips a permission or an approval.", muted=True))
        self.test = QCheckBox("Test mode: the bot hears me too")
        self.test.clicked.connect(lambda: self.bridge.call(
            "discord.test_mode", {"on": self.test.isChecked()}, done=self._show))
        talk.body.addWidget(self.test)
        lay.addWidget(talk)

        setup = Panel("Setup")
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("Bot token (leave empty to keep the saved one)")
        self.owner = QLineEdit()
        self.owner.setPlaceholderText("Your Discord user ID")
        save, remove, forget = button("Save and connect", True), button("Remove bot"), \
            button("Delete Discord data")
        save.clicked.connect(self._save)
        remove.clicked.connect(self._remove)
        forget.clicked.connect(self._forget)
        self.note = label("", muted=True)
        setup.body.addWidget(self.token)
        setup.body.addWidget(self.owner)
        setup.body.addLayout(row(save, remove, forget))
        setup.body.addWidget(self.note)
        setup.body.addWidget(label("AI friend: another bot JARVIS can chat with "
                                   "(/jarvis-friend in Discord).", muted=True))
        self.friend_id, self.friend_name = QLineEdit(), QLineEdit()
        self.friend_id.setPlaceholderText("Friend bot's user ID")
        self.friend_name.setPlaceholderText("Its name")
        fsave = button("Save friend")
        fsave.clicked.connect(self._friend)
        setup.body.addLayout(row(self.friend_id, self.friend_name, fsave, stretch=False))
        setup.body.addWidget(label("The token goes into .env and is never shown again.",
                                   muted=True))
        lay.addWidget(setup)
        lay.addStretch(1)
        cols.addWidget(scroll(left), 1)

        feed = Panel("Live feed")
        self.filter = "all"
        fb = []
        for key, text in (("all", "All"), ("text", "Text"), ("friend", "AI friend"),
                          ("call", "Voice call")):
            b = button(text)
            b.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            fb.append(b)
        feed.body.addLayout(row(*fb))
        self.feed = QPlainTextEdit()
        self.feed.setReadOnly(True)
        feed.body.addWidget(self.feed, 1)
        cols.addWidget(feed, 1)
        self.content.addLayout(cols, 1)
        self._items: list[dict[str, Any]] = []

    def shown(self) -> None:
        self.bridge.call("discord.status", done=self._show)
        self.bridge.call("discord.mode", done=lambda r, e: self._show_mode(r))
        self.bridge.call("discord.activity", done=self._activity)

    def _do(self, method: str) -> None:
        self.bridge.call(method, done=lambda r, e: self.toast(e) if e else self._show(r, None))

    def _mode(self, key: str) -> None:
        self.bridge.call("discord.mode", {"mode": key}, done=lambda r, e: (
            self.toast(e) if e else self._show_mode(r)))

    def _show_mode(self, r: Any) -> None:
        now = r.get("mode") if isinstance(r, dict) else None
        for k, b in self.modes.items():
            b.setProperty("primary", k == now)
            b.style().unpolish(b)
            b.style().polish(b)
        if isinstance(r, dict) and r.get("message"):
            self.toast(str(r["message"]))

    def _save(self) -> None:
        params: dict[str, Any] = {"owner_id": self.owner.text().strip()}
        if self.token.text().strip():
            params["token"] = self.token.text().strip()

        def done(r: Any, e: str | None) -> None:
            self.token.clear()
            self.note.setText(e or "Saved. Connecting…")
            if not e:
                self._show(r, None)

        self.bridge.call("discord.configure", params, done=done)

    def _remove(self) -> None:
        if QMessageBox.question(self, "JARVIS", "Remove the bot? Its token is deleted from "
                                ".env.") == QMessageBox.StandardButton.Yes:
            self.bridge.call("discord.configure", {"clear": True},
                             done=lambda r, e: self.note.setText(e or "Bot removed."))

    def _forget(self) -> None:
        if QMessageBox.question(self, "JARVIS", "Delete everything from Discord (chats and the "
                                "call conversation)? This can't be undone.") == \
                QMessageBox.StandardButton.Yes:
            self.bridge.call("discord.forget", done=lambda r, e: self.note.setText(
                e or str((r or {}).get("message", "Deleted."))))

    def _friend(self) -> None:
        self.bridge.call("discord.friend", {"id": self.friend_id.text().strip(),
                                            "name": self.friend_name.text().strip()},
                         done=lambda r, e: self.note.setText(e or "Friend saved."))

    def _ignore(self, uid: str, name: str, on: bool) -> None:
        if on and QMessageBox.question(
                self, "JARVIS", f"Ignore {name}? He won't hear or answer them until you "
                                "unignore them.") != QMessageBox.StandardButton.Yes:
            return
        self.bridge.call("discord.ignore", {"id": uid, "name": name, "on": on},
                         done=lambda r, e: self.toast(e) if e else self._show(r, None))

    def _show(self, s: Any, e: str | None) -> None:
        if e or not isinstance(s, dict):
            if e:
                self.state.setText(e)
            return
        st = str(s.get("state"))
        names = {"in-call": "In the call: " + str(s.get("channel", "")),
                 "online": f"Online as {s.get('bot', '')}. Press Join my call to bring him in.",
                 "connecting": "Connecting to Discord…",
                 "error": "Problem: " + str(s.get("error", ""))}
        self.state.setText(names.get(st, "Off" if s.get("configured")
                                     else "Not set up yet: add the bot token below."))
        self.stat["bot"].set({"in-call": "In a call", "online": "Online",
                              "connecting": "Connecting", "error": "Problem"}.get(st, "Off"))
        self.stat["call"].set(str(s.get("channel") or "Not in a call"))
        live = st in ("online", "in-call")
        self.join.setEnabled(live and st != "in-call")
        self.leave.setEnabled(st == "in-call")
        self.stop.setEnabled(st == "in-call")
        self.mute.setText("Unmute in Discord" if s.get("muted") else "Mute in Discord")
        self.test.setChecked(bool(s.get("test_mode")))
        if not self.owner.hasFocus():
            self.owner.setText(str(s.get("owner_id") or ""))
        fr = s.get("friend")
        if isinstance(fr, dict) and not self.friend_id.hasFocus():
            self.friend_id.setText(str(fr.get("id") or ""))
            self.friend_name.setText(str(fr.get("name") or ""))
        clear(self.people)
        for m in s.get("members") or []:
            uid, name = str(m.get("id")), str(m.get("name", ""))
            b = button("Ignore")
            b.clicked.connect(lambda _=False, i=uid, n=name: self._ignore(i, n, True))
            self.people.addLayout(row(label(name), b))
        if not s.get("members"):
            self.people.addWidget(label("Nobody else here." if st == "in-call"
                                        else "Not in a call.", muted=True))
        clear(self.ignored)
        for m in s.get("ignored") or []:
            uid, name = str(m.get("id")), str(m.get("name", ""))
            b = button("Unignore")
            b.clicked.connect(lambda _=False, i=uid, n=name: self._ignore(i, n, False))
            self.ignored.addLayout(row(label(name), b))
        if not s.get("ignored"):
            self.ignored.addWidget(label("Nobody.", muted=True))

    def _activity(self, r: Any, e: str | None) -> None:
        if not isinstance(r, dict):
            return
        self._items = [i for i in r.get("items") or [] if isinstance(i, dict)]
        c = r.get("counts") or {}
        for key, kind in (("text", "text"), ("friend", "friend"), ("calls", "call")):
            self.stat[key].set(f"{c.get(kind + '_in', 0)} / {c.get(kind + '_out', 0)}")
        self._render()

    def _set_filter(self, key: str) -> None:
        self.filter = key
        self._render()

    def _render(self) -> None:
        rows = [i for i in self._items if self.filter in ("all", i.get("kind"))]
        self.feed.setPlainText("\n".join(
            f"{time.strftime('%H:%M:%S', time.localtime(float(i.get('ts') or 0)))}  "
            f"[{i.get('kind')}] {i.get('who', '')}: {i.get('text', '')}"
            for i in rows[-200:]) or "Nothing yet. When someone talks to the bot, it shows up "
                                     "here.")

    def on_event(self, name: str, d: Any) -> None:
        if name == "discord.activity" and isinstance(d, dict):
            self._items.append(d)
            if self.isVisible():
                self._render()
        if name in ("discord.bot", "discord.activity") and self.isVisible():
            self.bridge.call("discord.status", done=self._show)


# ---------------------------------------------------------------------------------- settings
class SettingsPage(Page):
    title, subtitle = "Settings", "His brain, his personality, his voice and how JARVIS looks."

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        inner = QWidget()
        cols = QHBoxLayout(inner)
        left, right = QVBoxLayout(), QVBoxLayout()
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        self.content.addWidget(scroll(inner), 1)

        # AI brain
        brain = Panel("AI brain")
        self.brain_text = label("", muted=True)
        self.roles: dict[str, QComboBox] = {}
        for key, text in (("main", "Main brain"), ("fun", "Fun brain (funny/unfiltered)"),
                          ("coder", "Coding"), ("vision", "Looks at the screen")):
            box = QComboBox()
            box.activated.connect(lambda _i, k=key: self._set_model(k))
            self.roles[key] = box
            brain.body.addLayout(row(label(text), box, stretch=False))
        refresh = button("Refresh")
        refresh.clicked.connect(lambda: self.bridge.call("models.refresh", done=self._models))
        brain.body.addWidget(self.brain_text)
        brain.body.addLayout(row(refresh))
        left.addWidget(brain)

        # assistant persona
        per = Panel("Assistant: name, personality, voice")
        self.template = QComboBox()
        self.template.activated.connect(self._use_template)
        self.p_name, self.p_call, self.p_address = QLineEdit(), QLineEdit(), QLineEdit()
        self.p_manner = QPlainTextEdit()
        self.p_manner.setFixedHeight(90)
        self.p_voice = QComboBox()
        for w, t in ((self.template, "Template"), (self.p_name, "Name"),
                     (self.p_call, "Name you say"), (self.p_address, "He calls you"),
                     (self.p_voice, "Voice")):
            per.body.addLayout(row(label(t), w, stretch=False))
        per.body.addWidget(label("Personality", muted=True))
        per.body.addWidget(self.p_manner)
        psave, pget = button("Save", True), button("Download voice")
        psave.clicked.connect(self._save_persona)
        pget.clicked.connect(self._get_voice)
        per.body.addLayout(row(psave, pget))
        left.addWidget(per)

        # how JARVIS shows up, and what closing the window does (same choices as Windows)
        looks = Panel("How JARVIS shows up")
        cur = str(theme.settings().value("app_style", "hub") or "hub")
        group = QButtonGroup(looks)
        for key, text in (("hub", "Window and the hologram dock (as before)"),
                          ("window", "Just the window"),
                          ("web", "One app with everything (the web panel)")):
            rb = QRadioButton(text)
            rb.setChecked(cur == key)
            rb.toggled.connect(lambda on, k=key: self._set_style(k) if on else None)
            group.addButton(rb)
            looks.body.addWidget(rb)
        keep = QCheckBox("Keep JARVIS running in the menu bar when I close the window")
        keep.setChecked(theme.settings().value("keep_in_tray", False) in (True, "true", "1", 1))
        keep.clicked.connect(lambda on: theme.settings().setValue("keep_in_tray", bool(on)))
        looks.body.addWidget(keep)
        looks.body.addWidget(label("Off: closing the window quits JARVIS completely, so nothing "
                                   "runs in the background. While the web panel is open the "
                                   "hologram dock hides. The style applies next time JARVIS "
                                   "starts.", muted=True))
        left.addWidget(looks)

        # voice
        voice = Panel("Voice")
        self.v_state = label("", muted=True)
        voice.body.addWidget(self.v_state)
        self.v_checks: dict[str, QCheckBox] = {}
        for key, text in (("voice_enabled", "He speaks his answers"),
                          ("wake_enabled", "Wake word (say his name)"),
                          ("speak_chat", "Speak replies typed in Chat"),
                          ("interrupt_enabled", "I can interrupt him by talking"),
                          ("hear_pc_audio", "He hears sound from this computer")):
            cb = QCheckBox(text)
            cb.clicked.connect(lambda on, k=key: self._voice_set({k: bool(on)}))
            self.v_checks[key] = cb
            voice.body.addWidget(cb)
        self.v_sliders: dict[str, QSlider] = {}
        for key, text, lo, hi in (("voice_volume", "Volume", 0, 100),
                                  ("voice_speed", "Speed", 50, 200),
                                  ("mic_gain", "Mic boost (0 = auto)", 0, 8)):
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(lo, hi)
            sl.sliderReleased.connect(lambda k=key, s=sl: self._voice_set({k: s.value()}))
            self.v_sliders[key] = sl
            voice.body.addLayout(row(label(text), sl, stretch=False))
        test, stop = button("Test voice"), button("Stop")
        self.sound = button("Mute his voice")
        test.clicked.connect(lambda: self.bridge.call("voice.say", {
            "text": "Good evening, sir. This is how I sound. Shall I run a systems check?"}))
        stop.clicked.connect(lambda: self.bridge.call("voice.stop"))
        self.sound.clicked.connect(lambda: self.bridge.call("voice.speaker_mute",
                                                            done=self._voice))
        voice.body.addLayout(row(test, stop, self.sound))
        voice.body.addWidget(label("Everything runs on this computer: his voice, the wake word "
                                   "and speech recognition. Mic audio is never saved or "
                                   "uploaded.", muted=True))
        right.addWidget(voice)

        # PC control, game mode, chat style
        ctl = Panel("PC control")
        self.full = QCheckBox("Full control (he can use apps, type and click; risky steps "
                              "still ask you)")
        self.full.clicked.connect(self._full)
        ctl.body.addWidget(self.full)
        right.addWidget(ctl)
        game = Panel("Game mode")
        self.game = QCheckBox("Stay quiet and light while I'm playing a game")
        self.game.clicked.connect(lambda on: self.bridge.call(
            "game.set", {"enabled": bool(on)}, done=self._game))
        self.game_text = label("", muted=True)
        game.body.addWidget(self.game)
        game.body.addWidget(self.game_text)
        right.addWidget(game)
        style = Panel("Chat style")
        self.styles = QVBoxLayout()
        style.body.addLayout(self.styles)
        right.addWidget(style)

        # appearance
        look = Panel("Appearance")
        sw = []
        for key, name, *_ in theme.TEMPLATES:
            b = button(name, primary=key == theme.THEME)
            b.clicked.connect(lambda _=False, k=key: self._theme(k))
            sw.append(b)
        grid = QGridLayout()
        for i, b in enumerate(sw):
            grid.addWidget(b, i // 4, i % 4)
        look.body.addLayout(grid)
        look.body.addWidget(label("The new colours load when JARVIS restarts.", muted=True))
        right.addWidget(look)

        from jarvis.qtapp.linkpanel import FacePanel, LinkPanel

        self.face, self.link = FacePanel(bridge, self.toast), LinkPanel(bridge, self.toast)
        left.addWidget(self.face)
        left.addWidget(self.link)
        from jarvis.qtapp.cloudpanel import CloudPanel

        self.cloud = CloudPanel(bridge, self.toast)
        right.addWidget(self.cloud)

        from jarvis.qtapp.camerapanel import CameraPanel

        self.camera = CameraPanel(bridge, self.toast)
        right.addWidget(self.camera)

        about = Panel("About")
        about.body.addWidget(label(f"J.A.R.V.I.S. v{__version__} · Made by XotiicTech · "
                                   "xotiictech.net"))
        about.body.addWidget(label("Runs locally. Paper trading only; J-COINS are simulated.",
                                   muted=True))
        right.addWidget(about)
        left.addStretch(1)
        right.addStretch(1)
        self._persona: dict[str, Any] = {}

    # --- data -------------------------------------------------------------------------------
    def shown(self) -> None:
        self.bridge.call("models.list", done=self._models)
        self.bridge.call("persona.get", done=self._show_persona)
        self.bridge.call("voice.status", done=self._voice)
        self.camera.refresh()
        self.bridge.call("pc.full_control", done=lambda r, e: self.full.setChecked(
            bool(isinstance(r, dict) and r.get("on"))))
        self.bridge.call("game.status", done=self._game)
        self.bridge.call("chat.styles", done=self._styles)
        self.face.refresh()
        self.link.refresh()
        self.cloud.refresh()

    def _models(self, m: Any, e: str | None) -> None:
        if e or not isinstance(m, dict):
            self.brain_text.setText(e or "")
            return
        names = [str(x.get("name")) for x in m.get("installed") or [] if isinstance(x, dict)]
        names += [str(x) for x in m.get("cloud") or []]  # cloud brains with a saved key
        for key, box in self.roles.items():
            box.clear()
            box.addItems(names)
            cur = m.get(key)
            if cur and cur not in names:
                box.addItem(str(cur))
            box.setCurrentText(str(cur or ""))
        self.brain_text.setText(f"Ollama {m.get('version', '')}: online" if m.get("online")
                                else "Offline: " + str(m.get("error") or "start Ollama"))

    def _set_model(self, key: str) -> None:
        name = self.roles[key].currentText()
        method, params = {"main": ("models.set", {"name": name}),
                          "fun": ("models.set_fun", {"name": name})}.get(
            key, ("models.set_role", {"role": key, "name": name}))
        self.bridge.call(method, params, done=lambda r, e: self.toast(e) if e
                         else self._models(r, None))

    def _show_persona(self, r: Any, e: str | None) -> None:
        if not isinstance(r, dict):
            return
        self._persona = r
        cur = r.get("persona") or {}
        self.template.clear()
        for k, t in (r.get("templates") or {}).items():
            self.template.addItem(str(t.get("label") or k), k)
        self.template.addItem("Custom", "custom")
        self.template.setCurrentIndex(max(0, self.template.findData(cur.get("template"))))
        self.p_name.setText(str(cur.get("name", "")))
        self.p_call.setText(str(cur.get("call_name", "")))
        self.p_address.setText(str(cur.get("address", "")))
        self.p_manner.setPlainText(str(cur.get("manner", "")))
        self.p_voice.clear()
        for v in r.get("voices") or []:
            self.p_voice.addItem(str(v.get("label")) + ("" if v.get("installed")
                                                         else " (not downloaded)"), v.get("id"))
        self.p_voice.setCurrentIndex(max(0, self.p_voice.findData(cur.get("voice"))))

    def _use_template(self) -> None:
        key = self.template.currentData()
        t = (self._persona.get("templates") or {}).get(key)
        if isinstance(t, dict):
            self.p_name.setText(str(t.get("name", "")))
            self.p_call.setText(str(t.get("call_name", "")))
            self.p_address.setText(str(t.get("address", "")))
            self.p_manner.setPlainText(str(t.get("manner", "")))
            self.p_voice.setCurrentIndex(max(0, self.p_voice.findData(t.get("voice"))))

    def _set_style(self, key: str) -> None:
        theme.settings().setValue("app_style", key)
        if key == "web":
            self.bridge.call("web.open")
        self.toast("Saved. It applies fully the next time JARVIS starts.")

    def _save_persona(self) -> None:
        key = self.template.currentData()
        params: dict[str, Any] = {"template": key, "custom": True, "name": self.p_name.text(),
                                  "call_name": self.p_call.text(),
                                  "address": self.p_address.text(),
                                  "manner": self.p_manner.toPlainText(),
                                  "voice": str(self.p_voice.currentData() or "")}
        def done(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
                return
            self._show_persona(r, None)
            self.toast("Saved.")

        self.bridge.call("persona.set", params, done=done)

    def _get_voice(self) -> None:
        v = self.p_voice.currentData()
        if v and QMessageBox.question(self, "JARVIS", "Download this voice (about 60 MB)?") == \
                QMessageBox.StandardButton.Yes:
            self.bridge.call("voice.get_voice", {"voice": v},
                             done=lambda r, e: self.toast(e or "Downloading the voice…"))

    def _voice_set(self, changes: dict[str, Any]) -> None:
        self.bridge.call("voice.set", changes, done=lambda r, e: self.toast(e) if e
                         else self._voice(r, None))

    def _voice(self, v: Any, e: str | None) -> None:
        if not isinstance(v, dict):
            return
        for k, cb in self.v_checks.items():
            cb.setChecked(bool(v.get(k)))
        for k, sl in self.v_sliders.items():
            if isinstance(v.get(k), (int, float)) and not sl.isSliderDown():
                sl.setValue(int(v[k]))
        self.sound.setText("Unmute his voice" if v.get("speaker_muted") else "Mute his voice")
        self.v_state.setText("State: " + STATE_TEXT.get(str(v.get("state")),
                                                       str(v.get("state", ""))))

    def _full(self) -> None:
        want = self.full.isChecked()

        def done(r: Any, e: str | None) -> None:
            if e:
                self.toast(e)
            self.full.setChecked(bool(isinstance(r, dict) and r.get("on")))

        self.bridge.call("pc.full_control", {"on": want}, done=done)

    def _game(self, r: Any, e: str | None) -> None:
        if isinstance(r, dict):
            self.game.setChecked(bool(r.get("enabled")))
            self.game_text.setText(f"Playing now: {r.get('app')}" if r.get("active") else "")

    def _styles(self, r: Any, e: str | None) -> None:
        clear(self.styles)
        if not isinstance(r, dict):
            return
        for name, on in r.items():
            cb = QCheckBox(str(name).replace("_", " ").capitalize())
            cb.setChecked(bool(on))
            cb.clicked.connect(lambda v, n=name: self.bridge.call(
                "chat.set_style", {"name": n, "on": bool(v)}, done=self._styles))
            self.styles.addWidget(cb)

    def _theme(self, key: str) -> None:
        theme.set_theme(key)
        if QMessageBox.question(self, "JARVIS", "Restart JARVIS now to load the new colours?") \
                == QMessageBox.StandardButton.Yes:
            restart_app()


from jarvis.qtapp.chat import ChatPage  # noqa: E402
from jarvis.qtapp.home import HomePage  # noqa: E402 (home imports pages)
from jarvis.qtapp.memory import MemoryPage  # noqa: E402
from jarvis.qtapp.nexora import NexoraPage  # noqa: E402

PAGES: list[tuple[str, str, type[Page]]] = [
    ("home", "Home", HomePage), ("chat", "Chat", ChatPage),
    ("approvals", "Approvals", ApprovalsPage),
    ("tasks", "Tasks", TasksPage), ("nexora", "NEXORA", NexoraPage),
    ("research", "Research", ResearchPage),
    ("discord", "Discord", DiscordPage), ("automations", "Automations", AutomationsPage),
    ("system", "System Monitor", MonitorPage), ("files", "File Manager", FilesPage),
    ("memory", "Memory", MemoryPage), ("activity", "Activity Log", ActivityPage),
    ("settings", "Settings", SettingsPage), ("updates", "Updates", UpdatesPage),
]  # the Setup Guide is its own window (Settings and the menu-bar icon open it), as on Windows
