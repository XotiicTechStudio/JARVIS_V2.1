"""Agent World and Stock Lab pages (the Mac app; Windows has the same pages in WPF).

Both talk to the Worlds server on this computer (127.0.0.1:8765): the Stock Market World
(paper trading only) and the Agent World (the agents' planet and the project warehouse). The
pages start the server when asked, show its real numbers and open it in the browser."""

from __future__ import annotations

import json
import os
import subprocess  # noqa: S404 - starts our own Worlds server, fixed arguments
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import Page, button
from jarvis.qtapp.widgets import Panel, Stat, label

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"


def data_dir() -> Path:
    """Same folder rule as worlds.store.data_dir (kept here so the UI never imports aiohttp)."""
    env = os.environ.get("WORLDS_DATA")
    if env:
        return Path(env)
    if Path("D:/").exists():
        return Path("D:/JARVIS Files/Worlds")
    return Path.home() / "JARVIS Worlds"


def token() -> str | None:
    env = os.environ.get("WORLDS_TOKEN", "").strip()
    if len(env) >= 24:
        return env
    f = data_dir() / "api_token"
    try:
        tok = f.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return tok if len(tok) >= 24 else None


def up() -> bool:
    try:
        with urllib.request.urlopen(ORIGIN + "/api/health", timeout=0.6) as r:  # noqa: S310
            return bool(r.status == 200)
    except OSError:
        return False


def get(path: str) -> Any:
    tok = token()
    if tok is None:
        raise RuntimeError("the Worlds server has no sign-in key yet")
    req = urllib.request.Request(ORIGIN + path, headers={"Authorization": f"Bearer {tok}"})  # noqa: S310 - fixed http://127.0.0.1 URL
    with urllib.request.urlopen(req, timeout=2) as r:  # noqa: S310 - our own local server
        return json.loads(r.read().decode("utf-8"))


def start_server() -> str:
    """Start the Worlds server, detached so it keeps running when JARVIS closes."""
    if up():
        return ""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--worlds"]   # the packed app knows --worlds (mac_main.py)
    else:
        cmd = [sys.executable, "-m", "worlds"]
    cmd += ["--no-browser", "--port", str(PORT)]
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL,  # noqa: S603
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except OSError as e:
        return f"Could not start the Worlds server: {e}"
    return "Starting the Worlds server…"


def open_page(to: str = "") -> str:
    tok = token()
    if tok is None:
        return "The Worlds server has no sign-in key yet: start it first."
    q = {"key": tok, **({"to": to} if to else {})}
    # the key only goes to this computer's own server, which swaps it for a cookie
    QDesktopServices.openUrl(QUrl(f"{ORIGIN}/open?{urllib.parse.urlencode(q)}"))
    return ""


class WorldsPage(Page):
    to = ""
    open_text = ""
    tiles_spec: list[tuple[str, str, str]] = []
    about = ""

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        self.open_btn = button(self.open_text, primary=True)
        self.open_btn.clicked.connect(self._open)
        self.start_btn = button("Start the server", tip="Runs on this computer only (127.0.0.1)")
        self.start_btn.clicked.connect(self._start)
        self.header.addWidget(self.start_btn)
        self.header.addWidget(self.open_btn)
        tiles = QHBoxLayout()
        tiles.setSpacing(2)
        self.tiles: dict[str, Stat] = {}
        for title, note, icon in self.tiles_spec:
            self.tiles[title] = Stat(title, "…", note, icon)
            tiles.addWidget(self.tiles[title])
        self.content.addLayout(tiles)
        self.status = label("", muted=True)
        panel = Panel(self.list_title)
        self.list_box = QVBoxLayout()
        holder = QWidget()
        holder.setLayout(self.list_box)
        panel.body.addWidget(label(self.about, muted=True))
        panel.body.addWidget(self.status)
        panel.body.addWidget(holder)
        panel.body.addStretch(1)
        self.content.addWidget(panel, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.reload)
        self._tries = 0

    list_title = ""

    def shown(self) -> None:
        self.timer.start()
        self.reload()

    def _start(self) -> None:
        self.status.setText(start_server())
        self._tries = 20
        QTimer.singleShot(1000, self.reload)

    def _open(self) -> None:
        if not up():
            self._start()
            QTimer.singleShot(4000, lambda: self.status.setText(open_page(self.to)))
            return
        self.status.setText(open_page(self.to))

    def _rows(self, rows: list[tuple[str, str]]) -> None:
        while self.list_box.count():
            item = self.list_box.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.deleteLater()
        for left, right in rows:
            line = QWidget()
            h = QHBoxLayout(line)
            h.setContentsMargins(0, 2, 0, 2)
            a, b = QLabel(left), label(right, muted=True)
            a.setTextFormat(Qt.TextFormat.PlainText)  # names are data, never HTML
            h.addWidget(a, 1)
            h.addWidget(b)
            self.list_box.addWidget(line)

    def reload(self) -> None:
        if not self.isVisible():
            self.timer.stop()
            return
        if not up():
            for s in self.tiles.values():
                s.set("—")
            self.start_btn.setVisible(True)
            if self._tries > 0:
                self._tries -= 1
                QTimer.singleShot(1000, self.reload)
            else:
                self.status.setText("The Worlds server is off. Press Start the server or "
                                    f"{self.open_text}. It keeps running when JARVIS closes.")
            self._rows([])
            return
        self.start_btn.setVisible(False)
        self._tries = 0
        try:
            self.fill()
            self.status.setText("")
        except urllib.error.HTTPError as e:
            self.status.setText(
                "The Worlds server running on this computer is an older version: quit it (or "
                "restart the computer) and press Start the server." if e.code == 404
                else f"The Worlds server answered {e.code}.")
        except (OSError, RuntimeError, ValueError, KeyError) as e:
            self.status.setText(f"Couldn't read the Worlds server: {e}")

    def fill(self) -> None:
        raise NotImplementedError


