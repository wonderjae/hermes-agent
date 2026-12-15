"""Setup copy and first-run order for Grok and your own keys."""

from hermes_cli.setup_grok import grok_setup_lines
from hermes_cli.setup_quick import first_run_power_rows


def test_setup_lines_keep_dont_ask_and_do_not_enable_always_approve():
    lines = "\n".join(grok_setup_lines("/usr/bin/grok"))

    assert "dontAsk" in lines
    assert "always-approve stays off" in lines
    assert "hermes grok status" in lines


def test_missing_binary_tells_the_user_how_to_sign_in():
    text = "\n".join(grok_setup_lines(None))

    assert "not found" in text
    assert "grok login" in text
    assert "grok whoami" in text


def test_own_key_is_offered_before_portal(monkeypatch):
    monkeypatch.setattr(
        "hermes_cli.welcome_trial.claim_blocker", lambda **_kwargs: "not on this machine",
    )

    keys = [key for key, _label in first_run_power_rows({})]

    assert "portal" in keys
    assert keys.index("own") < keys.index("portal")
    assert "free" not in keys
    assert any(label.startswith("Sign in to Nous Portal") for _key, label in first_run_power_rows({}))
