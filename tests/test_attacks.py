"""Things a stranger could send. Each of these broke something once, or would have."""
import json

import pytest
from fastapi.testclient import TestClient

from live import server
from live.curl import CurlCoach
from live.engine import MOST_FRAMES, LiveCoach
from live.server import JOINTS, Pace

ODD = [None, True, 0, -1, 1e308, "", "\x00", "A" * 5000, "\ud800", "'; DROP TABLE x;--", "<script>alert(1)</script>", [], {}, {"a": {"b": []}}, ["\ud800"]]
FIELDS = {"/api/talk": ("text", "history", "last", "plan", "goal", "food", "coach", "strength"), "/api/session": ("text", "sets", "coach"), "/api/machine": ("text",),
          "/api/meal": ("text",), "/api/hear-week": ("sets", "coach"), "/api/parents": ("language", "note", "careful"), "/api/own-coach": ("name", "about", "language"),
          "/api/my-week": ("sets",), "/api/pin": ("pin",), "/api/week": ("pin", "sets"), "/api/level": ("text",), "/api/alert": ("reason", "pin", "place")}


@pytest.fixture
def page(monkeypatch):
    async def yes(who):
        return True

    async def down(*a, **k):
        raise server.VoiceError("No network in tests.")
    monkeypatch.setattr(server.voice, "key", "x")
    for call in ("_post", "_get", "_make"):
        monkeypatch.setattr(server.voice, call, down)
    monkeypatch.setattr(server.limit, "take", yes)
    return TestClient(server.app, base_url="http://localhost", raise_server_exceptions=False)


@pytest.mark.parametrize("path", FIELDS)
def test_odd_values_are_refused_not_crashed_on(page, path):
    for field in FIELDS[path]:
        for value in ODD:
            r = page.post(path, content=json.dumps({"text": "hello", "language": "hi-IN", field: value}))
            assert r.status_code != 500, (path, field, value)
    for raw in (b"", b"[]", b"null", b"{", b"[" * 3000, b'{"text":NaN}', b"\xff\xfe\x00"):
        assert page.post(path, content=raw).status_code != 500, (path, raw[:10])


def test_the_api_is_not_described_to_strangers(page):
    assert page.get("/openapi.json").status_code == page.get("/docs").status_code == 404


def test_another_site_is_turned_away_before_its_upload_is_read(page, monkeypatch):
    async def read(*_):
        raise AssertionError("it was read")
    monkeypatch.setattr(server, "read_body", read)
    for path in (*FIELDS, "/api/hear", "/api/log", "/api/read-plan"):
        assert page.post(path, content=b"x" * 5000, headers={"origin": "https://evil.example"}).status_code == 403, path


def test_a_body_that_says_it_is_too_big_is_not_read(page):
    assert page.post("/api/read-plan", content=b"\xff\xd8\xff" + b"0" * (server.notes.MAX_FILE + 10)).status_code == 422


def body(low: float) -> dict:
    y = (.2, .2, .45 + low, .45 + low, .7, .7, .95, .95, .3, .3, .4, .4)
    return {name: (.45 if i % 2 else .55, y[i], .95) for i, name in enumerate(JOINTS)}


@pytest.mark.parametrize("kind", [LiveCoach, CurlCoach])
def test_sitting_in_a_squat_forever_does_not_use_up_the_server(kind):
    coach, t = kind(), 0.0
    for i in range(MOST_FRAMES * 2):
        t += .033
        coach.add(t, body(0 if i < 60 else .2))
    assert max(len(v) for v in vars(coach).values() if hasattr(v, "__len__")) <= MOST_FRAMES + 1


async def _flood(monkeypatch):
    slept = []

    async def nap(s):
        slept.append(s)
    monkeypatch.setattr(server.asyncio, "sleep", nap)
    pace = Pace()
    for _ in range(server.FASTEST * 3):
        await pace.wait()
    return slept


def test_a_socket_that_sends_too_much_has_to_wait(monkeypatch):
    import asyncio
    assert len(asyncio.run(_flood(monkeypatch))) == 3
