---
name: grok-build
description: Delegate coding tasks to the Grok Build CLI.
version: 1.0.0
author: Antonio (wonderjae), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Coding-Agent, Grok, Cursor, Automation]
    related_skills: [claude-code, codex]
---

# Grok Build Skill

Hands one coding task to the local Grok Build CLI and reads the text and git diff back. It does not replace the Hermes model, and it does not log in for you.

## When to Use

Use it when the user wants Grok Build (the `grok` binary, formerly `cursor-agent`) to edit a project, and a checkout path is known. Selecting the Grok Build (Cursor) provider drives the chat through the CLI instead; Grok uses its own tools, so Hermes memory, skills, and tools are not applied there. Skip the delegate tool for a chat that should stay inside Hermes tools.

## Prerequisites

- The `grok` binary, or the older `cursor-agent` binary, on PATH or under the user install directory (`~/.grok/bin` on macOS and Linux, `%USERPROFILE%\.grok\bin` on Windows).
- A login: `grok login`. A device without a browser can use `grok login --device-auth`.
- A check: `grok whoami`. Some builds do not implement that subcommand; `hermes grok status` still reports whether the binary was found.
- A project directory that already exists.

## How to Run

Prefer the `grok_delegate` tool. It returns the assistant text and the diff. The tool appears on the next session after Hermes loads plugins.

Until then, use `hermes grok status` and `hermes grok run` through the `terminal` tool. `python -m plugins.grok_build` is the same command when the checkout is on `PYTHONPATH`.

Default permission mode is dontAsk. That mode does not auto-approve. It denies anything the CLI would have prompted for, so a headless run does not hang and does not change files unless the CLI can do so without a prompt.

`acceptEdits` and `plan` require the user to agree first. Set `user_approved` only after that agreement. Do not set `allow_unattended` unless the user explicitly asked for always-approve. Never pass `bypassPermissions`.

## Quick Reference

| Call | What it does |
|---|---|
| `hermes grok status` | Prints the binary path, or how to install and sign in |
| `hermes setup grok` | Same facts, from the setup wizard |
| `grok_delegate` with `permission_mode` `dontAsk` | One headless task, no auto-approve |
| `grok_delegate` with `acceptEdits` and `user_approved` true | File edits after the user agreed |
| `hermes grok run --approve --cwd <dir> "..."` | The same gate from the shell |

`cursor-agent` does not take `--permission-mode`. The tool passes `--workspace` and the working directory instead. `--force` is added only when unattended approval was explicitly requested and approved.

## Procedure

1. Run `hermes grok status`. If the binary is missing, stop and tell the user to install it and run `grok login`.
2. Ask which directory to use. Pass that directory as `cwd`.
3. Default permission mode is dontAsk. Tell the user that file edits may be denied.
4. If the user wants edits applied, ask in the chat, then call again with `permission_mode` `acceptEdits` and `user_approved` true.
5. Show the returned text and the diff. Do not claim a change that the diff does not contain.

## Pitfalls

- dontAsk denies tool calls that would have prompted. A run can finish with `stop_reason` `cancelled` and an empty diff. That is the CLI refusing the prompt, not a Hermes bug.
- `acceptEdits` can still prompt for a shell command and then hang, because nothing is attached to answer. Prefer dontAsk unless the user agreed to edits.
- Passing always-approve together with dontAsk is a known denial on some Grok builds. The tool never combines them.
- `grok whoami` is not in every CLI reference. If the binary rejects it, use `hermes grok status` and `grok login`.
- The CLI is an agent with its own tools. It is not an OpenAI-compatible chat endpoint. `grok_delegate` does not replace the Hermes model. Selecting the Grok Build (Cursor) provider does drive that chat through the CLI, and Hermes memory, skills, and tools are not applied there.
- A plugin tool is absent until the next session. `hermes grok` works immediately.

## Verification

The tool result has `ok`, `text`, `stop_reason`, and `diff`. Quote `text` and show `diff` to the user. A non-zero exit or `stop_reason` of `cancelled` or `refusal` means the task did not finish; say so.
