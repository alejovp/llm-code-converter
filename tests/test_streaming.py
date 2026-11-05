"""Stream a conversion through a fake OpenAI client (no network, no API key)."""

import sys
import types
from types import SimpleNamespace as NS

import pytest

from js2cpp.converter import extract_code, stream_conversion

PIECES = ["Sure!\n```cpp\n#include <iostream>\n", "int main() {", ' std::cout << "hi\\n"; }\n```']


class FakeOpenAI:
    last_kwargs: dict = {}

    def __init__(self, **kwargs):
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        FakeOpenAI.last_kwargs = kwargs
        yield NS(choices=[])  # some providers send an empty usage chunk
        for p in PIECES:
            yield NS(choices=[NS(delta=NS(content=p))])


@pytest.fixture
def fake_openai(monkeypatch):
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setenv("GROQ_API_KEY", "test")


def test_stream_accumulates_and_extracts(fake_openai):
    replies = list(stream_conversion("groq", "some-model", "console.log('hi')", std="c++17"))
    assert len(replies) == 3
    assert (
        extract_code(replies[-1]) == '#include <iostream>\nint main() { std::cout << "hi\\n"; }\n'
    )
    assert FakeOpenAI.last_kwargs["model"] == "some-model"
    assert FakeOpenAI.last_kwargs["stream"] is True


def test_stream_caps_reply_tokens(fake_openai):
    list(stream_conversion("groq", "m", "console.log(1)"))
    assert FakeOpenAI.last_kwargs["max_tokens"] == 8192


def test_stream_reports_finish_reason(fake_openai, monkeypatch):
    def create(**kwargs):
        yield NS(choices=[NS(delta=NS(content="```cpp\nint main(){}\n"), finish_reason=None)])
        yield NS(choices=[NS(delta=NS(content=None), finish_reason="length")])

    class CutOpenAI(FakeOpenAI):
        def __init__(self, **kwargs):
            self.chat = NS(completions=NS(create=create))

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=CutOpenAI))
    info = {}
    replies = list(stream_conversion("groq", "m", "console.log(1)", info=info))
    assert replies == ["```cpp\nint main(){}\n"]
    assert info == {"finish_reason": "length"}


def test_missing_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        next(stream_conversion("groq", "m", "x"))


def test_empty_input_rejected(fake_openai):
    with pytest.raises(ValueError):
        next(stream_conversion("groq", "m", "   "))
