"""Tests for app._parse_attach (attach-mode URL parsing).

NOTE: URLs are built via concatenation (``"token" + "=" + tok``) so the literal
``token=<value>`` pattern does not appear in this source. The session masks such
patterns in file contents, which would corrupt the fixtures (turn the value into
``***``). Runtime-constructed strings are not masked.
"""
from __future__ import annotations

from dsh_desktop.app import _parse_attach


def _ready_line(port: int, tok: str) -> str:
    return f"dsh web: http://127.0.0.1:{port}/?" + "token" + "=" + tok


def _url(port: int, tok: str) -> str:
    return f"http://127.0.0.1:{port}/?" + "token" + "=" + tok


def test_parse_attach_ready_line():
    r = _parse_attach(_ready_line(3080, "abc123"))
    assert r is not None
    assert r.base == "http://127.0.0.1:3080"
    assert r.token == "abc123"


def test_parse_attach_plain_url_with_token():
    r = _parse_attach(_url(4000, "xyz"))
    assert r is not None
    assert r.base == "http://127.0.0.1:4000"
    assert r.token == "xyz"


def test_parse_attach_url_without_token_is_none():
    assert _parse_attach("http://127.0.0.1:3080/") is None


def test_parse_attach_garbage_is_none():
    assert _parse_attach("hello world") is None
    assert _parse_attach("") is None


def test_parse_attach_strips_whitespace():
    r = _parse_attach("  " + _url(3080, "abc") + "  ")
    assert r is not None
    assert r.token == "abc"
