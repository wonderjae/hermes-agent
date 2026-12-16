"""OpenAI-shaped client that drives the local Grok Build CLI in headless mode.

The CLI keeps its own tools. This client returns the assistant text and a
session id; it does not forward Hermes tools, memory, or skills.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Generator, Iterator
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, cast

PROVIDER_NOTE = (
    "Grok uses its own tools; Hermes memory, skills, and tools are not applied."
)
CARRIER = "grok-build.native_assistant"
NOT_INSTALLED = (
    "Grok Build CLI not found (looked for grok, then cursor-agent, then agent "
    "in the Grok or Cursor install directory). On Windows the binary is usually "
    "%USERPROFILE%\\.grok\\bin\\grok.exe. Sign in with `grok login`."
)
NOT_LOGGED_IN = (
    "Grok Build is installed but not signed in. Run `grok login` "
    "(device code: `grok login --device-auth`), then check with `grok whoami`."
)
# ``grok`` and the provider aliases mean "the CLI's own default". The literal
# ``default`` row from ``grok models`` means the same thing.
_CLI_DEFAULT_MODELS = frozenset(
    {"default", "grok", "cursor-grok", "grok-cli", "grok-build-cli"}
)
_GROK_NAMES = {"grok", "grok.exe"}
_EFFORTS = frozenset(
    {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
)
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+-]*$")
_DEFAULT_LINE = re.compile(r"^Default model:\s*(\S+)\s*$", re.IGNORECASE)
_BULLET = re.compile(
    r"^\s*([-*])\s+(\S+)(?:\s+\((default|current)\))?\s*$"
)
_PLAIN_ID = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9._:+-]*)(?:\s+\((default|current)\))?\s*$"
)
_MODEL_CACHE_TTL = 60.0
_MODEL_CACHE: dict[tuple[str, int], tuple[float, tuple[str, ...], str | None]] = {}
_OUT_PHRASES = (
    "not logged in",
    "not signed in",
    "not authenticated",
    "please log in",
    "please login",
    "authentication required",
    "no credentials",
)
_UNKNOWN_COMMAND = (
    "unknown command",
    "unknown subcommand",
    "unrecognized command",
    "unexpected argument",
    "no such command",
)
_SESSION_GONE = (
    "session not found",
    "no such session",
    "unknown session",
    "could not resume",
    "resume failed",
)
_PROMPT_FILE_AT = 24_000
_TEXT_LIMIT = 80_000
_DEFAULT_TIMEOUT_S = 900.0
_WHOAMI_TIMEOUT_S = 5.0


def headless_argv(
    executable: str,
    prompt: str,
    cwd: str,
    *,
    model: str | None = None,
    session_id: str | None = None,
    effort: str | None = None,
) -> list[str]:
    """Argv for one chat turn. Approvals stay on: ``dontAsk``, never ``--always-approve``."""
    grok = _is_grok(executable)
    fmt = "streaming-json" if grok else "stream-json"
    argv = [executable]
    if grok:
        argv.append("--no-auto-update")
    argv.extend(["-p", prompt, "--output-format", fmt])
    if grok:
        argv.extend(["--cwd", cwd, "--permission-mode", "dontAsk"])
    else:
        argv.extend(["--workspace", cwd])
    chosen = (model or "").strip()
    if chosen and chosen not in _CLI_DEFAULT_MODELS:
        argv.extend(["--model", chosen])
    # ``--effort`` is grok's flag (alias of ``--reasoning-effort``). cursor-agent
    # has no documented equivalent, so a Cursor binary keeps its own default.
    level = (effort or "").strip().lower()
    if grok and level in _EFFORTS:
        argv.extend(["--effort", level])
    if session_id:
        argv.extend(["--resume", session_id])
    return argv


def _is_grok(executable: str) -> bool:
    return os.path.basename(executable).lower() in _GROK_NAMES


@dataclass(frozen=True)
class ModelCatalog:
    ids: tuple[str, ...]
    default_id: str | None


def parse_models_listing(text: str) -> ModelCatalog:
    """Parse ``grok models`` text. A one-id-per-line list is the cursor-agent fallback."""
    ids: list[str] = []
    seen: set[str] = set()
    named: str | None = None
    starred: str | None = None
    for raw in text.splitlines():
        header = _DEFAULT_LINE.match(raw.strip())
        if header and _MODEL_ID.match(header.group(1)):
            named = header.group(1)
            continue
        bullet = _BULLET.match(raw)
        if bullet is None:
            continue
        model_id, mark = bullet.group(2), bullet.group(3)
        if not _remember(ids, seen, model_id):
            continue
        if bullet.group(1) == "*" or mark:
            starred = model_id
    if ids:
        return ModelCatalog(tuple(ids), named or starred)
    for raw in text.splitlines():
        plain = _PLAIN_ID.match(raw.strip())
        if plain is None:
            continue
        model_id, mark = plain.group(1), plain.group(2)
        if not _remember(ids, seen, model_id):
            continue
        if mark:
            starred = model_id
    return ModelCatalog(tuple(ids), starred)


def _remember(ids: list[str], seen: set[str], model_id: str) -> bool:
    if not _MODEL_ID.match(model_id) or model_id in seen:
        return False
    seen.add(model_id)
    ids.append(model_id)
    return True


def clear_model_cache() -> None:
    _MODEL_CACHE.clear()


def cached_model_catalog(
    executable: str, *, timeout: float, now: float | None = None
) -> tuple[tuple[str, ...], str | None]:
    """Ids from the CLI, cached for a minute. A failed command is ``('default',)``."""
    key = _cache_key(executable)
    clock = time.monotonic() if now is None else now
    hit = _MODEL_CACHE.get(key)
    if hit is not None and clock - hit[0] < _MODEL_CACHE_TTL:
        return hit[1], hit[2]
    catalog = _models_from_cli(executable, timeout)
    if catalog is None or not catalog.ids:
        stored = (("default",), "default")
    else:
        stored = (catalog.ids, catalog.default_id or "default")
    _MODEL_CACHE[key] = (clock, stored[0], stored[1])
    return stored


def _cache_key(executable: str) -> tuple[str, int]:
    path = os.path.normcase(os.path.normpath(executable))
    try:
        stamp = os.stat(executable).st_mtime_ns
    except OSError:
        stamp = 0
    return path, stamp


def _models_from_cli(executable: str, timeout: float) -> ModelCatalog | None:
    # grok: ``grok models``. cursor-agent/agent: ``models``, then ``--list-models``.
    attempts = (("models",),) if _is_grok(executable) else (("models",), ("--list-models",))
    for args in attempts:
        catalog = _one_listing(executable, args, timeout)
        if catalog is None:
            return None
        if catalog.ids:
            return catalog
    return None


def _one_listing(
    executable: str, args: tuple[str, ...], timeout: float
) -> ModelCatalog | None:
    """Parsed stdout, an empty catalog when this flag is unknown, or None on failure."""
    try:
        proc = subprocess.run(  # ty: ignore[no-matching-overload]
            [executable, *args],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            **_windows_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    catalog = parse_models_listing(proc.stdout or "")
    if catalog.ids:
        return catalog
    blob = f"{proc.stdout}\n{proc.stderr}".lower()
    if any(phrase in blob for phrase in _UNKNOWN_COMMAND):
        return ModelCatalog((), None)
    return None


def effort_from_config(reasoning_config: Any) -> str | None:
    """Hermes ``agent.reasoning_effort`` as a grok ``--effort`` level, or None to omit it."""
    if not isinstance(reasoning_config, dict):
        return None
    if reasoning_config.get("enabled") is False:
        return "none"
    level = str(reasoning_config.get("effort") or "").strip().lower()
    return level if level in _EFFORTS else None


def _effort_kw(kwargs: dict[str, Any]) -> str | None:
    direct = kwargs.get("reasoning_effort")
    if isinstance(direct, str) and direct.strip():
        return effort_from_config({"enabled": True, "effort": direct})
    extra = kwargs.get("extra_body")
    reasoning = extra.get("reasoning") if isinstance(extra, dict) else None
    return effort_from_config(reasoning)


def probe_login(
    executable: str, *, timeout: float = _WHOAMI_TIMEOUT_S
) -> dict[str, str]:
    """``grok whoami``. ``unknown`` means this build has no such command — do not block the chat."""
    try:
        # creationflags exists only on Windows. A shared **kwargs call is what both
        # platforms run; the stubs have no overload that includes it.
        proc = subprocess.run(  # ty: ignore[no-matching-overload]
            [executable, "whoami"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            **_windows_kwargs(),
        )
    except subprocess.TimeoutExpired:
        return {"state": "unknown", "detail": "grok whoami timed out"}
    except OSError as exc:
        return {"state": "unknown", "detail": str(exc)}
    blob = f"{proc.stdout}\n{proc.stderr}".lower()
    if any(phrase in blob for phrase in _UNKNOWN_COMMAND):
        return {"state": "unknown", "detail": "grok whoami is not on this CLI"}
    if any(phrase in blob for phrase in _OUT_PHRASES):
        return {"state": "out", "detail": NOT_LOGGED_IN}
    identity = proc.stdout.strip().splitlines()
    if proc.returncode == 0 and identity:
        return {"state": "in", "detail": identity[0][:200]}
    return {"state": "unknown", "detail": "grok whoami did not confirm a login"}


def login_status() -> dict[str, Any]:
    """``setup_status`` payload. A missing ``whoami`` does not count as logged out."""
    import hermes_platform

    executable = hermes_platform.resolve_grok_build_cli()
    login = [executable or "grok", "login"]
    if not executable:
        return {
            "available": False,
            "logged_in": False,
            "plan": "",
            "detail": NOT_INSTALLED,
            "login_command": ["grok", "login"],
        }
    probe = probe_login(executable)
    if probe["state"] == "out":
        return {
            "available": True,
            "logged_in": False,
            "plan": "",
            "detail": NOT_LOGGED_IN,
            "login_command": login,
        }
    plan = "" if probe["state"] == "in" else "login not confirmed"
    return {
        "available": True,
        "logged_in": True,
        "plan": plan,
        "detail": probe["detail"],
        "login_command": login,
    }


@dataclass
class CliStream:
    deltas: list[str] = field(default_factory=list)
    snapshot: str = ""
    result_text: str = ""
    session_id: str | None = None
    error: str | None = None
    saw_text: bool = False

    def text(self) -> str:
        streamed = "".join(self.deltas)
        if streamed.strip():
            return streamed
        if self.snapshot.strip():
            return self.snapshot
        return self.result_text


def apply_cli_event(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    """Apply one CLI event. Return ``(assistant delta, reasoning delta)``."""
    kind = event.get("type")
    handler = _EVENT_HANDLERS.get(kind) if isinstance(kind, str) else None
    if handler is None:
        return _on_untagged(state, event)
    return handler(state, event)


def _on_text(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    data = event.get("data")
    if not isinstance(data, str) or not data:
        return "", ""
    state.saw_text = True
    state.deltas.append(data)
    return data, ""


def _on_thought(_state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    data = event.get("data")
    if isinstance(data, str) and data:
        return "", data
    return "", ""


def _on_error(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    message = event.get("message")
    if isinstance(message, str) and message.strip():
        state.error = message.strip()
    return "", ""


def _on_end(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    _take_session(state, event)
    return "", ""


def _on_result(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    _take_session(state, event)
    text = event.get("result")
    if isinstance(text, str):
        state.result_text = text
    return "", ""


def _on_assistant(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    """Cursor ``assistant`` events are snapshots. Emit only the new suffix."""
    _take_session(state, event)
    full = _assistant_text(event)
    if not full or state.saw_text:
        if full:
            state.snapshot = full
        return "", ""
    extra = full[len(state.snapshot) :] if full.startswith(state.snapshot) else ""
    state.snapshot = full
    if not extra:
        return "", ""
    state.deltas.append(extra)
    return extra, ""


def _on_untagged(state: CliStream, event: dict[str, Any]) -> tuple[str, str]:
    _take_session(state, event)
    text = event.get("text")
    if not isinstance(text, str):
        result = event.get("result")
        text = result if isinstance(result, str) else ""
    if text and not state.deltas:
        state.result_text = text
    return "", ""


_EVENT_HANDLERS = {
    "text": _on_text,
    "thought": _on_thought,
    "error": _on_error,
    "end": _on_end,
    "result": _on_result,
    "assistant": _on_assistant,
}


class GrokBuildClient:
    """One Hermes conversation's handle on the ``grok`` (or Cursor) CLI."""

    HERMES_SKIP_TRANSPORT_WRAP = True
    HERMES_SKIP_ASYNC_WRAP = True

    def __init__(self, command: str | None = None) -> None:
        self._command = command
        self._sessions: dict[str, str] = {}
        self._procs: set[subprocess.Popen[str]] = set()
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._closed = False
        self.base_url = "process://grok-build"
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def cancel(self) -> None:
        """Stop the live CLI. The next turn may use this client again."""
        self._cancel.set()
        self._kill_all()

    def close(self) -> None:
        self._closed = True
        self.cancel()

    def _create(self, **kwargs: Any) -> Any:
        model = str(kwargs.get("model") or "grok")
        raw_messages = kwargs.get("messages")
        messages: list[dict[str, Any]] = (
            cast(list[dict[str, Any]], raw_messages)
            if isinstance(raw_messages, list)
            else []
        )
        if self._closed:
            return self._deliver(
                "This Grok Build session is closed.",
                model=model,
                stream=bool(kwargs.get("stream")),
            )
        blocked = self._preflight()
        if blocked:
            return self._deliver(
                blocked, model=model, stream=bool(kwargs.get("stream"))
            )
        session_id = self._session_for(messages)
        prompt, transcript = _prompts(messages, session_id)
        if not prompt.strip():
            return self._deliver(
                "Nothing to send to Grok Build.",
                model=model,
                stream=bool(kwargs.get("stream")),
            )
        self._cancel.clear()
        generated = self._stream_reply(
            messages,
            prompt,
            transcript,
            session_id=session_id,
            model=model,
            timeout=_timeout_of(kwargs.get("timeout")),
            effort=_effort_kw(kwargs),
            allow_retry=True,
        )
        if kwargs.get("stream"):
            return generated
        return _collapse(list(generated), model=model)

    def _deliver(self, text: str, *, model: str, stream: bool) -> Any:
        if stream:
            return iter((_chunk(text, model=model, finish="stop"),))
        return _completion(text, model=model, session_id=None)

    def _preflight(self) -> str | None:
        executable = self._resolve()
        if not executable:
            return NOT_INSTALLED
        self._executable = executable
        if probe_login(executable)["state"] == "out":
            return NOT_LOGGED_IN
        return None

    def _resolve(self) -> str | None:
        command = self._command
        if isinstance(command, str) and command and os.path.isfile(command):
            return os.path.normpath(command)
        import hermes_platform

        return hermes_platform.resolve_grok_build_cli()

    def _session_for(self, messages: list[dict[str, Any]]) -> str | None:
        carried = _session_from_messages(messages)
        if carried:
            return carried
        return self._sessions.get(_prior_key(messages))

    def _remember(
        self, messages: list[dict[str, Any]], text: str, session_id: str | None
    ) -> None:
        if session_id and text.strip():
            self._sessions[_store_key(messages, text)] = session_id

    def _stream_reply(
        self,
        messages: list[dict[str, Any]],
        prompt: str,
        transcript: str,
        *,
        session_id: str | None,
        model: str,
        timeout: float,
        effort: str | None,
        allow_retry: bool,
    ) -> Iterator[Any]:
        emitted = False
        final = ""
        error = None
        found = None
        events = self._events(
            prompt,
            session_id=session_id,
            model=model,
            timeout=timeout,
            effort=effort,
        )
        try:
            for kind, payload in events:
                if kind == "content" and payload:
                    emitted = True
                    final += payload
                    yield _chunk(payload, model=model)
                elif kind == "reasoning" and payload:
                    yield _chunk("", model=model, reasoning=payload)
                elif kind == "done":
                    found, error, leftover = payload
                    if not emitted and leftover.strip():
                        final = leftover
                    break
        finally:
            events.close()
        if (
            allow_retry
            and session_id
            and not emitted
            and error
            and _session_gone(error)
        ):
            yield from self._stream_reply(
                messages,
                transcript,
                transcript,
                session_id=None,
                model=model,
                timeout=timeout,
                effort=effort,
                allow_retry=False,
            )
            return
        if not emitted:
            final = final.strip() or _failure_text(error)
            yield _chunk(final, model=model)
        elif not final.strip() and error:
            final = _failure_text(error)
            yield _chunk(final, model=model)
        session = found if found and not error else None
        self._remember(messages, final, session)
        yield _chunk("", model=model, finish="stop", details=_carrier(session))

    def _events(
        self,
        prompt: str,
        *,
        session_id: str | None,
        model: str,
        timeout: float,
        effort: str | None,
    ) -> Generator[tuple[str, Any], None, None]:
        executable = self._executable
        sent = prompt
        if (
            os.path.basename(executable).lower() not in _GROK_NAMES
            and len(sent) > _TEXT_LIMIT
        ):
            sent = sent[-_TEXT_LIMIT:]
        argv = headless_argv(
            executable,
            sent,
            _workspace(),
            model=model,
            session_id=session_id,
            effort=effort,
        )
        prompt_file = _swap_prompt_file(argv, prompt, executable)
        proc = self._spawn(argv)
        state = CliStream()
        lines: queue.Queue[str | None] = queue.Queue()
        stderr: list[str] = []
        from agent.memory_provider import spawn_context_thread

        spawn_context_thread(
            _read_stdout, name="grok-build-read", args=(proc.stdout, lines)
        ).start()
        err_thread = spawn_context_thread(
            _read_stderr, name="grok-build-err", args=(proc.stderr, stderr)
        )
        err_thread.start()
        deadline = time.monotonic() + timeout
        try:
            yield from _read_turn(self, proc, lines, state, deadline)
            err_thread.join(timeout=2)
            code = _wait(proc)
            error = _turn_error(state, code, "".join(stderr))
            yield ("done", (state.session_id, error, state.text()))
        finally:
            if proc.poll() is None:
                proc.kill()
            self._forget(proc)
            if prompt_file:
                try:
                    os.unlink(prompt_file)
                except OSError:
                    pass

    def _spawn(self, argv: list[str]) -> subprocess.Popen[str]:
        # Same Windows-only creationflags limitation as probe_login.
        proc = cast(
            subprocess.Popen[str],
            subprocess.Popen(  # ty: ignore[no-matching-overload]
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                cwd=_workspace(),
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **_windows_kwargs(),
            ),
        )
        with self._lock:
            self._procs.add(proc)
        return proc

    def _forget(self, proc: subprocess.Popen[str]) -> None:
        with self._lock:
            self._procs.discard(proc)

    def _kill_all(self) -> None:
        with self._lock:
            procs = list(self._procs)
        for proc in procs:
            if proc.poll() is None:
                proc.kill()


