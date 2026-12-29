"""Where to stand, a steady drawing, and which clips are kept. The code runs in the page, so Node checks it."""
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_where_to_stand_and_which_clips_stay():
    done = subprocess.run(["node", str(Path(__file__).with_name("place_check.mjs"))], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-1500:]
