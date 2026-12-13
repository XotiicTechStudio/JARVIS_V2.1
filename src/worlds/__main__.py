"""Start the Worlds (Stock Market World dashboard + API) on this PC.

    python -m worlds                         # opens the dashboard in your browser
    python -m worlds --replay QQQ=D:/data/qqq_1min.csv --speed 60
    python -m worlds --port 8765 --no-browser

Paper trading only. Recorded CSV data replays as "paper-replay";
with no --replay it uses live Yahoo Finance 1-minute bars (delayed, still paper).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import webbrowser
from pathlib import Path

from worlds.custom import CustomBots
from worlds.feed import Feed, LiveYahooFeed, ReplayFeed
from worlds.live import BrokerDesk
from worlds.server import WorldsServer, load_token
from worlds.store import Store, data_dir
from worlds.supervisor import Supervisor


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worlds", description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument(
        "--replay",
        action="append",
        default=[],
        metavar="SYMBOL=FILE.csv",
        help="recorded 1-minute bars to replay (repeat for more symbols)",
    )
    ap.add_argument(
        "--speed",
        type=float,
        default=60.0,
        help="replay speed: market seconds per real second (0 = instant)",
    )
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    folder = data_dir()
    store = Store(folder / "worlds.db")
    custom = CustomBots(folder)
    custom.load()  # your own bots in <data>/bots, before the saved bots that use them load
    feed: Feed | None = None
    if args.replay:
        files = {}
        for item in args.replay:
            sym, _, path = item.partition("=")
            if not sym or not path:
                ap.error("--replay looks like QQQ=D:/data/qqq.csv")
            files[sym.upper()] = Path(path)
        feed = ReplayFeed(files, args.speed)
    else:  # default: real (delayed) 1-minute bars, still paper trading
        feed = LiveYahooFeed()
    sup = Supervisor(store, feed)
    sup.attach_desk(BrokerDesk(store, folder, sup.note))  # Alpaca orders: off until you set it up
    server = WorldsServer(sup, load_token(folder), port=args.port, custom=custom)

    async def run() -> None:
        await server.start()
        if not server.agents.store.agents():
            server.agents.add_team()   # a new World starts with the premade team, ready to work
        print(f"Worlds running. Data: {folder}")
        print(f"Open: {server.launch_url}")  # printed to your console only, never logged
        if not args.no_browser:
            webbrowser.open(server.launch_url)
        try:
            await asyncio.Event().wait()
        finally:
            await server.stop()
            store.close()

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
