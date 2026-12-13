"""Entry point for the PyInstaller build (BrainFeeder.exe)."""

import sys

from brainfeeder.main import main

if __name__ == "__main__":
    sys.exit(main())