BUSY = {"thinking", "working", "planning", "reviewing", "executing"}


class AgentWorldPage(WorldsPage):
    title, subtitle = "Agent HQ", "Agent World: your agents' planet and the project warehouse."
    to, open_text = "agents", "Open Agent World"
    list_title = "Agents right now"
    about = ("Every building is a kind of work and every robot is one of your agents. Start jobs "
             "at the fountain, read their thoughts in the Brain, and put projects on the "
             "warehouse conveyors. Agents use the local AI on this computer (Ollama).")
    tiles_spec = [("Agents", "on the planet", "people"), ("Busy now", "really working", "bolt"),
                  ("Projects", "on the warehouse floor", "tasks"),
                  ("Waiting for you", "your turn", "star")]

    def fill(self) -> None:
        agents = get("/api/agents")
        board = get("/api/factory")
        cards = [c for r in board.get("rows", []) for c in r.get("cards", [])]
        busy = [a for a in agents if (a.get("live") or {}).get("status") in BUSY]
        self.tiles["Agents"].set(str(len(agents)))
        self.tiles["Busy now"].set(str(len(busy)))
        self.tiles["Projects"].set(str(len(cards)))
        self.tiles["Waiting for you"].set(str(sum(c.get("state") == "needs_you" for c in cards)))
        rows = [(f"{a['name']}  ({a.get('role', '')})", (a.get("live") or {}).get("status", "idle"))
                for a in agents[:40]]
        self._rows(rows or [("No agents yet: open Agent World and hire some.", "")])


class StockLabPage(WorldsPage):
    title, subtitle = "Stock Lab", "Stock Market World: trading bots on paper money."
    to, open_text = "", "Open Stock World"
    list_title = "Your bots"
    about = ("Paper trading only: the money is simulated. Bots run on real market data; the Bot "
             "Lab's exam shows which ones really worked on days they never saw, and the Brain "
             "Lab shows every bot's thoughts. Real money stays locked.")
    tiles_spec = [("Equity", "simulated", "chart"), ("Today", "realized P/L", "bolt"),
                  ("Bots", "on the team", "people"), ("Trading", "mode", "star")]

    def fill(self) -> None:
        s = get("/api/state")
        acct = s.get("account", {})
        self.tiles["Equity"].set(f"${acct.get('equity', acct.get('cash', 0)):,.2f}")
        today = sum((b.get("today") or {}).get("pnl", 0) or 0 for b in s.get("bots", []))
        self.tiles["Today"].set(f"{today:+,.2f}")
        self.tiles["Bots"].set(str(len(s.get("bots", []))))
        self.tiles["Trading"].set("LIVE" if s.get("live_trading") else "paper")
        rows = [(f"{b['config']['name']}  {b['config'].get('symbol', '')}",
                 str(b.get("status", "")).replace("_", " ")) for b in s.get("bots", [])[:40]]
        self._rows(rows or [("No bots yet: open Stock World, Bot Lab, and add the starter "
                             "pack.", "")])
