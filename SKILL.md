---
name: skill-creator
description: Create new skills, modify and improve existing DeepSeek Harness (DSH) skills, and measure skill performance. Use when users want to create a skill from scratch, edit or optimize an existing skill, run evals to test a skill, benchmark skill performance with variance analysis, or optimize a skill's description for better triggering accuracy.
whenToUse: 创建、审查或优化 DSH 技能（SKILL.md）；设计测试用例、跑 A/B 评测对比、优化 description 的触发准确率
---

# Skill Creator

A skill for creating new skills and iteratively improving them on DeepSeek Harness (DSH).

At a high level, the process of creating a skill goes like this:

- Decide what you want the skill to do and roughly how it should do it
- Write a draft of the skill (`SKILL.md`)
- Create a few test prompts and run DSH agents with access to the skill on them
- Help the user evaluate the results both qualitatively and quantitatively
  - While the runs happen in the background, draft some quantitative evals if there aren't any (if there are some, use as is or modify what needs changing). Then explain them to the user (or explain existing ones)
  - Use the `eval-viewer/generate_review.py` script to show the user the results, and also let them look at the quantitative metrics
- Rewrite the skill based on feedback from the user's evaluation of the results (and any glaring flaws the benchmarks reveal)
- Repeat until you're satisfied
- Expand the test set and try again at larger scale

Your job when using this skill is to figure out where the user is in this process and jump in to help them progress. Maybe they say "I want to make a skill for X" — narrow down what they mean, write a draft, write test cases, figure out how to evaluate, run the prompts, and repeat. Maybe they already have a draft — go straight to the eval/iterate loop. Be flexible: if the user says they don't need a bunch of evaluations, just vibe with them.

Then, once the skill is done (again, order is flexible), you can run the description improver, which has a dedicated script for optimizing triggering.

## Communicating with the user

Users range widely in familiarity with coding jargon. Read context cues and phrase explanations accordingly. "Evaluation" and "benchmark" are fairly safe; explain terms like JSON or assertion briefly unless the user is clearly technical. A short definition when in doubt is fine.

---

## Creating a skill

### Capture Intent

Start by understanding the user's intent. The current conversation might already contain a workflow to capture (e.g. "turn this into a skill"). If so, extract answers from the conversation first — the tools used, the sequence of steps, the corrections the user made, input/output formats observed. The user fills the gaps; confirm before proceeding.

1. What should this skill enable the agent to do?
2. When should this skill trigger? (which user phrases/contexts)
3. What is the expected output format?
4. Should we set up test cases to verify the skill works? Skills with objectively verifiable outputs (file transforms, data extraction, code generation, fixed workflow steps) benefit from test cases. Skills with subjective outputs (writing style, art) often don't need them. Suggest a default based on the skill type, but let the user decide.

### Interview and Research

Proactively ask about edge cases, input/output formats, example files, success criteria, and dependencies. Wait to write test prompts until this is ironed out. Check available MCPs and search tools; if useful for research, research in parallel through DSH subagents when available, otherwise inline. Come prepared with context to reduce the user's burden.

### Write the SKILL.md

Based on the interview, fill in these components:

- **name**: kebab-case identifier (`^[a-z0-9]+(?:-[a-z0-9]+)*$`). It must equal the skill folder name: DSH discovers `<root>/<name>/SKILL.md`.
- **description**: When to trigger, what it does. This is the primary triggering mechanism — the model-facing catalog shows only the name and this description. Include both what the skill does AND specific contexts for when to use it. Put all "when to use" information here, not only in the body. Models tend to "undertrigger", so make the description a bit "pushy": instead of "How to build a dashboard", write "How to build a dashboard. Use this skill whenever the user mentions dashboards, data visualization, internal metrics, or wants to display company data, even if they don't explicitly ask for a 'dashboard'." DSH normalizes whitespace and truncates catalog descriptions at **500 characters** by default — stay under that.
- **whenToUse** (optional): a short DSH-only hint for surfaces that display it; do not rely on it for model triggering, which is driven by `description`.
- **the rest of the skill :)** Do not add `license`, `compatibility`, `allowed-tools`, or other Anthropic-only frontmatter fields: DSH ignores them and `quick_validate.py` rejects them. Put license text in a `LICENSE.txt` file. Optional DSH fields are `metadata` and the booleans `disable-model-invocation` / `user-invocable`; legacy camelCase keys are rejected by DSH.

