"""Grok Build model catalog: ``grok models`` text, cache, ``--model``, and ``--effort``."""

import json
import stat

LISTING = """You are logged in with cursor.com.

Default model: grok-4.7

Available models:
  - default
  * grok-4.7 (default)
  - grok-4.6
  - composer-2.5
  - claude-opus-5-5
  - gpt-6.2-sol
  - gemini-4-neon
"""

FAKE = r'''#!/usr/bin/env python3
import json
import os
import sys

def log(argv):
    path = os.environ.get("GROK_FAKE_LOG")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(argv) + "\n")

log(sys.argv[1:])
args = sys.argv[1:]
if args[:1] == ["models"]:
    if os.environ.get("GROK_FAKE_MODELS_UNKNOWN") == "1":
        sys.stderr.write("unknown command: models\n")
        raise SystemExit(2)
    if os.environ.get("GROK_FAKE_MODELS_FAIL") == "1":
        sys.stderr.write("not logged in\n")
        raise SystemExit(1)
    sys.stdout.write(os.environ.get("GROK_FAKE_MODELS") or "")
    raise SystemExit(0)
if args[:1] == ["--list-models"]:
    sys.stdout.write("composer-2.5 (current)\ngpt-6.2-sol\n")
    raise SystemExit(0)
if args[:1] == ["whoami"]:
    sys.stdout.write("ada@example.com\n")
    raise SystemExit(0)
sys.stdout.write(json.dumps({"type": "text", "data": "ok"}) + "\n")
sys.stdout.write(json.dumps({"type": "end", "sessionId": "sess-1"}) + "\n")
'''


def _chat():
    from providers import get_provider_profile

    profile = get_provider_profile("grok-build")
    import importlib

    return profile, importlib.import_module("plugins.model_providers.grok_build.chat")


def _install(directory, name="grok"):
    path = directory / name
    path.write_text(FAKE, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


def _logged(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_parse_grok_models_marks_the_default_and_keeps_order():
    _profile, chat = _chat()
    catalog = chat.parse_models_listing(LISTING)

    assert catalog.ids == (
        "default",
        "grok-4.7",
        "grok-4.6",
        "composer-2.5",
        "claude-opus-5-5",
        "gpt-6.2-sol",
        "gemini-4-neon",
    )
    assert catalog.default_id == "grok-4.7"
    assert chat.parse_models_listing("no models here").ids == ()


def test_fake_grok_models_fill_the_picker_and_are_cached(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    monkeypatch.setenv("GROK_FAKE_MODELS", LISTING)
    exe = _install(tmp_path)
    monkeypatch.setattr("hermes_platform.resolve_grok_build_cli", lambda: str(exe))
    profile, chat = _chat()
    chat.clear_model_cache()

    assert profile.fetch_models() == [
        "default",
        "grok-4.7",
        "grok-4.6",
        "composer-2.5",
        "claude-opus-5-5",
        "gpt-6.2-sol",
        "gemini-4-neon",
    ]
    rows = {row["id"]: row["note"] for row in profile.discover_models()}
    assert rows["grok-4.7"] == "default"
    assert rows["default"] == "CLI default"
    assert rows["grok-4.6"] == ""
    assert [argv for argv in _logged(log) if argv[:1] == ["models"]] == [["models"]]

    monkeypatch.setenv("GROK_FAKE_MODELS_FAIL", "1")
    chat.clear_model_cache()
    assert profile.fetch_models(timeout=2) == ["default"]


def test_cursor_agent_uses_list_models_when_models_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("GROK_FAKE_MODELS_UNKNOWN", "1")
    exe = _install(tmp_path, "cursor-agent")
    _profile, chat = _chat()
    chat.clear_model_cache()

    ids, default_id = chat.cached_model_catalog(str(exe), timeout=2)

    assert ids == ("composer-2.5", "gpt-6.2-sol")
    assert default_id == "composer-2.5"


def test_non_default_model_and_effort_stay_off_auto_approve(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path)
    profile, chat = _chat()
    client = profile.create_client(command=str(exe))

    client.chat.completions.create(
        model="grok-4.6",
        messages=[{"role": "user", "content": "hi"}],
        reasoning_effort="high",
    )
    argv = _logged(log)[-1]
    assert argv[argv.index("--model") + 1] == "grok-4.6"
    assert argv[argv.index("--effort") + 1] == "high"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert "--always-approve" not in argv
    assert "--force" not in argv

    client.chat.completions.create(
        model="default",
        messages=[{"role": "user", "content": "hi"}],
    )
    plain = _logged(log)[-1]
    assert "--model" not in plain
    assert "--effort" not in plain

    cursor = chat.headless_argv(
        "/opt/cursor-agent", "look", "/work", model="gpt-6.2-sol", effort="high"
    )
    assert cursor[cursor.index("--model") + 1] == "gpt-6.2-sol"
    assert "--effort" not in cursor
    assert "--force" not in cursor
    assert "--always-approve" not in cursor
    assert profile.build_api_kwargs_extras(
        reasoning_config={"enabled": False}
    )[1] == {"reasoning_effort": "none"}
    assert profile.build_api_kwargs_extras(reasoning_config=None) == ({}, {})
