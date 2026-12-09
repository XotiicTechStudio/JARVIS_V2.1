"""Entry point of the packed engine (jarvis-engine.exe): same as `python -m jarvis.engine`."""

import sys

from jarvis.engine import main

if __name__ == "__main__":
    sys.exit(main())
