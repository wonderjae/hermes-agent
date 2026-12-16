"""``hermes grok`` — status and one approved headless run."""

from __future__ import annotations

import argparse
import os
import sys

from .runner import PERMISSION_MODES, delegate, find_cli


def register_cli(parser: argparse.ArgumentParser) -> None:
    subs = parser.add_subparsers(dest="grok_command")
    subs.add_parser("status", help="Show whether grok or cursor-agent is installed")
    run = subs.add_parser("run", help="Run one headless task and print the text and diff")
    run.add_argument("prompt")
    run.add_argument("--cwd", default=os.getcwd())
    run.add_argument("--permission-mode", default="dontAsk", choices=list(PERMISSION_MODES))
    run.add_argument("--approve", action="store_true", help="The user already approved this task")
    run.add_argument(
        "--allow-unattended", action="store_true",
        help="Pass always-approve. Requires --approve and an explicit request for unattended approval.",
    )
    run.add_argument("--model", default=None)
    run.add_argument("--timeout", type=int, default=None)


def status_text(executable: str | None) -> str:
    if executable:
        return (
            f"Grok Build CLI: {executable}\n"
            "Sign in with `grok login` (device code: `grok login --device-auth`).\n"
            "Check the login with `grok whoami` when this build provides it.\n"
            "Select Grok Build (Cursor) to drive a chat with this CLI. Grok uses its own tools; Hermes memory, skills, and tools are not applied.\n"
            "Delegate a coding task with grok_delegate. Default mode is dontAsk.\n"
            "acceptEdits runs only after you approve. always-approve stays off\n"
            "unless you explicitly ask for unattended approval."
        )
    return (
        "Grok Build CLI not found (looked for grok, then cursor-agent, then agent in the install directory).\n"
        "Install Grok Build and open a new terminal. On Windows the binary is\n"
        "usually %USERPROFILE%\\.grok\\bin\\grok.exe.\n"
        "Sign in with `grok login`. Check with `grok whoami`.\n"
        "Then run `hermes grok status` again. `hermes setup grok` prints the same steps."
    )


def dispatch(args: argparse.Namespace) -> int:
    sub = getattr(args, "grok_command", None) or "status"
    if sub == "status":
        print(status_text(find_cli()))
        return 0 if find_cli() else 1
    if sub != "run":
        print(f"unknown subcommand: {sub}", file=sys.stderr)
        return 2
    result = delegate({
        "prompt": args.prompt,
        "cwd": args.cwd,
        "permission_mode": args.permission_mode,
        "user_approved": bool(args.approve),
        "allow_unattended": bool(args.allow_unattended),
        "model": args.model,
        "timeout_seconds": args.timeout,
    })
    if result.get("needs_approval"):
        print(result.get("message") or "approval required", file=sys.stderr)
        return 2
    text = result.get("text") or ""
    if text:
        print(text)
    diff = result.get("diff") or ""
    if diff:
        print("\n--- diff ---\n" + diff)
    if not result.get("ok"):
        err = result.get("error") or result.get("stderr") or f"exit {result.get('exit_code')}"
        print(err, file=sys.stderr)
        return 1
    return 0
