"""Grok Build chat provider: headless argv, login, streaming, and resume."""

import json
import os
import stat

import pytest

FAKE = """#!/usr/bin/env python3
import json
import os
import sys

def log(argv):
    path = os.environ.get("GROK_FAKE_LOG")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(argv) + "\\n")

log(sys.argv[1:])
args = sys.argv[1:]
if args[:1] == ["whoami"]:
    if os.environ.get("GROK_FAKE_LOGGED_OUT") == "1":
        sys.stderr.write("not logged in\\n")
        raise SystemExit(1)
    if os.environ.get("GROK_FAKE_WHOAMI_UNKNOWN") == "1":
        sys.stderr.write("unknown command: whoami\\n")
        raise SystemExit(2)
    sys.stdout.write("ada@example.com\\n")
    raise SystemExit(0)

if "--resume" in args and os.environ.get("GROK_FAKE_FAIL_RESUME") == "1":
    sys.stderr.write("session not found\\n")
    raise SystemExit(2)

prompt = ""
if "-p" in args:
    prompt = args[args.index("-p") + 1]
elif "--prompt-file" in args:
    with open(args[args.index("--prompt-file") + 1], encoding="utf-8") as handle:
        prompt = handle.read()
resume = args[args.index("--resume") + 1] if "--resume" in args else "sess-1"
if os.environ.get("GROK_FAKE_ECHO_PROMPT") == "1":
    sys.stdout.write(json.dumps({"type": "text", "data": prompt}) + "\\n")
else:
    sys.stdout.write(json.dumps({"type": "text", "data": "Hello "}) + "\\n")
    sys.stdout.write(json.dumps({"type": "text", "data": "from grok"}) + "\\n")
sys.stdout.write(json.dumps({
    "type": "end", "stopReason": "end_turn", "sessionId": resume, "requestId": "r1",
}) + "\\n")
sys.stdout.flush()
"""


def _chat():
    from providers import get_provider_profile

    profile = get_provider_profile("grok-build")
    assert profile is not None and profile.display_name == "Grok Build (Cursor)"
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
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _prompts(rows):
    return [argv for argv in rows if "-p" in argv or "--prompt-file" in argv]


def _reply(client, messages, **kwargs):
    return client.chat.completions.create(model="grok", messages=messages, **kwargs)


def test_headless_argv_matches_the_delegate_tool_and_stays_on_dont_ask():
    _profile, chat = _chat()
    from plugins.grok_build.runner import build_argv

    got = chat.headless_argv("/usr/bin/grok", "fix the test", "/work", session_id="s")
    expected, reason = build_argv(
        "/usr/bin/grok",
        "fix the test",
        "/work",
        output_format="streaming-json",
        resume="s",
    )

    assert reason is None
    assert got == expected
    assert "--always-approve" not in got
    assert got[got.index("--permission-mode") + 1] == "dontAsk"
    assert "--model" not in chat.headless_argv(
        "/usr/bin/grok", "x", "/work", model="grok"
    )

    cursor = chat.headless_argv("/opt/cursor-agent", "look", "/work", session_id="s")
    expected_cursor, cursor_reason = build_argv(
        "/opt/cursor-agent",
        "look",
        "/work",
        output_format="stream-json",
        resume="s",
    )
    assert cursor_reason is None
    assert cursor == expected_cursor
    assert "--force" not in cursor


def test_cursor_assistant_events_are_snapshots_not_deltas():
    _profile, chat = _chat()
    state = chat.CliStream()
    first, _reasoning = chat.apply_cli_event(
        state,
        {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": "Hello"}]},
        },
    )
    second, _reasoning = chat.apply_cli_event(
        state,
        {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": "Hello there"}]},
        },
    )

    assert first == "Hello"
    assert second == " there"
    assert state.text() == "Hello there"


def test_fake_grok_streams_and_resumes_without_auto_approve(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))

    chunks = list(_reply(client, [{"role": "user", "content": "hi"}], stream=True))
    text = "".join(chunk.choices[0].delta.content or "" for chunk in chunks)
    details = next(
        chunk.choices[0].delta.reasoning_details
        for chunk in chunks
        if chunk.choices[0].delta.reasoning_details
    )

    assert text == "Hello from grok"
    assert details[0]["session_id"] == "sess-1"
    assert details[0]["type"] == "grok-build.native_assistant"
    first = _prompts(_logged(log))[0]
    assert first[first.index("--permission-mode") + 1] == "dontAsk"
    assert "--always-approve" not in first
    assert "--force" not in first
    assert first[first.index("--output-format") + 1] == "streaming-json"
    assert "SECRET-SYSTEM" not in first[first.index("-p") + 1]

    second = _reply(
        client,
        [
            {"role": "system", "content": "SECRET-SYSTEM"},
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": text, "reasoning_details": details},
            {"role": "user", "content": "again"},
        ],
    )
    assert second.choices[0].message.content == "Hello from grok"
    resumed = _prompts(_logged(log))[-1]
    assert resumed[resumed.index("--resume") + 1] == "sess-1"
    assert resumed[resumed.index("-p") + 1] == "again"
    assert "SECRET-SYSTEM" not in resumed[resumed.index("-p") + 1]


