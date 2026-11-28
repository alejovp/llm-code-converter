import statistics
import time

import pytest

from js2cpp import limits


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("HOST", raising=False)
    limits.reset()
    yield
    limits.reset()


@pytest.mark.parametrize(
    ("field", "cap"),
    [("JavaScript", 20_000), ("Extra instructions", 1_000), ("C++", 100_000), ("stdin", 65_536)],
)
def test_size_problem_at_and_over_each_cap(field, cap):
    assert limits.size_problem({field: "x" * cap}) is None
    assert limits.size_problem({field: "x" * (cap + 1)}) == (
        f"{field} is too long: {cap + 1:,} characters, the limit is {cap:,}."
    )


def test_size_problem_reports_first_field_and_treats_none_as_empty():
    fields = {"JavaScript": None, "C++": "x" * 100_001, "stdin": "x" * 70_000}
    assert limits.size_problem(fields).startswith("C++ is too long: 100,001 characters")


@pytest.mark.parametrize(
    ("host", "public"),
    [
        ("127.0.0.1", False),
        ("127.0.0.2", False),
        ("::1", False),
        ("[::1]", False),
        ("localhost", False),
        ("LOCALHOST", False),
        ("0.0.0.0", True),
        ("10.0.0.5", True),
        ("example.org", True),
    ],
)
def test_is_public(host, public):
    assert limits.is_public(host) is public


def test_public_mode_follows_host(monkeypatch):
    assert limits.public_mode() is False
    monkeypatch.setenv("HOST", "0.0.0.0")
    assert limits.public_mode() is True


class FakeError(Exception):
    def __init__(self, status_code):
        super().__init__(f"Error code: {status_code}")
        self.status_code = status_code


def test_quota_error_and_message():
    assert limits.is_quota_error(FakeError(429))
    assert not limits.is_quota_error(FakeError(500))
    assert not limits.is_quota_error(ValueError("x"))
    assert limits.quota_message("Groq") == (
        "The free quota for Groq is used up for now. "
        "Try another model or provider, or try again later."
    )


def test_startup_summary_names_every_value():
    text = limits.startup_summary()
    for value in ["20 conversions", "60 runs", "4 conversions", "2 runs", "20 waiting"]:
        assert value in text
    for value in ["20,000", "1,000", "100,000", "65,536", "8,192"]:
        assert value in text


def test_hourly_limiter_refuses_after_limit_and_slides():
    limiter = limits.HourlyLimiter(20, "conversions")
    for i in range(20):
        assert limiter.check("v", 1000.0 + i) is None
        limiter.record("v", 1000.0 + i)
    assert limiter.check("v", 1000.0 + 58 * 60) == (
        "You've reached 20 conversions this hour. Try again in 2 minutes."
    )
    assert limiter.check("v", 1000.0 + 3600.5) is None
    assert limiter.check("other", 1500.0) is None


def test_hourly_limiter_minutes_round_up_to_at_least_one():
    limiter = limits.HourlyLimiter(1, "runs")
    limiter.record("v", 0.0)
    assert limiter.check("v", 3599.9).endswith("Try again in 1 minute.")
    assert limiter.check("v", 0.0).endswith("Try again in 60 minutes.")


def test_hourly_limiter_forgets_idle_visitors():
    limiter = limits.HourlyLimiter(5, "runs")
    limiter.record("v", 0.0)
    assert limiter.check("v", 3601.0) is None
    assert "v" not in limiter.stamps


def test_job_slots_capacity_release_and_ttl():
    slots = limits.JobSlots(2, ttl=100.0)
    assert slots.acquire("a", "v1", 0.0) and slots.acquire("b", "v2", 1.0)
    assert not slots.acquire("c", "v3", 2.0)
    slots.release("a")
    assert slots.acquire("c", "v3", 3.0)
    assert not slots.acquire("d", "v4", 50.0)
    assert slots.acquire("d", "v4", 101.5)


