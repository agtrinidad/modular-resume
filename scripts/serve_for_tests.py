"""Serves the app on a temporary data folder. For browser tests only.

After Quit it starts again a little later, as if someone had opened the app a second time.
"""

import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))

from modular_resume.api.cli import main  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    sys.argv = ["modular-resume", "--no-browser", "--port", sys.argv[1], "--data-dir", folder]
    while True:
        main()
        time.sleep(4)