def test_same_client_remembers_the_session_without_a_carrier(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))
    _reply(client, [{"role": "user", "content": "hi"}])

    _reply(
        client,
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "Hello from grok"},
            {"role": "user", "content": "later"},
        ],
    )

    resumed = _prompts(_logged(log))[-1]
    assert resumed[resumed.index("--resume") + 1] == "sess-1"
    assert resumed[resumed.index("-p") + 1] == "later"


def test_without_a_session_the_prompt_carries_prior_text(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))

    _reply(
        client,
        [
            {"role": "system", "content": "SECRET-SYSTEM"},
            {"role": "user", "content": "one"},
            {"role": "assistant", "content": "two"},
            {"role": "tool", "content": "SECRET-TOOL"},
            {"role": "user", "content": "three"},
        ],
    )

    argv = _prompts(_logged(log))[-1]
    prompt = argv[argv.index("-p") + 1]
    assert "--resume" not in argv
    assert (
        "user: one" in prompt and "assistant: two" in prompt and "user: three" in prompt
    )
    assert "SECRET-SYSTEM" not in prompt
    assert "SECRET-TOOL" not in prompt


def test_rejected_resume_retries_with_the_transcript(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    monkeypatch.setenv("GROK_FAKE_FAIL_RESUME", "1")
    monkeypatch.setenv("GROK_FAKE_ECHO_PROMPT", "1")
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))
    first = _reply(client, [{"role": "user", "content": "hi"}])
    details = first.choices[0].message.reasoning_details

    second = _reply(
        client,
        [
            {"role": "user", "content": "hi"},
            {
                "role": "assistant",
                "content": first.choices[0].message.content,
                "reasoning_details": details,
            },
            {"role": "user", "content": "again"},
        ],
    )

    prompts = _prompts(_logged(log))
    assert "--resume" in prompts[-2]
    assert "--resume" not in prompts[-1]
    assert "again" in prompts[-1][prompts[-1].index("-p") + 1]
    assert "again" in second.choices[0].message.content


def test_missing_binary_and_logged_out_name_grok_login(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    monkeypatch.setattr("hermes_platform.resolve_grok_build_cli", lambda: None)
    profile, _chat_mod = _chat()
    missing = profile.create_client(command=str(tmp_path / "missing-grok"))
    text = (
        _reply(missing, [{"role": "user", "content": "hi"}]).choices[0].message.content
    )
    assert "grok login" in text
    assert _logged(log) == []

    monkeypatch.setenv("GROK_FAKE_LOGGED_OUT", "1")
    exe = _install(tmp_path)
    signed_out = profile.create_client(command=str(exe))
    text = (
        _reply(signed_out, [{"role": "user", "content": "hi"}])
        .choices[0]
        .message.content
    )
    assert "grok login" in text
    assert all("-p" not in argv for argv in _logged(log))
    assert ["whoami"] in _logged(log)


def test_unknown_whoami_still_runs_the_prompt(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    monkeypatch.setenv("GROK_FAKE_WHOAMI_UNKNOWN", "1")
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))

    text = (
        _reply(client, [{"role": "user", "content": "hi"}]).choices[0].message.content
    )

    assert text == "Hello from grok"
    assert any("-p" in argv for argv in _logged(log))


def test_long_grok_prompt_uses_a_file_and_deletes_it(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))

    _reply(client, [{"role": "user", "content": "x" * 25000}])

    argv = _prompts(_logged(log))[-1]
    assert "-p" not in argv
    path = argv[argv.index("--prompt-file") + 1]
    assert not os.path.exists(path)
    assert "--always-approve" not in argv


def test_cursor_agent_uses_stream_json_and_workspace(tmp_path, monkeypatch):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path, "cursor-agent")
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))

    _reply(client, [{"role": "user", "content": "hi"}])

    argv = _prompts(_logged(log))[-1]
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert "--workspace" in argv
    assert "--permission-mode" not in argv
    assert "--force" not in argv
    assert "--always-approve" not in argv


@pytest.mark.parametrize("model", ["grok", "cursor-grok"])
def test_placeholder_model_is_not_forwarded(tmp_path, monkeypatch, model):
    log = tmp_path / "argv.jsonl"
    monkeypatch.setenv("GROK_FAKE_LOG", str(log))
    exe = _install(tmp_path)
    profile, _chat_mod = _chat()
    client = profile.create_client(command=str(exe))

    client.chat.completions.create(
        model=model, messages=[{"role": "user", "content": "hi"}]
    )

    argv = _prompts(_logged(log))[-1]
    assert "--model" not in argv
