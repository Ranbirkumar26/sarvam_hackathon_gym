"""Every test starts with nothing remembered from the last one."""
import pytest

from live import health, server
from live.store import Store


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    store = Store("")
    monkeypatch.setattr(server, "store", store)
    monkeypatch.setattr(health, "breaker", health.Breaker())
    monkeypatch.setattr(server, "breaker", health.breaker)
    monkeypatch.setattr(health, "times", health.Times())
    monkeypatch.setattr(server, "times", health.times)
    server.sending.clear()
    server.open_sockets.clear()
