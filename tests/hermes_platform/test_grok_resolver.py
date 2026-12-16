"""``agent`` is a Grok/Cursor fallback only inside a known install directory."""

import stat

from hermes_platform.resolver.grok import resolve_grok_build_cli


def _exe(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


def test_path_agent_is_not_the_grok_cli(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    _exe(tmp_path / "bin" / "agent")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    assert resolve_grok_build_cli() is None


def test_agent_in_the_grok_install_dir_is_used(tmp_path, monkeypatch):
    home = tmp_path / "home"
    installed = _exe(home / ".grok" / "bin" / "agent")
    _exe(tmp_path / "bin" / "agent")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    assert resolve_grok_build_cli() == str(installed)


def test_grok_on_path_wins_over_a_known_dir_agent(tmp_path, monkeypatch):
    home = tmp_path / "home"
    _exe(home / ".grok" / "bin" / "agent")
    grok = _exe(tmp_path / "bin" / "grok")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    assert resolve_grok_build_cli() == str(grok)