def test_job_slots_claim_once_and_running_lookup():
    slots = limits.JobSlots(5, ttl=100.0)
    slots.acquire("a", "v1", 0.0)
    assert not slots.has_running("v1", 1.0)
    assert slots.claim("a", 1.0)
    assert slots.has_running("v1", 1.0) and not slots.has_running("v2", 1.0)
    assert not slots.claim("a", 2.0)
    assert not slots.claim("unknown", 2.0)
    slots.acquire("b", "v2", 0.0)
    assert not slots.claim("b", 100.5)
    slots.release("a")
    assert not slots.has_running("v1", 3.0)


def test_job_slots_free_only_waiting_jobs():
    slots = limits.JobSlots(5, ttl=100.0)
    slots.acquire("w1", "v", 0.0)
    slots.acquire("w2", "v", 0.0)
    slots.acquire("r", "v", 0.0)
    slots.claim("r", 1.0)
    slots.acquire("other", "v2", 0.0)
    slots.drop_waiting("v")
    assert set(slots.jobs) == {"r", "other"}
    slots.release_waiting("r")
    slots.release_waiting("other")
    assert set(slots.jobs) == {"r"}


def test_slot_capacities_and_ttl_match_plan():
    assert limits.SLOTS["convert"].capacity == 24
    assert limits.SLOTS["run"].capacity == 22
    assert limits.JOB_TTL == {"convert": 900.0, "run": 900.0}


def test_claim_needs_an_admitted_job():
    assert not limits.claim("convert", "s1", 1000.0)
    assert limits.admit("convert", "v", "s1", 1000.0) is None
    assert limits.claim("convert", "s1", 1001.0)
    assert not limits.claim("convert", "s1", 1002.0)
    assert not limits.claim("run", "s1", 1002.0)


