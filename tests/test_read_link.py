"""read_link 模块测试：HTML 提纯、截断与错误文案。"""

from __future__ import annotations

from urllib.error import URLError

from mcp_deep_researcher import read_link


class FakeResponse:
    """urlopen 返回的上下文管理器替身。"""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False


def test_extract_plain_text_ignores_script_style_and_head():
    html = (
        "<html><head><title>hidden-title</title></head><body>"
        "<script>alert('x')</script><style>.a{color:red}</style>"
        "<p>Hello</p><div>World</div></body></html>"
    )

    text = read_link.extract_plain_text(html)

    assert "hidden-title" not in text
    assert "alert" not in text
    assert "color:red" not in text
    assert "Hello" in text
    assert "World" in text


def test_extract_plain_text_is_pure_and_reusable():
    html = "<p>alpha</p><p>beta</p>"
    assert read_link.extract_plain_text(html) == read_link.extract_plain_text(html)


def test_read_link_truncates_to_max_chars(monkeypatch):
    body = "<p>" + ("x" * (read_link.MAX_CONTENT_CHARS + 100)) + "</p>"
    monkeypatch.setattr(read_link, "urlopen", lambda url: FakeResponse(body.encode("utf-8")))

    result = read_link.read_link("https://example.com")

    assert len(result) == read_link.MAX_CONTENT_CHARS


def test_read_link_returns_original_urlerror_message(monkeypatch):
    error = URLError("dns fail")

    def boom(url):
        raise error

    monkeypatch.setattr(read_link, "urlopen", boom)

    assert read_link.read_link("https://example.com") == f"Error reading URL: {error}"


def test_read_link_wraps_unexpected_error(monkeypatch):
    def boom(url):
        raise ValueError("bad payload")

    monkeypatch.setattr(read_link, "urlopen", boom)

    assert read_link.read_link("https://example.com") == "Unexpected error: bad payload"


def test_read_link_wraps_decode_error(monkeypatch):
    monkeypatch.setattr(read_link, "urlopen", lambda url: FakeResponse(b"\xff\xfe"))

    result = read_link.read_link("https://example.com")

    assert result.startswith("Unexpected error: ")
