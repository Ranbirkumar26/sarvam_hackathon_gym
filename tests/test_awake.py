"""The visit that keeps the free host from sleeping."""
import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from live import awake  # noqa: E402


def test_only_on_render_and_only_when_switched_on(monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    monkeypatch.setenv("KEEP_AWAKE", "1")
    assert awake.address() == ""
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://x.onrender.com/")
    assert awake.address() == "https://x.onrender.com/health"
    monkeypatch.setenv("KEEP_AWAKE", "0")
    assert awake.address() == ""


def test_it_visits_before_the_host_sleeps_and_survives_a_failure():
    assert awake.EVERY < 15 * 60
    seen = []

    def answer(request):
        seen.append(str(request.url))
        if len(seen) == 1:
            raise httpx.ConnectError("down")
        return httpx.Response(200)

    async def run():
        task = asyncio.create_task(awake.stay_awake("https://x.test/health", 0.01, httpx.MockTransport(answer)))
        await asyncio.sleep(0.3)
        task.cancel()

    asyncio.run(run())
    assert len(seen) >= 2 and set(seen) == {"https://x.test/health"}
