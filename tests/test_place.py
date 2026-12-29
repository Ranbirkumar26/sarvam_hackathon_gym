"""Where to stand, a steady drawing, and which clips are kept. The code runs in the page, so Node checks it."""
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_where_to_stand_and_which_clips_stay():
    done = subprocess.run(["node", str(Path(__file__).with_name("place_check.mjs"))], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-1500:]


@pytest.mark.parametrize("name", ["index", "status", "voice"])
def test_every_name_on_a_page_is_used_once_and_exists(name):
    """Two parts of the page once shared a name, and the emergency address could not be saved."""
    import re
    web = Path(__file__).parent.parent / "web"
    ids = re.findall(r'\bid="([^"]+)"', (web / f"{name}.html").read_text(encoding="utf-8"))
    assert sorted(ids) == sorted(set(ids))
    if name == "index":
        code = "".join((web / f"{f}.js").read_text(encoding="utf-8") for f in ("app", "tools", "kit", "parents", "clipview", "big", "alarm", "own"))
        made = {"mealTip", "walk"}      # these are added by the page itself
        assert not set(re.findall(r'\$\("([A-Za-z]+)"\)', code)) - set(ids) - made
