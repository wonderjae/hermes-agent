---
sidebar_position: 40
title: "Grok Build (Cursor) provider"
description: "Drive a Hermes chat with the local grok CLI instead of a model API"
---

# Grok Build (Cursor) provider

Select **Grok Build (Cursor)** in `hermes model` or in the desktop model picker. That chat runs your installed, signed-in `grok` CLI in headless mode and shows its reply. It does not call a model API.

Grok uses its own tools. Hermes memory, skills, and tools are not applied to that chat.

The CLI is resolved as `grok`, then `cursor-agent`, then `agent` only inside a Grok or Cursor install directory. On Windows the binary is usually `%USERPROFILE%\.grok\bin\grok.exe`. If it is missing or not signed in, Hermes tells you to run `grok login` (a machine without a browser can use `grok login --device-auth`).

Approvals stay on. The chat passes `--permission-mode dontAsk` and does not pass `--always-approve`. A later turn resumes the CLI session when the CLI returned a session id; otherwise Hermes sends the earlier user and assistant text.

`hermes model` and the desktop model picker list the models from `grok models` (or, for `cursor-agent` / `agent`, from `models` and then `--list-models`). The CLI's default model is marked. A failed listing leaves a single `default` entry, which does not pass `--model`. Any other selection is passed as `--model <id>`. Hermes `agent.reasoning_effort` is passed as grok's `--effort` when it is set. `cursor-agent` has no documented effort flag, so that binary keeps its own default.

## Windows desktop build

This fork publishes an unsigned portable build of the desktop app on each push to `main` (and from the Actions tab via **Windows desktop release**). The release includes `Hermes-desktop-*-win-unpacked.zip` and a `.sha256` file for that zip. Download the latest zip from the GitHub Releases page, or run `scripts\windows\update-hermes.ps1`. That script fast-forwards the CLI git checkout when it is clean, then checks the zip's SHA-256 before it replaces `%LOCALAPPDATA%\hermes\hermes-agent\apps\desktop\release\win-unpacked`. An existing folder is renamed to `win-unpacked.bak-<timestamp>` first. A missing or mismatched checksum leaves the installed folder alone. The script does not delete Hermes config or data.
