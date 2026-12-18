#!/usr/bin/env python3
"""Run trigger evaluation for a skill description on DeepSeek Harness (DSH).

Each query gets a throwaway project containing one generated skill in
``.dsh/skills/<generated-name>/SKILL.md``.  The raw query is then sent to::

    dsh --profile headless --json -

A query counts as triggered when the agent's first tool call is the ``skill``
tool with the generated name (or a read of that skill's STUB file).  The
process is killed at that first tool decision so the eval pays for the decision
only, not for executing the task.  The shipped headless profile cannot see GUI
saved credentials, so ``scripts/dsh_runtime.py`` adds a small ``--patch``
overlay that re-enables the documented credential rows.  Output keeps the JSON
shape of the original Anthropic script (``results`` + ``summary``).
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from scripts.dsh_runtime import build_headless_command, dsh_env, explain_error, set_dsh_home, trim
from scripts.utils import parse_skill_md

_SENTINEL = object()


def _reader(stream, sink: "queue.Queue[object]") -> None:
    """Push stdout lines from the child into a queue (works on Windows pipes)."""
    try:
        for line in iter(stream.readline, ""):
            sink.put(line)
    except (OSError, ValueError):
        pass
    finally:
        sink.put(_SENTINEL)


def _kill_tree(process: subprocess.Popen) -> None:
    """Stop the child and its descendants; best effort, never raises."""
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
        else:
            process.kill()
    except Exception:
        pass
    finally:
        try:
            process.kill()
        except Exception:
            pass
        try:
            process.wait(timeout=10)
        except Exception:
            pass


def _write_stub_skill(root: Path, clean_name: str, skill_description: str) -> Path:
    """Create the throwaway skill whose description is being tested."""
    skill_dir = root / ".dsh" / "skills" / clean_name
    skill_dir.mkdir(parents=True, exist_ok=True)
    # JSON strings are valid YAML double-quoted scalars: newlines, quotes and
    # non-ASCII survive without hand-rolled escaping.
    frontmatter = (
        "---\n"
        f"name: {clean_name}\n"
        f"description: {json.dumps(skill_description, ensure_ascii=False)}\n"
        "---\n\n"
        f"# {clean_name}\n\n"
        f"This skill handles: {skill_description}\n"
    )
    (skill_dir / "SKILL.md").write_text(frontmatter, encoding="utf-8", newline="\n")
    return skill_dir


def run_single_query(
    query: str,
    skill_name: str,
    skill_description: str,
    timeout: int,
    model: str | None = None,
) -> bool:
    """Return whether DSH's first tool decision is to load the generated skill."""
    unique_id = uuid.uuid4().hex[:8]
    clean_name = f"{skill_name}-skill-{unique_id}"
    root = Path(tempfile.mkdtemp(prefix="dsh-skill-eval-"))
    stderr_file = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    process: subprocess.Popen | None = None
    try:
        _write_stub_skill(root, clean_name, skill_description)
        command = build_headless_command(model=model, json_mode=True)
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            cwd=str(root),
            env=dsh_env(),
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert process.stdin is not None and process.stdout is not None
        try:
            process.stdin.write(query)
            process.stdin.close()
        except OSError:
            pass

        lines: "queue.Queue[object]" = queue.Queue()
        threading.Thread(target=_reader, args=(process.stdout, lines), daemon=True).start()
        deadline = time.monotonic() + timeout

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                # A timeout before any tool decision is a non-trigger.
                return False
            try:
                item = lines.get(timeout=remaining)
            except queue.Empty:
                return False
            if item is _SENTINEL:
                returncode = process.wait()
                stderr_file.seek(0)
                detail = trim(stderr_file.read())
                if returncode != 0:
                    raise RuntimeError(explain_error(
                        f"dsh --profile headless exited {returncode} before a tool decision\n{detail}"
                    ))
                return False

            line = str(item).strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            event_type = event.get("type")

            if event_type == "tool_call":
                tool = str(event.get("tool", ""))
                payload = event.get("input") or {}
                if tool == "skill":
                    return clean_name in str(payload.get("name", ""))
                if tool.lower() in ("read", "read_file", "view_file"):
                    return clean_name in json.dumps(payload, ensure_ascii=False)
                # Any other first tool means the agent chose to act without
                # loading the skill, mirroring the original eval semantics.
                return False

            if event_type == "error":
                raise RuntimeError(explain_error(f"dsh --profile headless error: {event.get('message', line)}"))

            if event_type == "final":
                reason = event.get("reason") or {}
                if isinstance(reason, dict) and reason.get("kind") == "error":
                    error = reason.get("error") or {}
                    message = error.get("message", "unknown error") if isinstance(error, dict) else str(error)
                    raise RuntimeError(explain_error(f"DSH headless turn failed: {message}"))
                return False
    finally:
        if process is not None:
            _kill_tree(process)
            try:
                if process.stdout is not None:
                    process.stdout.close()
            except Exception:
                pass
        try:
            stderr_file.close()
        except Exception:
            pass
        shutil.rmtree(root, ignore_errors=True)


