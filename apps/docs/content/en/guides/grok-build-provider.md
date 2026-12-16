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

The model id `grok` means the CLI's own default model.

## Windows desktop build

This fork publishes an unsigned portable build of the desktop app on each push to `main` (and from the Actions tab via **Windows desktop release**). Download the latest `Hermes-desktop-*-win-unpacked.zip` from the GitHub Releases page, or run `scripts\windows\update-hermes.ps1`. That script fast-forwards the CLI git checkout when it is clean, then downloads the latest zip into `%LOCALAPPDATA%\hermes\hermes-agent\apps\desktop\release\win-unpacked`. An existing folder is renamed to `win-unpacked.bak-<timestamp>` first. The script does not delete Hermes config or data.
