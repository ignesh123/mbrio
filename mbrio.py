#!/usr/bin/env python3
"""Run Mbrio directly: python3 mbrio.py

Thin wrapper around the mbrio package (python3 -m mbrio does the same).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mbrio.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
