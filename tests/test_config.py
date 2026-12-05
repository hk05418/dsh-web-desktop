"""Tests for config: is_valid_dsh_repo + Config.load robustness."""
from __future__ import annotations

import json

import pytest

import dsh_desktop.config as cfg
from dsh_desktop.config import Config, is_valid_dsh_repo


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(cfg, "CONFIG_PATH", p)
    return p


def test_is_valid_dsh_repo_missing_dir(tmp_path):
    assert not is_valid_dsh_repo(str(tmp_path / "nope"))


def test_is_valid_dsh_repo_dir_without_marker(tmp_path):
    assert not is_valid_dsh_repo(str(tmp_path))


def test_is_valid_dsh_repo_with_marker(tmp_path):
    (tmp_path / "apps" / "cli" / "src").mkdir(parents=True)
    (tmp_path / "apps" / "cli" / "src" / "bin.ts").write_text("x")
    assert is_valid_dsh_repo(str(tmp_path))


def test_load_missing_file_returns_defaults(config_path):
    c = Config.load()
    assert c.port == 0
    assert c.auto_start_server is True


def test_load_roundtrip(config_path):
    c = Config()
    c.port = 3080
    c.zoom = 1.5
    c.editor = "emacs"
    c.save()
    loaded = Config.load()
    assert loaded.port == 3080
    assert loaded.zoom == 1.5
    assert loaded.editor == "emacs"


def test_load_ignores_unknown_keys(config_path):
    config_path.write_text(json.dumps({"port": 1234, "bogus_key": "x"}), encoding="utf-8")
    c = Config.load()
    assert c.port == 1234
    assert not hasattr(c, "bogus_key")


def test_load_invalid_json_falls_back(config_path, capsys):
    config_path.write_text("{not valid json", encoding="utf-8")
    c = Config.load()
    assert c.port == 0  # defaults
    assert "[config]" in capsys.readouterr().out


def test_load_non_object_falls_back(config_path):
    config_path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    c = Config.load()
    assert c.port == 0


def test_load_wrong_type_falls_back(config_path, capsys):
    config_path.write_text(json.dumps({"port": "abc"}), encoding="utf-8")
    c = Config.load()
    assert c.port == 0  # fell back to default, not "abc"
    assert "port" in capsys.readouterr().out


def test_load_bool_not_accepted_as_int(config_path):
    config_path.write_text(json.dumps({"port": True}), encoding="utf-8")
    c = Config.load()
    assert c.port == 0  # bool is not a valid int here


def test_load_int_accepted_as_float(config_path):
    config_path.write_text(json.dumps({"zoom": 2}), encoding="utf-8")
    c = Config.load()
    assert c.zoom == 2.0