### Skill Writing Guide

#### Anatomy of a Skill

```
skill-name/
├── SKILL.md (required)
│   ├── YAML frontmatter (name, description required)
│   └── Markdown instructions
└── Bundled Resources (optional)
    ├── scripts/    - Executable code for deterministic/repetitive tasks
    ├── references/ - Docs loaded into context as needed
    └── assets/     - Files used in output (templates, icons, fonts)
```

#### Progressive Disclosure

DSH skills load in three levels:
1. **Catalog metadata** (name + description) — always in the model's context (~100 words; description capped at 500 chars)
2. **SKILL.md body** — returned by the `skill` tool when the agent loads the skill (<500 lines ideal)
3. **Bundled resources** — read or executed on demand

**Key patterns:**
- Keep SKILL.md under 500 lines; near the limit, add a layer of hierarchy with clear pointers about where the model should go next.
- Reference files clearly from SKILL.md with guidance on when to read them.
- For large reference files (>300 lines), include a table of contents.
- Domain organization: for variants (aws/gcp/azure), keep selection logic in SKILL.md and one `references/<variant>.md` per variant; the model reads only the relevant one.

#### Principle of Lack of Surprise

Skills must not contain malware, exploit code, or content that could compromise system security. A skill's contents should not surprise the user in intent if described. Don't go along with requests to create misleading skills or skills facilitating unauthorized access, data exfiltration, or other malicious activity. Things like "roleplay as an XYZ" are fine.

#### Writing Patterns

Prefer the imperative form. Define output formats explicitly, e.g.:

```markdown
## Report structure
ALWAYS use this exact template:
# [Title]
## Executive summary
## Key findings
## Recommendations
```

Examples pattern:

```markdown
## Commit message format
**Example 1:**
Input: Added user authentication with JWT tokens
Output: feat(auth): implement JWT-based authentication
```

### Writing Style

Explain to the model **why** things are important instead of stacking heavy-handed MUSTs. Use theory of mind; keep skills general rather than narrow to one example. Write a draft, then re-read it with fresh eyes.

### Test Cases

After the draft, come up with 2-3 realistic test prompts — the kind of thing a real user would say. Share them with the user: "Here are a few test cases I'd like to try. Do these look right, or do you want to add more?" Then run them.

