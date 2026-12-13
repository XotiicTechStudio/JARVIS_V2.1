"""Entry point of the macOS app: the native JARVIS window and hologram dock (jarvis.qtapp).

`JARVIS --worlds [options]` runs the Worlds server instead (the Stock Market World, paper
trading only, and the Agent World): the Agent HQ and Stock Lab pages start it that way."""

import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worlds":
        from worlds.__main__ import main as worlds_main

        sys.exit(worlds_main(sys.argv[2:]))
    from jarvis.qtapp.__main__ import main

    sys.exit(main())
