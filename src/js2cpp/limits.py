from __future__ import annotations

import ipaddress
import math
import os
import threading
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass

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
JOB_TTL = {"convert": 900.0, "run": 900.0}
BUSY = "The site is busy. Try again in a minute."
ONE_AT_A_TIME = {
    "convert": "You already have a conversion in progress. Wait for it to finish.",
    "run": "You already have a run in progress. Wait for it to finish.",
}
HEADER_MISSING = (
    "Warning: JS2CPP_CLIENT_IP_HEADER is {name}, but a request had no valid {name} header, "
    "so the connection address is used; check the proxy in front of the app."
)
NOT_STARTED = "This request was not started from the page. Reload the page and try again."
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
    return getattr(exc, "status_code", None) == 429 or str(getattr(exc, "code", "")) == "429"


def quota_message(provider_label: str) -> str:
    return (
        f"The free quota for {provider_label} is used up for now. "
        "Try another model or provider, or try again later."
    )


def is_busy_error(exc: BaseException) -> bool:
    return getattr(exc, "status_code", None) == 503 or str(getattr(exc, "code", "")) == "503"


def busy_message(model: str) -> str:
    return f"The model {model} is busy right now. Try another model, or try again in a minute."


RUN_ONLY_CAPS = ("C++", "stdin")


def startup_summary(runs: bool = True) -> str:
    if not runs:
        caps = ", ".join(
            f"{name} {cap:,}" for name, cap in MAX_CHARS.items() if name not in RUN_ONLY_CAPS
        )
        return (
            f"Public mode: {PER_HOUR['convert']} {NOUN['convert']} per visitor per hour; "
            f"{RUNNING['convert']} {NOUN['convert']} at once, {WAITING} waiting; "
            f"input caps in characters: {caps}; model reply {MAX_REPLY_TOKENS:,} tokens."
        )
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
        unit = "minute" if minutes == 1 else "minutes"
        return f"You've reached {self.limit} {self.noun} this hour. Try again in {minutes} {unit}."

    def record(self, visitor: str, now: float) -> None:
        self.stamps.setdefault(visitor, deque()).append(now)


@dataclass
class Job:
    visitor: str
    started_at: float
    claimed: bool = False


class JobSlots:
    def __init__(self, capacity: int, ttl: float) -> None:
        self.capacity = capacity
        self.ttl = ttl
        self.jobs: dict[str, Job] = {}

    def _expire(self, now: float) -> None:
        self.jobs = {k: j for k, j in self.jobs.items() if now - j.started_at < self.ttl}

    def acquire(self, key: str, visitor: str, now: float) -> bool:
        self._expire(now)
        if key not in self.jobs and len(self.jobs) >= self.capacity:
            return False
        self.jobs[key] = Job(visitor, now)
        return True

    def has_running(self, visitor: str, now: float) -> bool:
        self._expire(now)
        return any(job.visitor == visitor and job.claimed for job in self.jobs.values())

    def drop_waiting(self, visitor: str) -> None:
        self.jobs = {k: j for k, j in self.jobs.items() if j.claimed or j.visitor != visitor}

    def release_waiting(self, key: str) -> None:
        job = self.jobs.get(key)
        if job is not None and not job.claimed:
            del self.jobs[key]

    def claim(self, key: str, now: float) -> bool:
        self._expire(now)
        job = self.jobs.get(key)
        if job is None or job.claimed:
            return False
        job.claimed = True
        return True

    def release(self, key: str) -> None:
        self.jobs.pop(key, None)


LIMITERS: dict[str, HourlyLimiter] = {}
SLOTS: dict[str, JobSlots] = {}
_LOCK = threading.Lock()
_header_warned = False


def reset() -> None:
    global _header_warned
    with _LOCK:
        _header_warned = False
        LIMITERS.clear()
        LIMITERS.update({a: HourlyLimiter(PER_HOUR[a], NOUN[a]) for a in PER_HOUR})
        SLOTS.clear()
        SLOTS.update({a: JobSlots(RUNNING[a] + WAITING, JOB_TTL[a]) for a in RUNNING})


reset()


def visitor_address(
    headers: Mapping[str, str] | None, client_host: str | None
) -> tuple[str, str | None]:
    global _header_warned
    connection = client_host or "local"
    name = os.getenv("JS2CPP_CLIENT_IP_HEADER", "").strip()
    if not name:
        return connection, None
    value = next((v for k, v in (headers or {}).items() if k.lower() == name.lower()), "").strip()
    try:
        ipaddress.ip_address(value)
        return value, None
    except ValueError:
        pass
    with _LOCK:
        if _header_warned:
            return connection, None
        _header_warned = True
    return connection, HEADER_MISSING.format(name=name)


def admit(action: str, visitor: str, session: str, now: float) -> str | None:
    public = public_mode()
    with _LOCK:
        limiter, slots = LIMITERS[action], SLOTS[action]
        if public and slots.has_running(visitor, now):
            return ONE_AT_A_TIME[action]
        if public and (message := limiter.check(visitor, now)):
            return message
        if public:
            slots.drop_waiting(visitor)
        if not slots.acquire(session, visitor, now):
            return BUSY
        if public:
            limiter.record(visitor, now)
        return None


def claim(action: str, session: str, now: float) -> bool:
    with _LOCK:
        return SLOTS[action].claim(session, now)


def finish(action: str, session: str) -> None:
    with _LOCK:
        SLOTS[action].release(session)


def page_closed(session: str) -> None:
    with _LOCK:
        for slots in SLOTS.values():
            slots.release_waiting(session)
