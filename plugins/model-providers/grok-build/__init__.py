"""Grok Build (Cursor): a chat provider that drives the local ``grok`` CLI.

The CLI is not an HTTP model. Selecting this provider runs ``grok`` (or
``cursor-agent``, or ``agent`` inside a Grok/Cursor install directory) in
headless mode and returns its text. Grok uses its own tools, so Hermes
memory, skills, and tools are not applied to that chat.
"""

from __future__ import annotations

from typing import Any

from providers import ProviderProfile, register_provider

from .chat import PROVIDER_NOTE, GrokBuildClient, login_status

_INSTALL_HINT = (
    "Install Grok Build. On Windows the binary is usually "
    "%USERPROFILE%\\.grok\\bin\\grok.exe. Then run `grok login`."
)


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
        return ["grok"]

    def discover_models(self, **kwargs: Any) -> list[dict[str, str]]:
        return [{"id": "grok", "label": "grok", "note": PROVIDER_NOTE}]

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
        fallback_models=("grok",),
        static_models=("grok",),
        native_reasoning_details_type="grok-build.native_assistant",
        strict_client=True,
        default_aux_model="grok",
        picker_after="xai",
        catalog_aliases=True,
        account_card={"subtitle": PROVIDER_NOTE},
    )
)
