"""Grok Build (Cursor) is a listed external-process provider on the accounts tab."""

from hermes_cli.auth import get_external_process_provider_status
from hermes_cli.models import list_available_providers
from hermes_cli.provider_catalog import provider_catalog
from providers import get_provider_profile


def test_cli_and_catalog_list_grok_build_with_the_tools_note(monkeypatch):
    monkeypatch.setattr("hermes_platform.resolve_grok_build_cli", lambda: None)
    rows = list_available_providers()
    row = next(item for item in rows if item["id"] == "grok-build")
    descriptor = next(item for item in provider_catalog() if item.slug == "grok-build")
    profile = get_provider_profile("grok-build")

    assert row["label"] == "Grok Build (Cursor)"
    assert "cursor-grok" in row["aliases"]
    assert descriptor.auth_type == "external_process"
    assert descriptor.tab == "accounts"
    assert "own tools" in descriptor.description
    assert profile.fetch_models() == ["default"]
    assert profile.discover_models() == [
        {"id": "default", "label": "default", "note": "CLI default"}
    ]
    assert profile.account_card["subtitle"] == descriptor.description
    assert profile.setup_reasoning_efforts("grok-4.7") == (
        "none",
        "minimal",
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    )


def test_install_directory_binary_counts_as_configured(monkeypatch, tmp_path):
    exe = tmp_path / "grok"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setattr(
        "hermes_cli.auth_external_process.resolve_external_process_command",
        lambda _command: None,
    )
    monkeypatch.setattr("hermes_platform.resolve_grok_build_cli", lambda: str(exe))

    status = get_external_process_provider_status("grok-build")

    assert status["configured"] is True
    assert status["resolved_command"] == str(exe)


def test_accounts_card_uses_the_existing_subtitle_slot():
    from fastapi.testclient import TestClient

    from hermes_cli.web_server import _SESSION_TOKEN, app

    client = TestClient(app)
    payload = client.get(
        "/api/providers/oauth",
        headers={"X-Hermes-Session-Token": _SESSION_TOKEN},
    ).json()
    row = next(item for item in payload["providers"] if item["id"] == "grok-build")

    assert row["name"] == "Grok Build (Cursor)"
    assert "own tools" in row["subtitle"]
    blob = f"{row.get('cli_missing') or ''} {row.get('cli_login') or ''}"
    assert "grok" in blob.lower()
