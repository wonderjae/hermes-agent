"""Machine facts and resource resolution for every Hermes surface.

Host facts describe the machine running this interpreter; resolution has no side effects, except
the git resolver's bounded ``xcode-select -p`` (see ``hermes_platform/AGENTS.md``).
"""


def resolve_grok_build_cli() -> str | None:
    """Absolute path of ``grok``, else ``cursor-agent``, else ``agent`` in a Grok or Cursor install directory."""
    from hermes_platform.resolver.grok import resolve_grok_build_cli as _resolve

    return _resolve()


def resolve_usable_git() -> str | None:
    """Usable ``git`` on PATH, or None when it is missing or is the macOS CLT stub."""
    from hermes_platform.resolver.git import resolve_usable_git as _resolve

    return _resolve()
