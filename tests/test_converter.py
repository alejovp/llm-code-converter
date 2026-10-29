import pytest

from js2cpp.converter import build_messages, extract_code


def test_extracts_tagged_block():
    text = "Here you go:\n```cpp\nint main() {}\n```\nHope it helps."
    assert extract_code(text) == "int main() {}\n"


def test_prefers_cpp_block_over_untagged():
    text = "```\nnot this\n```\n```c++\nint main() { return 0; }\n```"
    assert extract_code(text) == "int main() { return 0; }\n"


def test_unterminated_fence_while_streaming():
    assert extract_code("```cpp\n#include <iostream>\nint ma") == "#include <iostream>\nint ma\n"


def test_only_opening_fence_yields_nothing():
    assert extract_code("```cpp") == ""


def test_strips_think_blocks_including_unclosed():
    assert extract_code("<think>hmm ```cpp bad```</think>```cpp\nok\n```") == "ok\n"
    assert extract_code("<think>still reasoning") == ""


def test_plain_reply_without_fence():
    assert extract_code("  int main() {}  ") == "int main() {}\n"


def test_build_messages():
    msgs = build_messages("console.log(1)", "c++17", "use int")
    assert msgs[0]["role"] == "system" and "C++17" in msgs[0]["content"]
    assert "console.log(1)" in msgs[1]["content"] and "use int" in msgs[1]["content"]
    with pytest.raises(ValueError):
        build_messages("x", "c++98")