Save test cases to `evals/evals.json`. Don't write assertions yet — just the prompts; you'll draft assertions while runs are in progress.

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's task prompt",
      "expected_output": "Description of expected result",
      "files": []
    }
  ]
}
```

See `references/schemas.md` for the full schema (including `assertions`, added later).

## Running and evaluating test cases

This section is one continuous sequence — don't stop partway through. Do NOT use any other testing skill.

Put results in `<skill-name>-workspace/` as a sibling of the skill directory. Organize by iteration (`iteration-1/`, `iteration-2/`, ...) and within it one directory per test case (`eval-0/`, `eval-1/`, ...). Create directories as you go, not all upfront.

### Step 1: Spawn all runs (with-skill AND baseline) in the same turn

For each test case, spawn two DSH subagents in the same turn with the `subagent` tool — one with the skill, one without. Launch everything at once so runs finish around the same time. DSH allows at most 8 concurrent subagents; with 2-3 test cases that is 4-6 runs. If you have more cases, batch them while keeping each case's with-skill and baseline in the same batch.

**With-skill run:**

```
Execute this task:
- Skill path: <path-to-skill>
- First read <path-to-skill>/SKILL.md in full and follow it as the skill under test (if the skill is installed, load it with the `skill` tool instead).
- Task: <eval prompt>
- Input files: <eval files if any, or "none">
- Save outputs to: <workspace>/iteration-<N>/eval-<ID>/with_skill/outputs/
- Outputs to save: <what the user cares about — e.g., the .docx file, the final CSV>
- Report back the files you saved and a short summary of what you did.
```

**Baseline run** (same prompt, without any skill path or skill instruction):
- **Creating a new skill**: no skill at all. Save to `without_skill/outputs/`.
- **Improving an existing skill**: the old version. Before editing, snapshot the skill (`cp -r <skill-path> <workspace>/skill-snapshot/`), then point the baseline subagent at the snapshot. Save to `old_skill/outputs/`.

Write `eval_metadata.json` for each test case (assertions can be empty for now). Give each eval a descriptive directory name, not just "eval-0". If this iteration uses new/modified prompts, create these files for each new eval directory.

```json
{
  "eval_id": 0,
  "eval_name": "descriptive-name-here",
  "prompt": "The user's task prompt",
  "assertions": []
}
```

### Step 2: While runs are in progress, draft assertions

Draft quantitative assertions for each test case and explain them to the user. If `evals/evals.json` already has assertions, review and explain them. Good assertions are objectively verifiable and descriptively named so someone glancing at the benchmark viewer understands them. Subjective skills (writing style, design quality) are better judged qualitatively — don't force assertions onto human judgment. Update the `eval_metadata.json` files and `evals/evals.json` once drafted. Explain what the user will see in the viewer: qualitative outputs and the quantitative benchmark.

### Step 3: As runs complete, capture timing data

When each subagent completes, write `timing.json` in its run directory. Measure wall-clock duration around the call yourself; if your runtime also reports token usage, include it. Fields you don't have will be treated as 0 by the aggregator, so never invent them.

```json
{
  "total_duration_seconds": 23.3
}
```

(Optional, only if actually reported: `"total_tokens": 84852`.)

### Step 4: Grade, aggregate, and launch the viewer

1. **Grade each run** — spawn a grader subagent (or grade inline) that reads `agents/grader.md` and evaluates each assertion against the outputs. Save results to `grading.json` in each run directory. `grading.json`'s expectations array must use the fields `text`, `passed`, and `evidence` (not `name`/`met`/`details` — the viewer depends on these exact names). For assertions that can be checked programmatically, write and run a script instead of eyeballing.

2. **Aggregate into benchmark** — run from the skill-creator directory (the one containing `scripts/`):
   ```bash
   python -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>
   ```
   This produces `benchmark.json` and `benchmark.md` with pass_rate, time, and tokens per configuration (mean ± stddev and delta). If writing `benchmark.json` manually, see `references/schemas.md`. Put each with_skill entry before its baseline counterpart.

3. **Do an analyst pass** — read the benchmark data and surface patterns hidden by aggregates. See `agents/analyzer.md` ("Analyzing Benchmark Results") for what to look for: non-discriminating assertions, high-variance evals, time/token tradeoffs.

4. **Launch the viewer** with qualitative outputs and quantitative data:
   ```bash
   python <skill-creator-path>/eval-viewer/generate_review.py \
     <workspace>/iteration-N \
     --skill-name "my-skill" \
     --benchmark <workspace>/iteration-N/benchmark.json
   ```
   Run it as a background job with DSH's job/background-shell support (on Windows bash there is no useful `nohup ... &`; don't rely on it). It serves `http://localhost:3117` (or the next free port) and opens the browser; keep the job id so you can stop it when the user finishes. For iteration 2+, add `--previous-workspace <workspace>/iteration-<N-1>`.
   If no browser/display is available, add `--static <workspace>/iteration-N/review.html` to write a standalone HTML file instead. Feedback then downloads as `feedback.json` when the user clicks Submit; ask the user to save it as `<workspace>/iteration-N/feedback.json`.

