"""Approval gate and argv for the Grok Build delegate."""

import json
import subprocess

from plugins.grok_build.runner import build_argv, collect_diff, delegate, parse_cli_output


def test_default_argv_is_dont_ask_and_does_not_auto_approve():
    argv, reason = build_argv("/usr/bin/grok", "fix the test", "/work")

    assert reason is None
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert "--always-approve" not in argv
    assert "--force" not in argv
    assert "--no-auto-update" in argv


def test_accept_edits_without_approval_does_not_spawn(tmp_path):
    spawned = []

    def run(*_args, **_kwargs):
        spawned.append(True)
        raise AssertionError("spawned")

    result = delegate(
        {"prompt": "edit", "cwd": str(tmp_path), "permission_mode": "acceptEdits"},
        run=run,
        find=lambda: "/usr/bin/grok",
    )

    assert spawned == []
    assert result["needs_approval"] is True
    assert result["ok"] is False


def test_unattended_without_approval_does_not_add_always_approve():
    argv, reason = build_argv(
        "/usr/bin/grok", "ship it", "/work", allow_unattended=True, user_approved=False,
    )

    assert argv == []
    assert reason == "needs_approval"


def test_cursor_agent_uses_workspace_and_force_only_when_approved():
    quiet, _ = build_argv("/opt/cursor-agent", "look", "/work", user_approved=True)
    loud, reason = build_argv(
        "/opt/cursor-agent", "look", "/work",
        user_approved=True, allow_unattended=True,
    )

    assert reason is None
    assert "--workspace" in quiet
    assert "--permission-mode" not in quiet
    assert "--force" not in quiet
    assert "--force" in loud
    assert "--always-approve" not in loud


def test_grok_always_approve_requires_both_flags():
    argv, reason = build_argv(
        "grok.exe", "ship it", r"C:\work",
        user_approved=True, allow_unattended=True,
    )

    assert reason is None
    assert "--always-approve" in argv
    assert "--permission-mode" not in argv


def test_parse_json_object_stream_and_cursor_result():
    obj = parse_cli_output('{"text":"hello","stopReason":"end_turn","sessionId":"abc"}')
    stream = parse_cli_output(
        '{"type":"text","data":"he"}\n{"type":"text","data":"llo"}\n'
        '{"type":"end","stopReason":"end_turn","sessionId":"s"}\n'
    )
    cursor = parse_cli_output('{"result":"done","session_id":"c","subtype":"success"}')

    assert obj["text"] == "hello" and obj["session_id"] == "abc"
    assert stream["text"] == "hello" and stream["stop_reason"] == "end_turn"
    assert cursor["text"] == "done" and cursor["session_id"] == "c"


def test_collect_diff_uses_the_injected_git(tmp_path):
    def run(argv, **_kwargs):
        return subprocess.CompletedProcess(argv, 0, stdout=" M README\n", stderr="")

    text = collect_diff(str(tmp_path), git_exe="/usr/bin/git", run=run)

    assert "README" in text


def test_delegate_returns_text_and_does_not_mark_always_approve(tmp_path):
    def run(argv, **_kwargs):
        body = json.dumps({"text": "patched", "stopReason": "end_turn", "sessionId": "s1"})
        return subprocess.CompletedProcess(argv, 0, stdout=body, stderr="")

    result = delegate(
        {"prompt": "look", "cwd": str(tmp_path)},
        run=run,
        find=lambda: "/usr/bin/grok",
    )

    assert result["ok"] is True
    assert result["text"] == "patched"
    assert result["always_approve"] is False
    assert "--always-approve" not in result["executable"]
