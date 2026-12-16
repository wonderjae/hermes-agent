"""Grok Build (Cursor): a chat provider that drives the local ``grok`` CLI.

The CLI is not an HTTP model. Selecting this provider runs ``grok`` (or
``cursor-agent``, or ``agent`` inside a Grok/Cursor install directory) in
headless mode and returns its text. Grok uses its own tools, so Hermes
memory, skills, and tools are not applied to that chat.
"""

from __future__ import annotations

from typing import Any

from providers import ProviderProfile, register_provider

from .chat import (
    PROVIDER_NOTE,
    GrokBuildClient,
    cached_model_catalog,
    effort_from_config,
    login_status,
)

_SETUP_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")

_INSTALL_HINT = (
    "Install Grok Build. On Windows the binary is usually "
    "%USERPROFILE%\\.grok\\bin\\grok.exe. Then run `grok login`."
)


def _setup_efforts(_model: str) -> tuple[str, ...]:
    return _SETUP_EFFORTS


def _catalog(timeout: float) -> tuple[tuple[str, ...], str | None]:
    import hermes_platform

    executable = hermes_platform.resolve_grok_build_cli()
    if not executable:
        return ("default",), "default"
    return cached_model_catalog(executable, timeout=timeout)


def _model_row(model_id: str, default_id: str | None) -> dict[str, str]:
    if model_id == "default":
        note = "CLI default"
    elif default_id and model_id == default_id:
        note = "default"
    else:
        note = ""
    return {"id": model_id, "label": model_id, "note": note}


class GrokBuildProfile(ProviderProfile):
    """Local Grok Build CLI. ``grok`` as a model id means the CLI's own default model."""

    def resolve_process_binary(self) -> str | None:
        import hermes_platform

        return hermes_platform.resolve_grok_build_cli()

    def missing_command_hint(self) -> str:
        return _INSTALL_HINT

    def fetch_models(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 8.0,
    ) -> list[str]:
        del api_key, base_url
        return list(_catalog(timeout)[0])

    def discover_models(self, **kwargs: Any) -> list[dict[str, str]]:
        del kwargs
        ids, default_id = _catalog(20.0)
        return [_model_row(model_id, default_id) for model_id in ids]

    def build_api_kwargs_extras(
        self, *, reasoning_config: dict | None = None, **context: Any
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        del context
        level = effort_from_config(reasoning_config)
        if not level:
            return {}, {}
        return {}, {"reasoning_effort": level}

    def setup_status(self, **kwargs: Any) -> dict[str, Any]:
        return login_status()

    def create_client(self, **client_kwargs: Any) -> GrokBuildClient:
        command = client_kwargs.get("command")
        return GrokBuildClient(
            command=command if isinstance(command, str) and command else None
        )


register_provider(
    GrokBuildProfile(
        name="grok-build",
        aliases=("cursor-grok", "grok-cli", "grok-build-cli"),
        display_name="Grok Build (Cursor)",
        description=PROVIDER_NOTE,
        signup_url="https://docs.grok.com/build/cli",
        auth_type="external_process",
        api_mode="chat_completions",
        base_url="process://grok-build",
        process_command="grok",
        login_args=("login",),
        supports_streaming=True,
        supports_health_check=False,
        supports_model_listing=True,
        fallback_models=("default",),
        static_models=("default",),
        setup_reasoning_efforts=_setup_efforts,
        native_reasoning_details_type="grok-build.native_assistant",
        strict_client=True,
        default_aux_model="grok",
        picker_after="xai",
        catalog_aliases=True,
        account_card={"subtitle": PROVIDER_NOTE},
    )
)