def _read_turn(
    client: GrokBuildClient,
    proc: subprocess.Popen[str],
    lines: queue.Queue[str | None],
    state: CliStream,
    deadline: float,
) -> Iterator[tuple[str, Any]]:
    while True:
        if client._cancel.is_set():
            if proc.poll() is None:
                proc.kill()
            state.error = state.error or "cancelled"
            return
        try:
            line = lines.get(timeout=0.2)
        except queue.Empty:
            if time.monotonic() > deadline:
                if proc.poll() is None:
                    proc.kill()
                state.error = state.error or "timed out"
                return
            continue
        if line is None:
            return
        content, reasoning = _feed_line(state, line)
        if content:
            yield ("content", content)
        if reasoning:
            yield ("reasoning", reasoning)


def _feed_line(state: CliStream, line: str) -> tuple[str, str]:
    stripped = line.strip()
    if not stripped:
        return "", ""
    if not stripped.startswith("{"):
        text = line if line.endswith("\n") else line + "\n"
        state.deltas.append(text)
        return text, ""
    try:
        event = json.loads(stripped)
    except json.JSONDecodeError:
        return "", ""
    if not isinstance(event, dict):
        return "", ""
    return apply_cli_event(state, event)


def _turn_error(state: CliStream, code: int | None, stderr: str) -> str | None:
    detail = stderr.strip()
    if state.error:
        return state.error
    if detail and _session_gone(detail):
        return detail
    if code not in (0, None) and not state.text().strip():
        return detail or f"grok exited {code}"
    if detail and any(phrase in detail.lower() for phrase in _OUT_PHRASES):
        return detail
    return None


