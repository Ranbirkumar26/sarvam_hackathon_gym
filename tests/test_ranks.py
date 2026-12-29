"""The strength ranks: the page's own sums, run in Node, and what the coach is told about them."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from live import talk  # noqa: E402


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_sums_in_the_page(tmp_path):
    (tmp_path / "package.json").write_text('{"type": "module"}')
    (tmp_path / "web").mkdir()
    for f in ("ranks.js", "badges.js", "progress.js", "history.js"):
        shutil.copy(ROOT / "web" / f, tmp_path / "web" / f)
    shutil.copy(ROOT / "tests" / "ranks_check.js", tmp_path / "check.js")
    r = subprocess.run(["node", "check.js"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_the_coach_knows_the_ranks():
    t = talk.Turn.read({"text": "what is my rank", "strength": {"bench": {"score": 540, "weight": 80, "reps": 8}}})
    assert "bench press Platinum, 540 of 1000 (80 kg for 8 reps)" in talk.facts(t)
    assert [talk.tier(n) for n in (1, 199, 200, 899, 900, 1000)] == ["Wood", "Wood", "Bronze", "Titan", "Olympian", "Olympian"]


@pytest.mark.parametrize("bad", [[1], {"curl": {"score": 1, "weight": 1, "reps": 1}}, {"squat": {"score": 5000, "weight": 1, "reps": 1}}, {"squat": {"score": 9, "weight": float("nan"), "reps": 1}}])
def test_made_up_ranks_are_refused(bad):
    with pytest.raises((ValueError, TypeError, KeyError)):
        talk.Turn.read({"text": "hi", "strength": bad})
