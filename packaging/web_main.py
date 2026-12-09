"""Entry point of the packed Mac/Linux app: same as `python -m jarvis.web`."""

import sys

from jarvis.web.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