def run_eval(
    eval_set: list[dict],
    skill_name: str,
    description: str,
    num_workers: int = 4,
    timeout: int = 90,
    runs_per_query: int = 1,
    trigger_threshold: float = 0.5,
    model: str | None = None,
) -> dict:
    """Run the full trigger eval set against real DSH headless runs."""
    query_triggers: dict[str, list[bool]] = {}
    query_items: dict[str, dict] = {}
    errors: list[str] = []

    with ProcessPoolExecutor(max_workers=num_workers) as executor:
        future_to_info = {}
        for item in eval_set:
            for run_idx in range(runs_per_query):
                future = executor.submit(
                    run_single_query,
                    item["query"],
                    skill_name,
                    description,
                    timeout,
                    model,
                )
                future_to_info[future] = (item, run_idx)

        for future in as_completed(future_to_info):
            item, _ = future_to_info[future]
            query = item["query"]
            query_items[query] = item
            query_triggers.setdefault(query, [])
            try:
                query_triggers[query].append(bool(future.result()))
            except Exception as exc:  # surfaced below, never scored silently
                errors.append(f"{query[:80]!r}: {exc}")
                print(f"Warning: query failed: {exc}", file=sys.stderr)

    if errors:
        raise RuntimeError(
            f"{len(errors)} trigger evaluation run(s) failed; first error:\n{errors[0]}"
        )

    results = []
    for query, triggers in query_triggers.items():
        item = query_items[query]
        trigger_rate = sum(triggers) / len(triggers)
        should_trigger = item["should_trigger"]
        if should_trigger:
            did_pass = trigger_rate >= trigger_threshold
        else:
            did_pass = trigger_rate < trigger_threshold
        results.append({
            "query": query,
            "should_trigger": should_trigger,
            "trigger_rate": trigger_rate,
            "triggers": sum(triggers),
            "runs": len(triggers),
            "pass": did_pass,
        })

    passed = sum(1 for r in results if r["pass"])
    total = len(results)

    return {
        "skill_name": skill_name,
        "description": description,
        "model": model or "headless-profile-default",
        "results": results,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": total - passed,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DSH trigger evaluation for a skill description")
    parser.add_argument("--eval-set", required=True, help="Path to eval set JSON file")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--description", default=None, help="Override description to test")
    parser.add_argument("--num-workers", type=int, default=4, help="Number of parallel DSH headless runs")
    parser.add_argument("--timeout", type=int, default=90, help="Timeout per query in seconds")
    parser.add_argument("--runs-per-query", type=int, default=3, help="Number of runs per query")
    parser.add_argument("--trigger-threshold", type=float, default=0.5, help="Trigger rate threshold")
    parser.add_argument(
        "--model",
        default=None,
        help="Optional DSH model as provider/model (e.g. deepseek-official/deepseek-flash); "
             "default: the headless profile's configured model",
    )
    parser.add_argument("--dsh-home", default=None, help="DSH_HOME of the running instance (for credentials)")
    parser.add_argument("--verbose", action="store_true", help="Print progress to stderr")
    args = parser.parse_args()

    set_dsh_home(args.dsh_home)

    eval_set = json.loads(Path(args.eval_set).read_text(encoding="utf-8"))
    skill_path = Path(args.skill_path)

    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    name, original_description, _ = parse_skill_md(skill_path)
    description = args.description or original_description

    if args.verbose:
        print(f"Evaluating: {description}", file=sys.stderr)

    try:
        output = run_eval(
            eval_set=eval_set,
            skill_name=name,
            description=description,
            num_workers=args.num_workers,
            timeout=args.timeout,
            runs_per_query=args.runs_per_query,
            trigger_threshold=args.trigger_threshold,
            model=args.model,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.verbose:
        summary = output["summary"]
        print(f"Results: {summary['passed']}/{summary['total']} passed", file=sys.stderr)
        for r in output["results"]:
            status = "PASS" if r["pass"] else "FAIL"
            rate_str = f"{r['triggers']}/{r['runs']}"
            print(f"  [{status}] rate={rate_str} expected={r['should_trigger']}: {r['query'][:70]}", file=sys.stderr)

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
