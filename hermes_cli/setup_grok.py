"""``hermes setup grok`` — show whether the Grok Build CLI is installed.

The delegate tool lives in the grok_build plugin. This section only reports
the binary and how to approve a run. It does not log in and does not enable
always-approve.
"""

from __future__ import annotations


def grok_setup_lines(executable: str | None) -> list[str]:
    """Lines the setup section prints. ``executable`` is the resolved binary, or None."""
    if executable:
        found = [f"Found {executable}"]
    else:
        found = [
            "Grok Build CLI not found (looked for grok, then cursor-agent, then agent in the install directory).",
            "Install it and open a new terminal.",
            "Windows: the binary is usually %USERPROFILE%\\.grok\\bin\\grok.exe.",
            "Sign in with: grok login",
            "Check with: grok whoami",
        ]
    return found + [
        "Selecting Grok Build (Cursor) in the model list drives the chat with this CLI.",
        "Grok uses its own tools; Hermes memory, skills, and tools are not applied.",
        "Use the grok_delegate tool (skill grok-build) to hand it a coding task.",
        "Default permission mode is dontAsk, which does not auto-approve.",
        "acceptEdits runs only after you approve that task.",
        "always-approve stays off unless you explicitly ask for unattended approval.",
        "Commands: hermes grok status",
        "          hermes grok run --cwd <project> \"task\"   (add --approve after you agree)",
    ]


def setup_grok(_config: dict) -> None:
    from hermes_cli.setup import _info, print_header, print_success, print_warning
    import hermes_platform

    print_header("Grok Build", gap=True)
    executable = hermes_platform.resolve_grok_build_cli()
    lines = grok_setup_lines(executable)
    if executable:
        print_success(lines[0])
        _info(*lines[1:])
    else:
        print_warning(lines[0])
        _info(*lines[1:])