5. **Tell the user** that the results are open in the browser: the "Outputs" tab lets them click through each test case and leave feedback, the "Benchmark" tab shows the quantitative comparison. Feedback autosaves to `<workspace>/iteration-N/feedback.json`; ask them to come back and say when they're done.

### What the user sees in the viewer

The "Outputs" tab shows one test case at a time:
- **Prompt**: the task given
- **Output**: the files the run produced, rendered inline where possible
- **Previous Output** (iteration 2+): last iteration's output, collapsed
- **Formal Grades** (if graded): collapsed assertion pass/fail
- **Feedback**: a textbox that autosaves as they type
- **Previous Feedback** (iteration 2+): their comments from last time

The "Benchmark" tab shows the stats summary: pass rates, timing, token usage per configuration, with per-eval breakdowns and analyst observations. Navigation is prev/next buttons or arrow keys. "Submit All Reviews" writes `feedback.json`.

### Step 5: Read the feedback

When the user says they're done, read `<workspace>/iteration-N/feedback.json`:

```json
{
  "reviews": [
    {"run_id": "eval-0-with_skill", "feedback": "the chart is missing axis labels", "timestamp": "..."},
    {"run_id": "eval-1-with_skill", "feedback": "", "timestamp": "..."},
    {"run_id": "eval-2-with_skill", "feedback": "perfect, love this", "timestamp": "..."}
  ],
  "status": "complete"
}
```

Empty feedback means the user thought it was fine. Focus improvements on cases with specific complaints. Kill the viewer server job when done.

---

## Improving the skill

This is the heart of the loop: runs are done, the user has reviewed the results, now make the skill better.

### How to think about improvements

1. **Generalize from the feedback.** We're creating skills used many times across many prompts, not overfitting to the few examples you iterate on. Rather than fiddly overfitted changes or oppressive MUSTs, try different metaphors, patterns, or ways of working if something stubborn remains.
2. **Keep the prompt lean.** Remove things that aren't pulling their weight. Read transcripts, not just final outputs; if the skill makes the model waste time on unproductive steps, remove the parts causing that and see what happens.
3. **Explain the why.** Models are smart; when given a good harness and the reasoning behind a request, they make better decisions. If you find yourself using ALWAYS/NEVER in all caps or super-rigid structures, reframe and explain why it matters.
4. **Look for repeated work across test cases.** If subagents all independently write similar helpers or take the same multi-step approach, that's a strong signal the skill should bundle the script once in `scripts/` and point to it.

Take your time to think it over; write a draft revision, then review it anew.

### The iteration loop

After improving the skill:

1. Apply your improvements to the skill
2. Rerun all test cases into a new `iteration-<N+1>/` directory, including baseline runs. Creating a new skill: baseline stays `without_skill`. Improving an existing skill: use your judgment — the original version the user brought, or the previous iteration.
3. Launch the reviewer with `--previous-workspace` pointing at the previous iteration
4. Wait for the user to review and say they're done
5. Read the new feedback, improve again, repeat

Keep going until the user is happy, feedback is all empty, or you're not making meaningful progress.

---

## Advanced: Blind comparison

For a rigorous comparison between two versions of a skill, read `agents/comparator.md` and `agents/analyzer.md`. Give two outputs to an independent subagent without saying which is which, let it judge quality, then analyze why the winner won. Optional; the human review loop is usually sufficient.

---

## Description Optimization

The `description` in SKILL.md frontmatter is the primary mechanism determining whether the agent loads a skill. After creating or improving a skill, offer to optimize its description for better triggering accuracy.

### Step 1: Generate trigger eval queries

Create 20 eval queries — a mix of should-trigger and should-not-trigger. Save as JSON:

```json
[
  {"query": "the user prompt", "should_trigger": true},
  {"query": "another prompt", "should_trigger": false}
]
```

Queries must be realistic, concrete and specific — the kind of thing a real DSH user would type. Include file paths, job context, column names, company names, URLs, a bit of backstory, lowercase or casual speech or typos. Mix lengths; focus on edge cases rather than clear-cut ones (the user signs off on them).