def test_one_running_job_at_a_time_per_visitor_in_public_mode(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    assert limits.admit("run", "v", "tab1", 1000.0) is None
    assert limits.claim("run", "tab1", 1000.5)
    assert limits.admit("run", "v", "tab2", 1001.0) == limits.ONE_AT_A_TIME["run"]
    assert limits.ONE_AT_A_TIME["run"] == (
        "You already have a run in progress. Wait for it to finish."
    )
    assert limits.ONE_AT_A_TIME["convert"].startswith("You already have a conversion")
    assert "tab2" not in limits.SLOTS["run"].jobs
    assert limits.LIMITERS["run"].stamps["v"] == limits.deque([1000.0])
    limits.finish("run", "tab1")
    assert limits.admit("run", "v", "tab2", 1002.0) is None


def test_new_start_replaces_the_visitors_waiting_job(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    assert limits.admit("convert", "v", "old", 1000.0) is None
    assert limits.admit("convert", "v", "new", 1010.0) is None
    assert set(limits.SLOTS["convert"].jobs) == {"new"}
    assert not limits.claim("convert", "old", 1011.0)
    assert limits.claim("convert", "new", 1011.0)


def test_page_closed_frees_waiting_jobs_only():
    limits.admit("convert", "v", "page", 1000.0)
    limits.admit("run", "v", "page", 1000.0)
    limits.claim("run", "page", 1001.0)
    limits.page_closed("page")
    assert "page" not in limits.SLOTS["convert"].jobs
    assert "page" in limits.SLOTS["run"].jobs


def test_several_tabs_allowed_locally():
    assert limits.admit("run", "v", "tab1", 1000.0) is None
    assert limits.admit("run", "v", "tab2", 1000.0) is None


def test_mid_stream_429_code_is_a_quota_error():
    class StreamError(Exception):
        code = "429"

    assert limits.is_quota_error(StreamError("Rate limit exceeded"))
    assert limits.NOT_STARTED == (
        "This request was not started from the page. Reload the page and try again."
    )


def test_admit_locally_has_no_hourly_limit():
    for i in range(25):
        assert limits.admit("convert", "v", f"s{i}", 1000.0 + i) is None
        limits.finish("convert", f"s{i}")


def test_admit_in_public_mode_refuses_21st_conversion(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    for i in range(20):
        assert limits.admit("convert", "v", f"s{i}", 1000.0 + i) is None
        limits.finish("convert", f"s{i}")
    message = limits.admit("convert", "v", "s20", 1100.0)
    assert message.startswith("You've reached 20 conversions this hour.")
    assert "s20" not in limits.SLOTS["convert"].jobs
    assert limits.admit("convert", "someone-else", "s21", 1100.0) is None


def test_admit_in_public_mode_refuses_61st_run(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    for i in range(60):
        assert limits.admit("run", "v", f"s{i}", 1000.0 + i) is None
        limits.finish("run", f"s{i}")
    assert limits.admit("run", "v", "s60", 1100.0).startswith("You've reached 60 runs")


def test_admit_busy_when_slots_full_and_does_not_record(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    for i in range(22):
        assert limits.admit("run", f"v{i}", f"s{i}", 1000.0) is None
    assert limits.admit("run", "late", "s22", 1000.0) == limits.BUSY
    assert "late" not in limits.LIMITERS["run"].stamps
    limits.finish("run", "s0")
    assert limits.admit("run", "late", "s22", 1001.0) is None


def test_admit_is_fast(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    durations = []
    for i in range(1000):
        start = time.perf_counter()
        limits.admit("convert", f"v{i % 50}", f"s{i}", 1000.0 + i)
        durations.append(time.perf_counter() - start)
        limits.finish("convert", f"s{i}")
    assert statistics.median(durations) < 0.005


@pytest.mark.parametrize(("host", "refused_at"), [("127.0.0.1", None), ("0.0.0.0", 21)])
def test_completion_criterion_local_vs_public(monkeypatch, host, refused_at):
    monkeypatch.setenv("HOST", host)
    refused = None
    for n in range(1, 26):
        if limits.admit("convert", "203.0.113.7", f"s{n}", 1000.0 + n) and refused is None:
            refused = n
        limits.finish("convert", f"s{n}")
    assert refused == refused_at


def test_startup_summary_without_runs_names_only_conversion_limits():
    text = limits.startup_summary(runs=False)
    assert text == (
        "Public mode: 20 conversions per visitor per hour; 4 conversions at once, "
        "20 waiting; input caps in characters: JavaScript 20,000, Extra instructions 1,000; "
        "model reply 8,192 tokens."
    )


def test_visitor_address_uses_connection_when_header_not_configured(monkeypatch):
    monkeypatch.delenv("JS2CPP_CLIENT_IP_HEADER", raising=False)
    headers = {"cf-connecting-ip": "81.40.1.2"}
    assert limits.visitor_address(headers, "172.71.1.1") == ("172.71.1.1", None)
    assert limits.visitor_address(None, None) == ("local", None)


@pytest.mark.parametrize("value", ["81.40.1.2", " 81.40.1.2 ", "2a02:9130::1"])
def test_visitor_address_uses_configured_header(monkeypatch, value):
    monkeypatch.setenv("JS2CPP_CLIENT_IP_HEADER", "CF-Connecting-IP")
    headers = {"cf-connecting-ip": value}
    assert limits.visitor_address(headers, "172.71.1.1") == (value.strip(), None)


@pytest.mark.parametrize(
    "headers",
    [None, {}, {"cf-connecting-ip": "not-an-ip"}, {"cf-connecting-ip": "1.2.3.4, 5.6.7.8"}],
)
def test_visitor_address_falls_back_and_warns_once(monkeypatch, headers):
    monkeypatch.setenv("JS2CPP_CLIENT_IP_HEADER", "CF-Connecting-IP")
    visitor, warning = limits.visitor_address(headers, "172.71.1.1")
    assert visitor == "172.71.1.1"
    assert warning == limits.HEADER_MISSING.format(name="CF-Connecting-IP")
    assert limits.visitor_address(headers, "172.71.1.1") == ("172.71.1.1", None)


def test_busy_error_and_message():
    assert limits.is_busy_error(FakeError(503))
    assert not limits.is_busy_error(FakeError(429))
    streamed = ValueError("x")
    streamed.code = 503
    assert limits.is_busy_error(streamed)
    assert limits.busy_message("gemini-3.8-flash") == (
        "The model gemini-3.8-flash is busy right now. Try another model, or try again in a minute."
    )
