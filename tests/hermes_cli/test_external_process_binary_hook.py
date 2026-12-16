"""A provider may name its CLI when PATH lookup misses."""

import os

from hermes_cli.auth_external_process import external_process_command_and_path


def test_resolve_process_binary_is_used_when_path_lookup_misses(tmp_path, monkeypatch):
    exe = tmp_path / "grok"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setattr(
        "hermes_cli.auth_external_process.resolve_external_process_command",
        lambda _command: None,
    )

    class Profile:
        name = "example"
        process_command = "grok"
        process_command_env_vars = ()

        def resolve_process_binary(self):
            return str(exe)

    command, resolved = external_process_command_and_path(Profile())

    assert command == "grok"
    assert resolved == os.path.normpath(str(exe))


def test_a_failing_hook_does_not_raise(monkeypatch):
    monkeypatch.setattr(
        "hermes_cli.auth_external_process.resolve_external_process_command",
        lambda _command: None,
    )

    class Profile:
        name = "example"
        process_command = "grok"
        process_command_env_vars = ()

        def resolve_process_binary(self):
            raise RuntimeError("lookup failed")

    command, resolved = external_process_command_and_path(Profile())

    assert command == "grok"
    assert resolved is None
