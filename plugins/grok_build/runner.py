"""Headless Grok Build invocation: argv, approval gate, JSON result, and git diff.

The CLI is an agent with its own tools. ``grok_delegate`` hands it one coding
task and reads the text plus the diff back. The Grok Build (Cursor) provider
is the separate path that drives a chat through this same CLI; that chat does
not apply Hermes memory, skills, or tools.
"""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any, Callable

PERMISSION_MODES = ("dontAsk", "acceptEdits", "plan")
_OUTPUT_FORMATS = frozenset({"plain", "json", "streaming-json", "stream-json"})
_GROK_NAMES = {"grok", "grok.exe"}
_TEXT_LIMIT = 80_000
_DIFF_LIMIT = 80_000
_DEFAULT_TIMEOUT_S = 600
_MIN_TIMEOUT_S = 30
_MAX_TIMEOUT_S = 1800

RunCommand = Callable[..., subprocess.CompletedProcess[str]]


def _binary_name(executable: str) -> str:
    return os.path.basename(executable).lower()


def _is_grok(executable: str) -> bool:
    return _binary_name(executable) in _GROK_NAMES


def find_cli() -> str | None:
    import hermes_platform

    return hermes_platform.resolve_grok_build_cli()


def check_cli() -> bool:
    return bool(find_cli())


def build_argv(
    executable: str,
    prompt: str,
    cwd: str,
    *,
    permission_mode: str = "dontAsk",
    user_approved: bool = False,
    allow_unattended: bool = False,
    model: str | None = None,
    resume: str | None = None,
    max_turns: int | None = None,
    output_format: str = "json",
) -> tuple[list[str], str | None]:
    """Argv for one headless run, or ``([], reason)`` when it must not start.

    ``dontAsk`` is the default: the CLI denies anything it would have prompted
    for, so a headless run cannot hang on a question and does not auto-approve.
    ``acceptEdits`` and ``plan`` edit or plan only after ``user_approved``.
    ``--always-approve`` / ``--force`` are added only when both
    ``user_approved`` and ``allow_unattended`` are set.
    """
    mode = permission_mode or "dontAsk"
    if mode not in PERMISSION_MODES:
        return [], f"unsupported permission_mode {mode!r}"
    if allow_unattended and not user_approved:
        return [], "needs_approval"
    if mode != "dontAsk" and not user_approved:
        return [], "needs_approval"

    grok = _is_grok(executable)
    fmt = output_format if output_format in _OUTPUT_FORMATS else "json"
    argv = [executable]
    if grok:
        argv.append("--no-auto-update")
    argv.extend(["-p", prompt, "--output-format", fmt])
    if grok:
        argv.extend(["--cwd", cwd])
        # dontAsk together with --always-approve is a known denial on Grok
        # 1.x ("User cancelled the execution"). Pass one or the other.
        if allow_unattended:
            argv.append("--always-approve")
        else:
            argv.extend(["--permission-mode", mode])
        if model:
            argv.extend(["--model", model])
        if resume:
            argv.extend(["--resume", resume])
        if max_turns:
            argv.extend(["--max-turns", str(int(max_turns))])
    else:
        argv.extend(["--workspace", cwd])
        if allow_unattended:
            argv.append("--force")
        if model:
            argv.extend(["--model", model])
        if resume:
            argv.extend(["--resume", resume])
    return argv, None


def parse_cli_output(stdout: str) -> dict[str, Any]:
    """One JSON object (``text`` / ``result``) or streaming-json NDJSON."""
    raw = (stdout or "").strip()
    if not raw:
        return {"text": "", "stop_reason": None, "session_id": None, "raw_kind": "empty"}
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        obj = None
    if isinstance(obj, dict):
        text = obj.get("text")
        if not isinstance(text, str):
            result = obj.get("result")
            text = result if isinstance(result, str) else ""
        return {
            "text": text,
            "stop_reason": obj.get("stopReason") or obj.get("subtype"),
            "session_id": obj.get("sessionId") or obj.get("session_id"),
            "request_id": obj.get("requestId"),
            "is_error": bool(obj.get("is_error")),
            "raw_kind": "json",
        }

    chunks: list[str] = []
    errors: list[str] = []
    end: dict[str, Any] = {}
    saw_event = False
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or "type" not in event:
            continue
        saw_event = True
        kind = event.get("type")
        if kind == "text" and isinstance(event.get("data"), str):
            chunks.append(event["data"])
        elif kind == "error" and isinstance(event.get("message"), str):
            errors.append(event["message"])
        elif kind == "end":
            end = event
    if saw_event:
        return {
            "text": "".join(chunks),
            "stop_reason": end.get("stopReason"),
            "session_id": end.get("sessionId"),
            "request_id": end.get("requestId"),
            "error": "\n".join(errors) or None,
            "raw_kind": "stream",
        }
    return {"text": raw, "stop_reason": None, "session_id": None, "raw_kind": "plain"}


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…[truncated]"


