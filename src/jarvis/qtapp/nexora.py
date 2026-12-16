"""The NEXORA page of the Mac (and Linux) app: the same read-only view as the Windows app's
NEXORA page. Market hours in this computer's time, today's paper watchlist, past days and the
'are the bots worth it' scorecard, read from a NEXORA running on this computer. Nothing here can
trade: paper money only, and JARVIS has no way to place an order."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices

from jarvis.qtapp.bridge import EngineBridge
from jarvis.qtapp.pages import Page, button, clear, row
from jarvis.qtapp.widgets import Panel, label


def money(v: Any) -> str:
    try:
        return f"{float(v):+.3f}"
    except (TypeError, ValueError):
        return "–"


class NexoraPage(Page):
    title = "NEXORA"
    subtitle = ("Your paper-trading app: the bots, the watchlist, past days and All charts. "
                "Paper money only.")

    def __init__(self, bridge: EngineBridge) -> None:
        super().__init__(bridge)
        refresh = button("Refresh")
        refresh.clicked.connect(self.shown)
        self.header.addWidget(refresh)
        self.charts_url = ""
        status = Panel("Status")
        self.hours = label("", muted=False)
        self.state = label("", muted=True)
        self.charts = button("All charts", True,
                             tip="Opens NEXORA's All charts page in your browser")
        self.charts.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.charts_url)))
        self.charts.hide()
        status.body.addWidget(self.hours)
        status.body.addWidget(self.state)
        status.body.addLayout(row(self.charts))
        self.today = Panel("Watchlist today (paper money)")
        self.today_rows = self.today.body
        self.past = Panel("Past days (closed trades, paper, after fees)")
        self.past_rows = self.past.body
        self.content.addWidget(status)
        self.content.addWidget(self.today)
        self.content.addWidget(self.past, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(30_000)
        self.timer.timeout.connect(self._tick)

    def shown(self) -> None:
        self.bridge.call("nexora.status", done=self._show)
        self.timer.start()

    def _tick(self) -> None:
        if self.isVisible():
            self.bridge.call("nexora.status", done=self._show)
        else:
            self.timer.stop()

    def _show(self, r: Any, e: str | None) -> None:
        clear(self.today_rows)
        clear(self.past_rows)
        if e or not isinstance(r, dict):
            self.state.setText(e or "Couldn't read NEXORA.")
            return
        self.hours.setText(str(r.get("hours") or ""))
        if not r.get("running"):
            self.state.setText("NEXORA is not running on this computer. Start NEXORA, then come "
                               "back here. JARVIS only reads its results; he can't trade.")
            self.charts.hide()
            self.today_rows.addWidget(label("Nothing to show until NEXORA runs.", muted=True))
            return
        self.state.setText("NEXORA is running. JARVIS reads its results; he can't trade.")
        self.charts_url = str(r.get("charts") or "")
        self.charts.setVisible(self.charts_url.startswith("http://127.0.0.1:"))
        syms = ((r.get("today") or {}).get("symbols")) or []
        total = 0.0
        for s in syms:
            net = float(s.get("net") or 0)
            total += net
            held = "  holding" if s.get("holding") else ""
            self.today_rows.addWidget(label(
                f"{s.get('symbol', '?'):<9} trades {s.get('trades', 0):<3} net {money(net)}{held}"
                f"   {s.get('note', '')}", muted=not s.get("trades")))
        if not syms:
            self.today_rows.addWidget(label("No symbols on the watchlist yet.", muted=True))
        else:
            self.today_rows.addWidget(label(f"Total paper net today: {money(total)}", muted=False))
        days = r.get("days") or []
        if not days:
            self.past_rows.addWidget(label("No finished paper days yet.", muted=True))
        for d in days[:14]:
            note = "  (positions still open)" if d.get("open") else ""
            self.past_rows.addWidget(label(
                f"{d.get('day')}   net {money(d.get('net'))}   sells {d.get('trades', 0)}{note}",
                muted=False))
        self.past_rows.addStretch(1)