def _failure_text(error: str | None) -> str:
    text = (error or "").strip() or "(no output from grok)"
    if (
        any(phrase in text.lower() for phrase in _OUT_PHRASES)
        and "grok login" not in text
    ):
        return text + "\nRun `grok login`."
    return text


def _swap_prompt_file(argv: list[str], prompt: str, executable: str) -> str | None:
    """Windows command lines die around 32k characters. A long grok prompt goes in a file."""
    if (
        os.path.basename(executable).lower() not in _GROK_NAMES
        or len(prompt) <= _PROMPT_FILE_AT
    ):
        return None
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix=".txt", delete=False
    )
    try:
        handle.write(prompt)
    finally:
        handle.close()
    index = argv.index("-p")
    argv[index : index + 2] = ["--prompt-file", handle.name]
    return handle.name


def _workspace() -> str:
    from agent.runtime_cwd import resolve_agent_cwd

    try:
        return os.fspath(resolve_agent_cwd())
    except OSError:
        return os.getcwd()


def _windows_kwargs() -> dict[str, int]:
    if os.name != "nt":
        return {}
    flag = int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"creationflags": flag} if flag else {}


def _read_stdout(stream: Any, sink: queue.Queue[str | None]) -> None:
    try:
        if stream is not None:
            for line in stream:
                sink.put(line)
    except OSError:
        pass
    finally:
        sink.put(None)


