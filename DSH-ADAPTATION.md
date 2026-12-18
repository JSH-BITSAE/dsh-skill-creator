# DSH adaptation notes

This skill is a modified copy of Anthropic's `skill-creator` from
`anthropics/skills` commit `c82f95bc9d46711013adb11f692bcd915f559ce0`
(Apache-2.0, see `LICENSE.txt`). It was adapted for DeepSeek Harness (DSH)
`0.3.0-rc.3` on 2026-12-18.

## What changed

- **Model invocation**: `claude -p` is gone. `scripts/dsh_runtime.py` launches
  `dsh --profile headless --json -`, builds a temporary `--patch` overlay that
  re-enables DSH's documented credential rows (`credentials`, `authorization`,
  `deepseek-account`), and optionally sets `agent-default-model` from a
  `provider/model` argument.
- **Trigger eval** (`scripts/run_eval.py`): each query runs in a throwaway
  project containing `.dsh/skills/<generated-name>/SKILL.md`, and a trigger is
  the agent's first tool call being `skill` with that name (or a read of its
  file). It reads NDJSON events with a thread-fed queue (Windows pipes have no
  usable `select`), stops the process tree at the first tool decision, and
  raises on infrastructure errors instead of scoring them as "not triggered".
- **Improve / optimize loop**: `improve_description.py` and `run_loop.py` call
  the DSH runtime, treat `--model` as optional `provider/model`, and target
  DSH's 500-character catalog description limit. `run_loop.py` no longer looks
  for `.claude/` project roots.
- **Validation** (`scripts/quick_validate.py`): checks DSH frontmatter grammar
  (`name`, `description`, `whenToUse`, `metadata`, `disable-model-invocation`,
  `user-invocable`), rejects legacy camelCase invocation keys and unknown
  fields, requires folder name == skill name, and enforces the 500-character
  catalog display limit.
- **Windows/Unicode**: all Python file I/O is UTF-8; the eval viewer's
  read/write calls and report writers are included.
- **Skill text**: `SKILL.md` now describes DSH discovery roots, frontmatter
  rules, subagent testing with DSH's `subagent` tool, background viewer jobs
  (including static mode), folder-based installation, and the actual
  requirements of the adapted scripts. Claude.ai/Cowork-only sections were
  replaced by DSH runtime notes; the viewer/report strings now refer to DSH.

## Limits

- The trigger eval uses `deepseek-official` by default (the headless profile
  default). Pass `--model provider/model` to change it.
- DSH subagent notifications may not expose token counts; `timing.json` can
  contain only wall-clock seconds, and missing metrics aggregate as 0.
- `package_skill.py` still writes an Anthropic-style `<name>.skill` zip for
  sharing; DSH installs skills from directories, not from that archive.
