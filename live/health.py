"""How the app is doing: one line of JSON per event, how long things take, and a rest for a Sarvam product that keeps failing.

Nothing here holds what a person said, their address or their contact.
"""
from __future__ import annotations

import json
import math
import time
from collections import defaultdict, deque

FAILS, REST = 4, 20         # this many failures in a row, then this many seconds of not asking
PRODUCTS = {
    "Sarvam 105B": "answers questions, over Token Factory",
    "Gemma 4": "looks at meal photos, over Token Factory",
    "Prism": "spots danger signs and off-topic questions",
    "Saaras": "hears what you say",
    "Bulbul": "the coach's voice",
    "Mayura": "carries the chat into other languages",
    "Dictate": "turns a spoken set into numbers",
    "Document AI": "reads a training plan or diet chart",
    "Voice Agents": "runs the weekly check-in",
}
PATHS = {"/v2/chat/completions": "Sarvam 105B", "/v1/chat/completions": "Sarvam 105B", "/v2/systemone": "Prism", "/speech-to-text": "Saaras", "/text-to-speech": "Bulbul",
         "/translate": "Mayura", "/v2/dictate": "Dictate"}


def product(path: str, model: str = "") -> str:
    return "Gemma 4" if model == "gemma4" else PATHS.get(path) or ("Document AI" if path.startswith("/doc-ai") else path)


def log(event: str, **facts) -> None:
    print(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **facts}, ensure_ascii=False), flush=True)


class Times:
    """The last 500 of each thing that was timed."""

    def __init__(self) -> None:
        self.started = time.time()
        self.seen: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=500))
        self.total: dict[str, int] = defaultdict(int)
        self.failed: dict[str, int] = defaultdict(int)

    def add(self, name: str, seconds: float, good: bool) -> None:
        self.seen[name].append(seconds * 1000)
        self.total[name] += 1
        self.failed[name] += not good

    def of(self, name: str) -> dict:
        ms = sorted(self.seen[name]) if name in self.seen else []
        at = lambda share: round(ms[max(0, math.ceil(share * len(ms)) - 1)]) if ms else None    # noqa: E731
        return {"name": name, "calls": self.total.get(name, 0), "failed": self.failed.get(name, 0), "p50": at(.5), "p95": at(.95)}


class Resting(Exception):
    """This product failed several times in a row, so it isn't asked for a moment."""


class Breaker:
    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.fails: dict[str, int] = defaultdict(int)
        self.until: dict[str, float] = {}

    def check(self, name: str) -> None:
        if self.resting(name):
            raise Resting(name)
        if name in self.until:              # the rest is over: let this one through, and hold the others until it answers
            self.until[name] = self.clock() + REST

    def resting(self, name: str) -> bool:
        return self.clock() < self.until.get(name, 0)

    def result(self, name: str, good: bool) -> None:
        if good:
            self.fails.pop(name, None)
            self.until.pop(name, None)
            return
        self.fails[name] += 1
        if self.fails[name] >= FAILS:
            self.until[name] = self.clock() + REST
            log("resting", product=name, seconds=REST)


class Watched:
    """Times one call to a product, and tells the breaker how it went. Set `good` or `down` before it ends."""

    def __init__(self, name: str) -> None:
        self.name, self.good, self.down = name, False, True

    def __enter__(self) -> Watched:
        breaker.check(self.name)
        self.began = time.monotonic()
        return self

    def answered(self, status: int) -> None:
        """A refusal, like a bad key or a bad request, is a failure but doesn't mean that the product is down."""
        self.good, self.down = status < 400, status >= 500

    def __exit__(self, *_) -> None:
        times.add(self.name, time.monotonic() - self.began, self.good)
        breaker.result(self.name, not self.down)


times, breaker = Times(), Breaker()
