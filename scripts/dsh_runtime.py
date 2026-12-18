"""DeepSeek Harness (DSH) runtime helpers for the skill-creator scripts.

DSH replaces Claude Code's ``claude -p`` with the shipped ``headless`` profile::

    dsh --profile headless --json -

One task arrives on stdin, newline-delimited events (``session``, ``tool_call``,
``final``, ...) go to stdout.  This module locates the DSH launcher, builds that
invocation, and supplies a small ``--patch`` overlay so the one-shot run can use
the credentials already saved by the running DSH instance.  The shipped headless
profile turns the credential store off on purpose; the overlay merely re-enables
the three rows its README documents for restoring stored authentication.

Nothing here touches Claude Code or needs an Anthropic API key.
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# DSH's model-facing skill catalog normalizes whitespace and truncates a
# description after this many characters (tool-skill config default 500).
DSH_CATALOG_DESCRIPTION_LIMIT = 500

# Plugin ids from the shipped DSH profiles (verified on 0.3.0-rc.3).  They let a
# headless run reuse the credential store that the GUI/Web profile writes.
_AUTH_ROWS = (
    "- id: credentials\n"
    "  disabled: false\n"
    "- id: authorization\n"
    "  disabled: false\n"
    "- id: deepseek-account\n"
    "  disabled: false\n"
)

_HINT = (
    "\nHint: DSH headless ignores credentials saved in the GUI unless the credential store is "
    "re-enabled (this script adds the overlay). If it still reports MISSING_CREDENTIAL, point "
    "DSH_HOME at the running DSH instance's data directory (the one holding profiles/headless) "
    "or export DEEPSEEK_API_KEY."
)


def set_dsh_home(value: str | None) -> None:
    """Apply a ``--dsh-home`` CLI value to this process and its children."""
    if value:
        os.environ["DSH_HOME"] = str(Path(value).expanduser().resolve())


def dsh_home() -> str | None:
    """Return the DSH home to hand to child processes, if one can be determined.

    An explicit ``DSH_HOME`` always wins.  Otherwise, when DSH was launched from
    an npm cache (``.../npm-cache/_npx/<hash>/node_modules/@deepseek-ai/dsh/lib/bin.js``),
    a sibling ``data`` directory that holds ``profiles/headless`` is the running
    instance's home.  This mirrors layouts used by self-hosted DSH instances and
    never overrides DSH's own default when no such directory exists.
    """
    explicit = os.environ.get("DSH_HOME")
    if explicit:
        return explicit
    bin_path = os.environ.get("DSHBIN") or os.environ.get("DSH_BIN")
    if not bin_path or not str(bin_path).lower().endswith((".js", ".cjs", ".mjs")):
        return None
    try:
        resolved = Path(bin_path).resolve()
    except OSError:
        return None
    for ancestor in resolved.parents:
        candidate = ancestor / "data"
        try:
            if (candidate / "profiles" / "headless").is_dir():
                return str(candidate)
        except OSError:
            continue
    return None


def dsh_command() -> list[str]:
    """Return the argv prefix that launches DSH.

    Resolution order:
    1. ``DSH_CMD``: a single executable path (for custom wrappers).
    2. ``DSHBIN`` / ``DSH_BIN``: when it points at a ``.js`` launcher, run it with
       ``DSH_NODE`` or ``node`` from PATH; otherwise run it directly.
    3. ``dsh`` on PATH.
    """
    override = os.environ.get("DSH_CMD")
    if override:
        return [override]

    bin_path = os.environ.get("DSHBIN") or os.environ.get("DSH_BIN")
    if bin_path:
        if bin_path.lower().endswith((".js", ".cjs", ".mjs")):
            node = os.environ.get("DSH_NODE") or shutil.which("node") or shutil.which("node.exe")
            if not node:
                raise RuntimeError(
                    "DSHBIN points at a JavaScript launcher but no Node executable was found. "
                    "Put node on PATH or set DSH_NODE."
                )
            return [node, bin_path]
        return [bin_path]

    executable = shutil.which("dsh") or shutil.which("dsh.cmd")
    if executable:
        return [executable]
    raise RuntimeError(
        "Cannot find the DSH launcher. Set DSHBIN to <dsh>/lib/bin.js (with node on PATH), "
        "set DSH_CMD to an executable, or put dsh on PATH."
    )


def split_model(model: str) -> tuple[str, str]:
    """Split ``provider/model``; a bare model id uses the headless default provider."""
    value = model.strip()
    if "/" in value:
        provider, model_id = value.split("/", 1)
        if provider and model_id:
            return provider, model_id
    return "deepseek-official", value


def _write_overlay(model: str | None) -> Path:
    """Write the temporary credential/model overlay and return its path."""
    parts = [_AUTH_ROWS]
    if model:
        provider, model_id = split_model(model)
        parts.append(
            "- id: agent-default-model\n"
            "  config:\n"
            f"    provider: {json.dumps(provider)}\n"
            f"    model: {json.dumps(model_id)}\n"
        )
    fd, path = tempfile.mkstemp(prefix="dsh-skill-creator-", suffix=".patch.yml")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(parts))
    atexit.register(lambda target=path: _unlink_quietly(target))
    return Path(path)


def _unlink_quietly(path: str) -> None:
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def dsh_env() -> dict[str, str]:
    """Environment for a headless child process."""
    env = os.environ.copy()
    home = dsh_home()
    if home:
        env["DSH_HOME"] = home
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def build_headless_command(model: str | None = None, json_mode: bool = False) -> list[str]:
    """Build ``dsh --profile headless ... -``; the task is written to stdin."""
    command = dsh_command() + [
        "--profile", "headless",
        "--patch", str(_write_overlay(model)),
    ]
    if json_mode:
        command.append("--json")
    command.extend(["--approval-policy", "never", "-"])
    return command


def explain_error(message: str) -> str:
    """Append a DSH-specific hint to credential/launcher failures."""
    lowered = message.lower()
    if "missing_credential" in lowered or "no api key" in lowered or "credential" in lowered:
        return message + _HINT
    return message


def trim(text: str, limit: int = 1500) -> str:
    """Return the tail of a diagnostic stream, bounded for error messages."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return "..." + text[-limit:]


def run_headless_text(prompt: str, model: str | None = None, timeout: int = 300) -> str:
    """Ask DSH headless for a final text answer and return it.

    The prompt is sent on stdin so long skill bodies never hit argv limits.  A
    fresh empty temporary directory is used as the workspace; the prompt asks
    the model to answer directly, and approval-required tools are denied.
    """
    command = build_headless_command(model=model, json_mode=False)
    with tempfile.TemporaryDirectory(prefix="dsh-skill-creator-run-") as cwd:
        try:
            completed = subprocess.run(
                command,
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=cwd,
                env=dsh_env(),
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"DSH headless timed out after {timeout}s") from exc
    if completed.returncode != 0:
        detail = "\n".join(part for part in (
            trim(completed.stderr), trim(completed.stdout)
        ) if part)
        raise RuntimeError(
            explain_error(f"dsh --profile headless exited {completed.returncode}\n{detail}")
        )
    text = completed.stdout.strip()
    if not text:
        raise RuntimeError(
            explain_error("dsh --profile headless returned an empty answer\n" + trim(completed.stderr))
        )
    return text