def _read_stderr(stream: Any, sink: list[str]) -> None:
    try:
        if stream is not None:
            sink.append(stream.read() or "")
    except OSError:
        pass


def _wait(proc: subprocess.Popen[str]) -> int | None:
    try:
        return proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.wait(timeout=5)


def _session_gone(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in _SESSION_GONE)


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for part in content:
        if isinstance(part, str):
            parts.append(part)
        elif isinstance(part, dict) and isinstance(part.get("text"), str):
            parts.append(part["text"])
    return "\n".join(part for part in parts if part)


def _rows(messages: list[dict[str, Any]]) -> list[list[str]]:
    rows: list[list[str]] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        if role not in ("user", "assistant"):
            continue
        text = _message_text(message.get("content")).strip()
        if text:
            rows.append([str(role), text])
    return rows


def _latest_user(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "user":
            return _message_text(message.get("content")).strip()
    return ""


def _prompts(messages: list[dict[str, Any]], session_id: str | None) -> tuple[str, str]:
    """The text to send, and the full transcript used when ``--resume`` is rejected."""
    rows = _rows(messages)
    transcript = "\n".join(f"{role}: {text}" for role, text in rows)
    latest = _latest_user(messages)
    if session_id:
        return latest or transcript, transcript or latest
    prior = rows[:-1] if rows and rows[-1][0] == "user" else rows
    if not prior:
        return latest, latest
    return transcript or latest, transcript or latest


def _prior_key(messages: list[dict[str, Any]]) -> str:
    rows = _rows(messages)
    if rows and rows[-1][0] == "user":
        rows = rows[:-1]
    return json.dumps(rows, ensure_ascii=False)


def _store_key(messages: list[dict[str, Any]], assistant_text: str) -> str:
    rows = _rows(messages)
    text = assistant_text.strip()
    if text:
        rows.append(["assistant", text])
    return json.dumps(rows, ensure_ascii=False)


def _session_from_messages(messages: list[dict[str, Any]]) -> str | None:
    for message in reversed(messages):
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        details = message.get("reasoning_details") or []
        if isinstance(details, dict):
            details = [details]
        if not isinstance(details, list):
            continue
        for detail in details:
            if isinstance(detail, dict) and detail.get("type") == CARRIER:
                session = detail.get("session_id")
                if isinstance(session, str) and session.strip():
                    return session.strip()
    return None


def _assistant_text(event: dict[str, Any]) -> str:
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
    result = event.get("result")
    return result if isinstance(result, str) else ""


def _take_session(state: CliStream, event: dict[str, Any]) -> None:
    for key in ("sessionId", "session_id"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            state.session_id = value.strip()
            return


def _carrier(session_id: str | None) -> list[dict[str, str]] | None:
    if not session_id:
        return None
    return [{"type": CARRIER, "session_id": session_id}]


def _chunk(
    text: str,
    *,
    model: str,
    finish: str | None = None,
    reasoning: str | None = None,
    details: list[dict[str, str]] | None = None,
) -> SimpleNamespace:
    delta = SimpleNamespace(
        role="assistant",
        content=text or None,
        reasoning_content=reasoning,
        reasoning_details=details,
    )
    choice = SimpleNamespace(index=0, delta=delta, finish_reason=finish)
    return SimpleNamespace(
        id="grok-build",
        object="chat.completion.chunk",
        choices=[choice],
        model=model,
        usage=None,
    )


def _completion(text: str, *, model: str, session_id: str | None) -> SimpleNamespace:
    message = SimpleNamespace(
        role="assistant",
        content=text,
        reasoning_details=_carrier(session_id),
        tool_calls=None,
    )
    choice = SimpleNamespace(index=0, message=message, finish_reason="stop")
    return SimpleNamespace(
        id="grok-build",
        object="chat.completion",
        choices=[choice],
        model=model,
        usage=None,
    )


def _collapse(chunks: list[Any], *, model: str) -> SimpleNamespace:
    parts: list[str] = []
    details = None
    for chunk in chunks:
        delta = chunk.choices[0].delta
        if delta.content:
            parts.append(delta.content)
        if getattr(delta, "reasoning_details", None):
            details = delta.reasoning_details
    message = SimpleNamespace(
        role="assistant",
        content="".join(parts),
        reasoning_details=details,
        tool_calls=None,
    )
    choice = SimpleNamespace(index=0, message=message, finish_reason="stop")
    return SimpleNamespace(
        id="grok-build",
        object="chat.completion",
        choices=[choice],
        model=model,
        usage=None,
    )


def _timeout_of(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return float(value)
    return _DEFAULT_TIMEOUT_S