def collect_diff(cwd: str, *, git_exe: str | None = None, run: RunCommand | None = None) -> str:
    """``git status`` plus unstaged and staged diffs. Empty when git is missing."""
    if git_exe is None:
        import hermes_platform

        git_exe = hermes_platform.resolve_usable_git()
    if not git_exe:
        return ""
    runner = run or subprocess.run
    parts: list[str] = []
    for args in (["status", "--short"], ["diff", "--"], ["diff", "--cached", "--"]):
        try:
            proc = runner(
                [git_exe, "-C", cwd, *args],
                capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        out = (proc.stdout or "").strip()
        if out:
            parts.append(out)
    return _clip("\n".join(parts), _DIFF_LIMIT)


def _timeout(value: Any) -> int:
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        seconds = _DEFAULT_TIMEOUT_S
    return max(_MIN_TIMEOUT_S, min(seconds, _MAX_TIMEOUT_S))


def _approval_payload(executable: str, prompt: str, cwd: str, mode: str) -> dict[str, Any]:
    preview, _ = build_argv(
        executable, prompt, cwd, permission_mode=mode, user_approved=True, allow_unattended=False,
    )
    return {
        "ok": False,
        "needs_approval": True,
        "permission_mode": mode,
        "argv_preview": preview,
        "message": (
            "Ask the user before this run. dontAsk is the default and does not "
            "auto-approve. acceptEdits and plan require user_approved. "
            "Do not set allow_unattended unless the user explicitly asked for "
            "always-approve."
        ),
    }


def delegate(args: dict[str, Any] | None, *, run: RunCommand | None = None, find: Callable[[], str | None] | None = None) -> dict[str, Any]:
    """Run one headless task. Returns a JSON-ready dict; never raises for a CLI failure."""
    payload = args or {}
    prompt = payload.get("prompt")
    cwd = payload.get("cwd")
    if not isinstance(prompt, str) or not prompt.strip():
        return {"ok": False, "error": "prompt is required"}
    if not isinstance(cwd, str) or not cwd.strip():
        return {"ok": False, "error": "cwd is required"}
    cwd = os.path.abspath(os.path.expanduser(cwd))
    if not os.path.isdir(cwd):
        return {"ok": False, "error": f"cwd is not a directory: {cwd}"}

    locate = find or find_cli
    executable = locate()
    if not executable:
        return {
            "ok": False,
            "error": "Grok Build CLI not found. Install grok (or cursor-agent) and run `hermes grok status`.",
        }

    mode = payload.get("permission_mode") or "dontAsk"
    if not isinstance(mode, str):
        mode = "dontAsk"
    user_approved = bool(payload.get("user_approved"))
    allow_unattended = bool(payload.get("allow_unattended"))
    argv, reason = build_argv(
        executable, prompt, cwd,
        permission_mode=mode,
        user_approved=user_approved,
        allow_unattended=allow_unattended,
        model=payload.get("model") if isinstance(payload.get("model"), str) else None,
        resume=payload.get("resume") if isinstance(payload.get("resume"), str) else None,
        max_turns=payload.get("max_turns") if isinstance(payload.get("max_turns"), int) else None,
    )
    if reason == "needs_approval":
        return _approval_payload(executable, prompt, cwd, mode if mode in PERMISSION_MODES else "acceptEdits")
    if reason:
        return {"ok": False, "error": reason}

    runner = run or subprocess.run
    # The CLI reads the user's login from their home directory, so the child
    # keeps the user environment. Nothing secret is placed on argv.
    try:
        proc = runner(
            argv, cwd=cwd, capture_output=True, text=True, timeout=_timeout(payload.get("timeout_seconds")),
        )
    except subprocess.TimeoutExpired as exc:
        return {"ok": False, "error": "timed out", "stdout": _clip(exc.stdout or "", _TEXT_LIMIT) if isinstance(exc.stdout, str) else ""}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}

    parsed = parse_cli_output(proc.stdout or "")
    diff = collect_diff(cwd)
    ok = proc.returncode == 0 and not parsed.get("is_error") and parsed.get("stop_reason") not in {"cancelled", "refusal"}
    return {
        "ok": ok,
        "exit_code": proc.returncode,
        "executable": executable,
        "permission_mode": mode,
        "always_approve": "--always-approve" in argv or "--force" in argv,
        "text": _clip(parsed.get("text") or "", _TEXT_LIMIT),
        "stop_reason": parsed.get("stop_reason"),
        "session_id": parsed.get("session_id"),
        "diff": diff,
        "stderr": _clip((proc.stderr or "").strip(), 8_000),
    }


def delegate_json(args: dict[str, Any] | None, **_kwargs: Any) -> str:
    return json.dumps(delegate(args), ensure_ascii=False)


SCHEMA = {
    "name": "grok_delegate",
    "description": (
        "Delegate one coding task to the local Grok Build CLI (binary grok, or cursor-agent). "
        "Returns the assistant text and a git diff of cwd. Default permission_mode is dontAsk, "
        "which does not auto-approve. acceptEdits and plan require user_approved=true after the "
        "user agrees. allow_unattended passes always-approve only when the user explicitly asked "
        "for unattended approval and user_approved is true."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "The task to give the CLI."},
            "cwd": {"type": "string", "description": "Project directory the CLI should work in."},
            "permission_mode": {
                "type": "string",
                "enum": list(PERMISSION_MODES),
                "description": "dontAsk (default), acceptEdits, or plan. Not bypassPermissions.",
            },
            "user_approved": {
                "type": "boolean",
                "description": "True only after the user approved this task. Required for acceptEdits and plan.",
            },
            "allow_unattended": {
                "type": "boolean",
                "description": "Pass always-approve. Only when the user explicitly asked and user_approved is true.",
            },
            "model": {"type": "string", "description": "Optional model id."},
            "resume": {"type": "string", "description": "Optional Grok session id to resume."},
            "max_turns": {"type": "integer", "description": "Optional turn cap (grok only)."},
            "timeout_seconds": {"type": "integer", "description": "Wall clock cap, 30 to 1800. Default 600."},
        },
        "required": ["prompt", "cwd"],
    },
}
