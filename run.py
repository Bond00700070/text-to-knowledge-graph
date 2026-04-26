"""Convenience launcher equivalent to `python -m kgbuilder.cli`."""
import sys
from kgbuilder.cli import main

if __name__ == "__main__":
    sys.exit(main())