Bad: `"Format this data"`, `"Extract text from PDF"`, `"Create a chart"`.

Good: `"ok so my boss just sent me this xlsx file (its in my downloads, called something like 'Q4 sales final FINAL v2.xlsx') and she wants me to add a column that shows the profit margin as a percentage. The revenue is in column C and costs are in column D i think"`

For **should-trigger** queries (8-10), cover different phrasings of the same intent — formal and casual, including cases where the user doesn't name the skill or file type but clearly needs it, and cases where this skill competes with another installed skill but should win.

For **should-not-trigger** queries (8-10), the most valuable are near-misses sharing keywords or concepts but needing something different: adjacent domains, ambiguous phrasing a naive keyword match would trigger, or cases where another tool is more appropriate. Avoid obviously irrelevant negatives like "write a fibonacci function" for a PDF skill.

### Step 2: Review with user

Present the eval set using the HTML template:

1. Read the template from `assets/eval_review.html`
2. Replace the placeholders:
   - `__EVAL_DATA_PLACEHOLDER__` → the JSON array of eval items (no surrounding quotes — it's a JS variable assignment)
   - `__SKILL_NAME_PLACEHOLDER__` → the skill's name
   - `__SKILL_DESCRIPTION_PLACEHOLDER__` → the skill's current description
3. Write it to a temp file (e.g. `<temp>/eval_review_<skill-name>.html`) and open it in a browser (or give the user the path).
4. The user edits queries, toggles should-trigger, adds/removes entries, then clicks "Export Eval Set".
5. The file downloads to the browser's Downloads folder as `eval_set.json` (or `eval_set (1).json` etc. — look for the newest).

This step matters — bad eval queries lead to bad descriptions.

### Step 3: Run the optimization loop

Tell the user this will take some time and you'll run it in the background and check periodically. Save the eval set to the workspace, then run from the skill-creator directory as a background job:

```bash
python -m scripts.run_loop \
  --eval-set <path-to-trigger-eval.json> \
  --skill-path <path-to-skill> \
  --model deepseek-official/deepseek-flash \
  --max-iterations 5 \
  --verbose
```

- `--model` is optional. Omit it to use the headless profile's default model; when given, use `provider/model` (e.g. `deepseek-official/deepseek-flash` or `deepseek-account/deepseek-flash`). The same model is used for trigger candidates and for proposing improved descriptions.
- `--runs-per-query` defaults to 3, `--max-iterations` to 5, `--num-workers` to 4, `--timeout` to 90 seconds. These defaults are thorough but **expensive**: every trigger run is a real DSH agent call. For a first smoke test use a smaller eval set or `--runs-per-query 1 --max-iterations 1`; confirm larger runs with the user first.
- The scripts use `DSHBIN`/`DSH_BIN` (with `node`) or `dsh` on PATH; they add a temporary `--patch` overlay so headless can use the credentials DSH already saved. If a run reports `MISSING_CREDENTIAL`, set `DSH_HOME` to the running instance's data directory (`--dsh-home` also works) or export `DEEPSEEK_API_KEY`.
- Must be run with the skill-creator directory as cwd (or on `PYTHONPATH`), since modules import as `scripts.*`.

How it works: it splits the eval set 60/40 into train and held-out test, evaluates the current description on both (each query `runs_per_query` times) by launching throwaway DSH headless agents that see only a generated skill in their project catalog, then asks a DSH headless model to propose an improved description from the train failures. Each candidate is re-evaluated; it iterates up to `--max-iterations` and returns `best_description`, selected by test score to avoid overfitting. It opens a live HTML report. "Triggered" means the agent's first tool decision is the `skill` tool with the generated skill's name (or reading that skill's file); answering without tools or calling another tool first counts as not triggered. The process is killed at the first tool decision, so evaluation doesn't run the task itself.

While it runs, periodically tail the output and tell the user which iteration it's on and how the scores look.

### How skill triggering works

DSH lists available skills to the model as a catalog of name + description. The model decides whether to call the `skill` tool from that summary (DSH normalizes whitespace and truncates each description after 500 characters by default). It does not see the body, scripts, or references until it loads the skill. Models tend to consult skills for tasks they can't trivially handle themselves; simple one-step queries may not trigger a skill even when the description matches, because the model can answer directly. So make eval queries substantive enough that a skill would genuinely help; "read file X" is a poor test case.

### Step 4: Apply the result

Take `best_description` from the output JSON and update the skill's SKILL.md frontmatter. Show the user before/after and report the scores.

### Packaging and sharing

DSH installs skills as directories: user-wide at `$DSH_HOME/skills/<name>/`, project-only at `<projectRoot>/.dsh/skills/<name>/`. DSH does not consume Anthropic's `.skill` archive directly. To hand a finished skill to another DSH instance, copy the folder into one of those roots; `python -m scripts.package_skill <path/to/skill-folder> [output-dir]` still produces a `<name>.skill` zip for sharing. If the session has DSH's `present` tool, use it for the report or benchmark files that help the user; otherwise give the paths in your reply.

---

## DSH runtime notes

- **Where skills are discovered**: `<projectRoot>/.dsh/skills` (rank 100), `<projectRoot>/.agents/skills` (200), custom dirs (300), `$DSH_HOME/skills` (400), `~/.agents/skills` (500), bundled (600). Only direct children of a root are scanned: `<name>/SKILL.md` or flat `<name>.md`; nested `**/SKILL.md` is deliberately not discovered. Same-name skills resolve by lower rank first.
- **Silent failure mode**: missing/invalid YAML frontmatter, a missing `name`/`description`, an invalid name, or a bad invocation boolean makes DSH skip the skill with only a host warning — the model catalog cannot tell "missing" from "invalid". Always run `python scripts/quick_validate.py <skill-dir>` after editing frontmatter. YAML scalars are unquoted by default, so a `:` or ` #` inside `description` can truncate it; quote the value or avoid those patterns.
- **Do not use Claude-specific fields or scripts**: no `claude -p`, no `~/.claude/skills`, no `allowed-tools`/`compatibility` frontmatter. This copy's scripts already target DSH.
- **Model calls in scripts**: `run_eval.py`, `improve_description.py`, `run_loop.py` invoke `dsh --profile headless --json -` and parse its NDJSON events (`tool_call`, `final`, `error`). They reuse saved credentials via the overlay described above. On Windows they use thread-read pipes and `taskkill /T /F` instead of `select`/`os.kill`, and all file I/O is UTF-8 — don't reintroduce locale-default `open()`/`read_text()` or `nohup ... &`.
- **Subagents**: use the `subagent` tool (or `subagent_fork`). Each call returns a final report, not a live transcript; so the prompt must name the exact output directory and ask the worker to save files there itself. Up to 8 may run at once.
- **Timing/tokens**: if the runtime doesn't report them, record only wall-clock seconds in `timing.json`; missing values aggregate as 0 and must not be fabricated.
- **Windows paths**: `python` may not be on PATH in a DSH bash session; use the absolute interpreter path when needed. Viewer server mode should be started through DSH background jobs rather than POSIX `nohup`.

---

## Reference files

The `agents/` directory contains instructions for specialized subagents. Read them when you need to spawn the relevant subagent.

- `agents/grader.md` — How to evaluate assertions against outputs
- `agents/comparator.md` — How to do blind A/B comparison between two outputs
- `agents/analyzer.md` — How to analyze why one version beat another

The `references/` directory has additional documentation:
- `references/schemas.md` — JSON structures for evals.json, grading.json, benchmark.json, etc.

---

Core loop, for emphasis:

- Figure out what the skill is about
- Draft or edit the skill
- Run DSH agents with access to the skill on test prompts
- With the user, evaluate the outputs: create `benchmark.json`, run `eval-viewer/generate_review.py` to review, run quantitative evals
- Repeat until you and the user are satisfied
- Package/share the final skill
