from __future__ import annotations

import ipaddress
import math
import os
import threading
from collections import deque

MAX_CHARS = {
    "JavaScript": 20_000,
    "Extra instructions": 1_000,
    "C++": 100_000,
    "stdin": 65_536,
}
MAX_REPLY_TOKENS = 8_192
RUNNING = {"convert": 4, "run": 2}
WAITING = 20
PER_HOUR = {"convert": 20, "run": 60}
NOUN = {"convert": "conversions", "run": "runs"}
WINDOW = 3600.0
JOB_TTL = {"convert": 600.0, "run": 300.0}
BUSY = "The site is busy. Try again in a minute."
REPLY_CUT = "The reply hit the length limit, so the code may be incomplete."


def size_problem(fields: dict[str, str | None]) -> str | None:
    for name, text in fields.items():
        size, cap = len(text or ""), MAX_CHARS[name]
        if size > cap:
            return f"{name} is too long: {size:,} characters, the limit is {cap:,}."
    return None


def is_public(host: str) -> bool:
    name = host.strip().strip("[]")
    if name.lower() == "localhost":
        return False
    try:
        return not ipaddress.ip_address(name).is_loopback
    except ValueError:
        return True


def public_mode() -> bool:
    return is_public(os.getenv("HOST", "127.0.0.1"))


def is_quota_error(exc: BaseException) -> bool:
    return getattr(exc, "status_code", None) == 429


def quota_message(provider_label: str) -> str:
    return (
        f"The free quota for {provider_label} is used up for now. "
        "Try another model or provider, or try again later."
    )


def startup_summary() -> str:
    caps = ", ".join(f"{name} {cap:,}" for name, cap in MAX_CHARS.items())
    return (
        f"Public mode: {PER_HOUR['convert']} {NOUN['convert']} and {PER_HOUR['run']} "
        f"{NOUN['run']} per visitor per hour; {RUNNING['convert']} {NOUN['convert']} and "
        f"{RUNNING['run']} {NOUN['run']} at once, {WAITING} waiting each; "
        f"input caps in characters: {caps}; model reply {MAX_REPLY_TOKENS:,} tokens."
    )


class HourlyLimiter:
    def __init__(self, limit: int, noun: str) -> None:
        self.limit = limit
        self.noun = noun
        self.stamps: dict[str, deque[float]] = {}

    def check(self, visitor: str, now: float) -> str | None:
        stamps = self.stamps.get(visitor)
        if not stamps:
            return None
        while stamps and stamps[0] <= now - WINDOW:
            stamps.popleft()
        if not stamps:
            del self.stamps[visitor]
            return None
        if len(stamps) < self.limit:
            return None
        minutes = max(1, math.ceil((stamps[0] + WINDOW - now) / 60))
        return f"You've reached {self.limit} {self.noun} this hour. Try again in {minutes} minutes."

    def record(self, visitor: str, now: float) -> None:
        self.stamps.setdefault(visitor, deque()).append(now)


class JobSlots:
    def __init__(self, capacity: int, ttl: float) -> None:
        self.capacity = capacity
        self.ttl = ttl
        self.jobs: dict[str, float] = {}

    def acquire(self, key: str, now: float) -> bool:
        self.jobs = {k: t for k, t in self.jobs.items() if now - t < self.ttl}
        if key not in self.jobs and len(self.jobs) >= self.capacity:
            return False
        self.jobs[key] = now
        return True

    def release(self, key: str) -> None:
        self.jobs.pop(key, None)


LIMITERS: dict[str, HourlyLimiter] = {}
SLOTS: dict[str, JobSlots] = {}
_LOCK = threading.Lock()


def reset() -> None:
    with _LOCK:
        LIMITERS.clear()
        LIMITERS.update({a: HourlyLimiter(PER_HOUR[a], NOUN[a]) for a in PER_HOUR})
        SLOTS.clear()
        SLOTS.update({a: JobSlots(RUNNING[a] + WAITING, JOB_TTL[a]) for a in RUNNING})


reset()


def admit(action: str, visitor: str, session: str, now: float) -> str | None:
    public = public_mode()
    with _LOCK:
        limiter = LIMITERS[action]
        if public and (message := limiter.check(visitor, now)):
            return message
        if not SLOTS[action].acquire(session, now):
            return BUSY
        if public:
            limiter.record(visitor, now)
        return None


def finish(action: str, session: str) -> None:
    with _LOCK:
        SLOTS[action].release(session)
