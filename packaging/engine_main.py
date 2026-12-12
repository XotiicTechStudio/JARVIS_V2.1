"""Entry point of the packed engine (jarvis-engine.exe): same as `python -m jarvis.engine`.

`jarvis-engine.exe --worlds [options]` runs the Worlds server instead (`python -m worlds`): the
Stock Market World (paper trading only) and the Agent World. The desktop app starts it from the
Stock Lab page; it keeps running when JARVIS closes.
"""

import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worlds":
        from worlds.__main__ import main as worlds_main

        sys.exit(worlds_main(sys.argv[2:]))
    from jarvis.engine import main

    sys.exit(main())
