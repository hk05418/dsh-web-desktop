"""Tests for updater version parsing/comparison (pure logic, no network)."""
from __future__ import annotations

from dsh_desktop.updater import is_newer, parse_version


def test_parse_version_plain():
    assert parse_version("0.1.2") == (0, 1, 2)


def test_parse_version_v_prefix():
    assert parse_version("v0.1.2") == (0, 1, 2)
    assert parse_version("V1.0.0") == (1, 0, 0)


def test_parse_version_suffix_ignored():
    assert parse_version("0.1.2-beta") == (0, 1, 2)


def test_parse_version_unparseable():
    assert parse_version("") == ()
    assert parse_version("dev") == ()
    assert parse_version("abc.def") == ()


def test_is_newer_true():
    assert is_newer("v0.2.0", "0.1.0")
    assert is_newer("v0.1.1", "0.1.0")
    assert is_newer("v1.0.0", "0.9.9")


def test_is_newer_false_equal_or_older():
    assert not is_newer("v0.1.0", "0.1.0")
    assert not is_newer("v0.1.0", "0.2.0")
    assert not is_newer("v0.0.9", "0.1.0")


def test_is_newer_padding():
    # 0.2 vs 0.1.9 -> 0.2.0 > 0.1.9
    assert is_newer("v0.2", "0.1.9")
    # 0.1 vs 0.1.1 -> 0.1.0 < 0.1.1
    assert not is_newer("v0.1", "0.1.1")


def test_is_newer_unparseable_current_no_false_positive():
    # current is "dev" (unparseable) -> never claim an update is available
    assert not is_newer("v9.9.9", "dev")
    assert not is_newer("", "0.1.0")
