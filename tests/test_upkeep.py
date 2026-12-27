"""Speed, limits and staying up: the shared store, the breaker, timings, alerts that aren't sent twice, and logs."""
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from live import health, server
from live.alert import Alerts
from live.store import Store
from live.voice import Voice, VoiceError

FRAME = json.dumps({"t": 0, "p": None})


@pytest.fixture
def client():
    return TestClient(server.app, base_url="http://localhost")


@pytest.fixture(scope="module")
def redis_url():
    if url := os.environ.get("TEST_REDIS_URL"):
        yield url
        return
    if not shutil.which("redis-server"):
        pytest.skip("no Redis here")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server_ = subprocess.Popen(["redis-server", "--port", str(port), "--save", "", "--daemonize", "no"], stdout=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            break
        except OSError:
            time.sleep(.1)
    yield f"redis://127.0.0.1:{port}"
    server_.terminate()
    server_.wait()


async def use(store):
    await store.put("a", b"1", 60)
    first = await store.get("a"), await store.take("a"), await store.take("a")
    return first, [await store.count("n", 60) for _ in range(3)]


def test_the_store_works_the_same_with_and_without_redis(redis_url):
    async def both():
        far = Store(redis_url)
        await far.far.flushdb()
        got = await use(far), await use(Store(""))
        assert not far.near, "it should all be in Redis"
        assert 0 < await far.far.ttl("n") <= 60
        await far.far.aclose()
        return got
    with_redis, without = asyncio.run(both())
    assert with_redis == without == ((b"1", b"1", None), [1, 2, 3])


def test_a_dead_redis_does_not_stop_the_app(capsys):
    async def run():
        store = Store("redis://127.0.0.1:1")
        return await use(store), store.shared
    assert asyncio.run(run()) == (((b"1", b"1", None), [1, 2, 3]), False)
    assert capsys.readouterr().out.count("redis_down") == 1      # it is left alone, not asked again every time


def test_things_in_the_store_run_out_and_never_pile_up():
    clock = [0.0]
    store = Store("", clock=lambda: clock[0])

    async def run():
        await store.count("n", 10)
        clock[0] = 11
        assert await store.count("n", 10) == 1
        for i in range(6000):
            await store.put(str(i), b"x", 100)
        assert len(store.near) == 5000
    asyncio.run(run())


def tts(seen):
    def answer(request):
        seen.append(request.url.path)
        return httpx.Response(200, json={"audios": [base64.b64encode(b"RIFFsound").decode()]})
    return httpx.MockTransport(answer)


def test_a_redeploy_does_not_pay_for_the_same_line_again(redis_url, tmp_path):
    async def run():
        seen = []
        for folder in ("before", "after"):                      # a new, empty disk
            store = Store(redis_url)
            voice = Voice(tts(seen), tmp_path / folder, store)
            path = await voice.line("en-IN", "partial_1", "strict")
            assert path.read_bytes() == b"RIFFsound"
            await store.far.aclose()
        return seen
    assert len(asyncio.run(run())) == 1


def test_new_lines_are_limited_but_made_ones_and_safety_lines_are_free(client, monkeypatch, tmp_path):
    seen = []
    voice = Voice(tts(seen), tmp_path)
    voice.key = "k"
    monkeypatch.setattr(server, "voice", voice)
    monkeypatch.setattr(server, "new_lines", server.Limit(1, 10))
    first = "/voice/en-IN/partial_1.wav?tone=strict"
    assert client.get(first).status_code == 200
    blocked = client.get("/voice/hi-IN/partial_1.wav?tone=strict")
    assert blocked.status_code == 502 and "new lines" in blocked.json()["error"]
    assert blocked.headers["cache-control"] == "no-cache"
    again = client.get(first)
    assert again.status_code == 200 and "max-age=3600" in again.headers["cache-control"]
    assert client.get("/safety/en-IN/alarm.wav").status_code == 200
    assert len(seen) == 2


def test_a_product_that_keeps_failing_is_rested_then_tried_once(monkeypatch):
    clock, asked, up = [0.0], [], [False]
    monkeypatch.setattr(health, "breaker", health.Breaker(lambda: clock[0]))

    def answer(request):
        asked.append(1)
        if not up[0]:
            raise httpx.ConnectTimeout("slow")
        return httpx.Response(200, json={"ok": 1})

    async def ask(voice):
        try:
            return await voice.think({})
        except VoiceError as e:
            return str(e)

    async def run():
        voice = Voice(httpx.MockTransport(answer))
        for _ in range(health.FAILS):
            assert "reach" in await ask(voice)
        assert "right now" in await ask(voice) and len(asked) == health.FAILS       # answered at once, without asking
        clock[0] = health.REST + 1
        assert "reach" in await ask(voice) and "right now" in await ask(voice)      # one try, still down
        clock[0], up[0] = 2 * health.REST + 2, True
        assert await ask(voice) == {"ok": 1} == await ask(voice)
    asyncio.run(run())


def test_a_bad_key_is_a_failure_but_not_an_outage():
    async def run():
        voice = Voice(httpx.MockTransport(lambda _: httpx.Response(403, json={})))
        for _ in range(8):
            with pytest.raises(VoiceError, match="API key"):
                await voice.think({})
    asyncio.run(run())
    assert health.times.of("Sarvam 105B")["failed"] == 8 and not health.breaker.resting("Sarvam 105B")


def test_p95_is_the_slowest_one_in_twenty():
    times = health.Times()
    assert times.of("x") == {"name": "x", "calls": 0, "failed": 0, "p50": None, "p95": None}
    for ms in range(1, 101):
        times.add("x", ms / 1000, True)
    assert (times.of("x")["p50"], times.of("x")["p95"]) == (50, 95)


def linked(monkeypatch, answer):
    for k, v in {"ALERT_PIN": "secret-pin", "TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(server, "alerts", Alerts(httpx.MockTransport(answer)))


def test_an_alert_that_is_asked_for_twice_goes_out_once(client, monkeypatch):
    sent, works = [], [False]

    def answer(request):
        sent.append(1)
        return httpx.Response(200 if works[0] else 400)
    linked(monkeypatch, answer)

    def alert(key, pin="secret-pin"):
        return client.post("/api/alert", json={"reason": "asked", "pin": pin}, headers={"Idempotency-Key": key}).json()
    with client:                                   # one event loop, as in the real app
        assert alert("emergency-1")["failed"] == ["Telegram"]
        works[0] = True
        assert alert("emergency-1")["sent"] == ["Telegram"]      # a failure is really tried again
        assert alert("emergency-1")["sent"] == ["Telegram"] and len(sent) == 2
        assert alert("emergency-1", "wrong")["sent"] == []       # the key doesn't stand in for the PIN
        assert alert("emergency-2")["sent"] == ["Telegram"] and len(sent) == 3


def test_open_sockets_are_limited_and_given_back(client, monkeypatch):
    monkeypatch.setattr(server, "MAX_SOCKETS", 1)
    with client.websocket_connect("/watch") as ws:
        ws.send_text(FRAME)
        with pytest.raises(WebSocketDisconnect) as full, client.websocket_connect("/live"):
            pass
        assert full.value.code == 1013
    for _ in range(50):
        if not server.open_sockets:
            break
        time.sleep(.02)
    with client.websocket_connect("/live") as ws:
        assert "opening" in ws.receive_json()


def test_logs_are_json_and_hold_no_words_tickets_or_addresses(client, capsys):
    client.post("/api/talk", json={"text": "my chest hurts badly"})
    client.get("/said/very-secret-ticket.wav")
    client.get("/health")
    out = capsys.readouterr().out
    lines = [json.loads(line) for line in out.splitlines()]
    assert [(line["route"], line["status"]) for line in lines] == [("/api/talk", 200), ("/said/{ticket}.wav", 404)]
    assert "chest" not in out and "secret" not in out and "testclient" not in out


def test_the_status_page_counts_and_says_nothing_private(client, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "never-show-this")
    page = client.get("/api/status")
    assert page.status_code == 200 and "never-show" not in page.text
    assert [p["name"] for p in page.json()["sarvam"]] == list(health.PRODUCTS)


def test_safe_headers_everywhere(client):
    for path in ("/", "/api/info", "/api/nothing"):
        h = client.get(path).headers
        assert "object-src 'none'" in h["content-security-policy"] and "max-age" in h["strict-transport-security"]
        assert h["x-content-type-options"] == "nosniff" and h["x-request-id"]
    assert "'unsafe-inline'" not in client.get("/").headers["content-security-policy"].split("style-src")[0]
    assert "max-age=2592000" in client.get("/vendor/pose/pose.js").headers["cache-control"]
    assert client.get("/app.js").headers["cache-control"] == "no-cache"


def test_a_stranger_guessing_pins_cannot_silence_the_owners_alarm(client, monkeypatch):
    linked(monkeypatch, lambda _: httpx.Response(200))
    monkeypatch.setenv("TRUST_PROXY", "cf-connecting-ip")

    def alert(pin, address):
        return client.post("/api/alert", json={"reason": "asked", "pin": pin}, headers={"CF-Connecting-IP": address}).json()
    for i in range(30):
        assert not alert(f"guess-{i}", "203.0.113.9")["sent"]
    assert not alert("secret-pin", "203.0.113.9")["sent"]          # the guesser is locked out, even with a lucky guess
    assert alert("secret-pin", "198.51.100.7")["sent"] == ["Telegram"]


def test_a_stranger_cannot_lock_the_owner_out_of_the_weekly_report(monkeypatch, tmp_path):
    monkeypatch.setenv("ALERT_PIN", "secret-pin")
    monkeypatch.setenv("REPORT_TOKEN", "a-long-report-token")
    kept = server.week.Log(tmp_path)
    for i in range(30):
        assert kept.read(f"guess-{i}", "stranger") is None
    assert kept.read("a-long-report-token", "stranger") is None and kept.read("a-long-report-token", "owner")


def test_one_ipv6_home_counts_as_one_visitor(monkeypatch):
    monkeypatch.setenv("TRUST_PROXY", "cf-connecting-ip")
    who = lambda a: server.visitor(type("R", (), {"headers": {"cf-connecting-ip": a}, "client": None}))  # noqa: E731
    assert who("2001:db8:1:2::1") == who("2001:db8:1:2:ffff::9") != who("2001:db8:1:3::1")
    assert who("203.0.113.9") == "203.0.113.9" and who("not an address") == "not an address"


HOSTILE = ["/../.env", "/%2e%2e/.env", "/..%2f..%2f.env", "/%2e%2e%2f%2e%2e%2f.env", "/.env", "/.git/config", "/live/server.py", "/data/week.json",
           "/voice/en-IN/..%2f..%2f.env.wav", "/safety/../../x.wav", "/safety/xx/alarm.wav?voice=%00", "/said/%00.wav", "/api/plan?past=" + "9" * 5000]


@pytest.mark.parametrize("path", HOSTILE)
def test_nothing_private_can_be_fetched(client, monkeypatch, path):
    monkeypatch.setenv("SARVAM_API_KEY", "never-show-this")
    r = client.get(path)
    assert r.status_code in (400, 404, 503) and "never-show" not in r.text and "SARVAM" not in r.text.replace("Add SARVAM_API_KEY to .env", "")


@pytest.mark.parametrize("body", [b"", b"null", b"[]", b"{", b"\xff\xfe", b"[" * 15000, b'{"text": 1e999}', b'{"text": {"$ne": 1}}',
                                  b'{"reason": ["stuck"], "pin": {}}', b'{"sets": [[[]]], "pin": "x"}', b"A" * 70000])
def test_odd_bodies_never_crash_it(client, body):
    for path in ("/api/talk", "/api/alert", "/api/my-week", "/api/week", "/api/level", "/api/hear", "/api/log", "/api/read-plan"):
        assert client.post(path, content=body).status_code < 504 and client.post(path, content=body).status_code != 500


def test_the_running_server_never_logs_an_address_or_someones_sets(tmp_path):
    """Starts it the way Render does, because the web server writes lines of its own."""
    import re
    import sys

    import websockets.sync.client as sockets
    command = re.search(r"startCommand: uvicorn (.+)", (server.ROOT / "render.yaml").read_text()).group(1)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    out = tmp_path / "log"
    args = command.replace("$PORT", str(port)).replace("0.0.0.0", "127.0.0.1").split()
    with out.open("w") as f:
        app = subprocess.Popen([sys.executable, "-m", "uvicorn", *args], cwd=server.ROOT, stdout=f, stderr=f,
                               env={**os.environ, "SARVAM_API_KEY": "", "REDIS_URL": "", "KEEP_AWAKE": "0", "PYTHONUNBUFFERED": "1"})
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/health")
                break
            except httpx.TransportError:
                time.sleep(.1)
        with sockets.connect(f"ws://127.0.0.1:{port}/live?exercise=squat&past=5,8,7.5,2,6") as ws:
            assert "opening" in ws.recv()
    finally:
        app.terminate()
        app.wait(20)
    lines = out.read_text().splitlines()
    assert [json.loads(line)["event"] for line in lines] == ["started", "set", "stopped"]
    assert "127.0.0.1" not in out.read_text() and "7.5" not in out.read_text()
