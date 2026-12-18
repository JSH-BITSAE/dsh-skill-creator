# DSH skill-creator

> 非官方项目，由社区成员独立开发和维护，与 DeepSeek 官方无关。

Anthropic 官方 [`skill-creator`](https://github.com/anthropics/skills/tree/main/skills/skill-creator) 的 DeepSeek Harness（DSH）适配版：教智能体创建、改进和评测 DSH 技能，全部模型调用走 DSH 自己的 `headless` 运行方式。

## 能做什么

- **从零写一个 DSH 技能**：调研需求、写 `SKILL.md`（DSH 的 `name`、`description`、`whenToUse` 规则）、拆分 `references/`、`scripts/`、`assets/`，以及设计测试用例。
- **真实触发评测**：`scripts/run_eval.py` 对每条查询启动一个 `dsh --profile headless --json` 进程，在临时项目的 `.dsh/skills/` 下放入只待测的描述，检测智能体的首次工具决策是否加载了该技能。
- **优化触发描述**：`scripts/run_loop.py` 自动划分训练集/留出集，评估当前 `description`，根据失败样例让模型提出新描述并反复验证，按留出集得分选出最佳版本，并生成可视化报告。
- **DSH 规则校验**：`scripts/quick_validate.py` 检查 frontmatter 字段、kebab-case 名称与目录一致性、调用布尔值、描述长度等 DSH 实际解析约束。
- **A/B 评测与查看器**：`SKILL.md` 给出用 DSH `subagent` 做带技能/不带技能对照的流程，附带评分、对比、分析子代理说明，以及本地或静态 HTML 评测查看器。

## 相对上游的改动

| 方面 | 上游（Claude Code 版） | 本仓库（DSH 版） |
|---|---|---|
| 模型调用 | `claude -p` | `dsh --profile headless --json -`，经临时 `--patch` 复用 DSH 已保存的凭据 |
| 触发评测 | 在 `.claude/commands/` 写入命令文件 | 在临时项目的 `.dsh/skills/<生成名>/SKILL.md` 写入测试技能，读取 headless 的 NDJSON 事件 |
| 描述优化 | `--model` 必填，1024 字符上限 | `--model provider/model` 可选，按 DSH 目录默认 500 字符的显示上限优化 |
| 校验规则 | Anthropic Agent Skills frontmatter | DSH 的六个字段、kebab-case 与目录名一致等约束 |
| Windows / 中文 | 部分读写未指定编码，依赖 `select`/`os.kill` | 全部 UTF-8 文件 I/O，线程读取管道，`taskkill /T /F` 结束进程树 |
| 文档与界面文案 | Claude Code / Claude.ai / Cowork | DSH 技能根、子代理、后台任务、静态查看器；界面文案同步改为 DSH |

完整改动清单见 [`DSH-ADAPTATION.md`](DSH-ADAPTATION.md)。

## 仓库结构

仓库根目录就是技能目录本身（`SKILL.md` 在根目录）。

```
.
├── SKILL.md                 # 技能正文：创建、A/B 评测、描述优化流程与 DSH 运行说明
├── DSH-ADAPTATION.md        # 相对上游的改动记录
├── LICENSE.txt              # Apache License 2.0
├── agents/                  # grader / comparator / analyzer 子代理说明
├── assets/eval_review.html  # 触发评测集的人工审阅模板
├── eval-viewer/             # 本地/静态 HTML 评测查看器
├── references/schemas.md    # 各类 JSON 的结构说明
└── scripts/
    ├── dsh_runtime.py       # DSH 启动器定位、凭据 overlay、headless 文本调用
    ├── run_eval.py          # 真实触发评测
    ├── run_loop.py          # 触发评测 + 描述优化循环
    ├── improve_description.py
    ├── quick_validate.py    # DSH 技能校验
    ├── aggregate_benchmark.py
    ├── generate_report.py
    ├── package_skill.py     # 打成 .skill zip（仅用于分享）
    └── utils.py
```

## 环境要求

- **DSH**：在 `0.3.0-rc.3` 上验证；依赖随 DSH 提供的 `headless` 与 `skill-filesystem` 能力。
- **Python 3.10+**；校验脚本需要 PyYAML。其余脚本只用标准库。
- **Node.js**：运行 DSH 启动器所需。
- **模型凭据**：脚本只覆盖当前进程的临时 `--patch`，不修改 DSH profile 配置。默认复用运行实例已保存的凭据；若出现 `MISSING_CREDENTIAL`，把 `DSH_HOME` 指向当前 DSH 实例的数据目录（或在脚本参数中传 `--dsh-home`），或在环境中导出 `DEEPSEEK_API_KEY`。默认模型为 headless profile 的默认模型（DSH 0.3.0 默认配置为 `deepseek-official/deepseek-flash`），可用 `--model provider/model` 覆盖。

## 安装

DSH 以目录形式发现技能：`<root>/<name>/SKILL.md`，目录名必须与 frontmatter 的 `name` 一致（`skill-creator`）。克隆时把目标目录命名为 `skill-creator`。

安装到用户级技能根（所有项目可用）：

```bash
git clone https://github.com/JSH-BITSAE/dsh-skill-creator.git "$DSH_HOME/skills/skill-creator"
```

PowerShell 等价写法：

```powershell
git clone https://github.com/JSH-BITSAE/dsh-skill-creator.git "$env:DSH_HOME\skills\skill-creator"
```

只安装到某个项目（项目根目录下执行）：

```bash
git clone https://github.com/JSH-BITSAE/dsh-skill-creator.git .dsh/skills/skill-creator
```

也可以直接复制本目录并命名为 `skill-creator`，放到 `$DSH_HOME/skills/` 或项目 `.dsh/skills/`。目录已存在时先备份或移除，不要直接覆盖。

安装后在技能目录中应能看到 `skill-creator`；用 `skill` 工具加载或输入 `/skill-creator` 即可验证。本仓库是纯技能目录，不是 DSH 插件 bundle，不需要走 `dsh plugin add`。

## 使用

- 直接对智能体说“帮我写一个技能”“把这个流程做成技能”，或点名 `skill-creator` / `/skill-creator`。
- 校验某个技能目录：

  ```bash
  python scripts/quick_validate.py <skill-directory>
  ```

- 跑描述优化循环（在本技能目录下执行；`--model` 可省略）：

  ```bash
  python -m scripts.run_loop \
    --eval-set <path-to-trigger-eval.json> \
    --skill-path <path-to-skill> \
    --model deepseek-official/deepseek-flash \
    --max-iterations 5 --verbose
  ```

  每条查询默认跑 3 次真实 DSH headless 智能体调用，完整一轮成本不低；第一次可加 `--runs-per-query 1 --max-iterations 1` 做冒烟。也可只跑一次触发评测：

  ```bash
  python -m scripts.run_eval --eval-set <path-to-eval-set.json> --skill-path <path-to-skill> --runs-per-query 1 --verbose
  ```

详细流程与参数见 [`SKILL.md`](SKILL.md)。

## 安全边界

- 触发评测与描述优化都会启动真实的 DSH headless 智能体并消耗模型额度；触发评测在得到首次工具决策后立即结束子进程树，不执行被测任务。
- 凭据 overlay 只写到临时文件并在进程退出时清理，不写入仓库、不打印 token，也不改动用户的 DSH profile。
- 本仓库不调用 Claude Code，不需要 Anthropic API key。

## 许可

[Apache License 2.0](LICENSE.txt)。

上游来源：[`anthropics/skills`](https://github.com/anthropics/skills) 的 `skill-creator`（提交 `c82f95bc9d46711013adb11f692bcd915f559ce0`，`Copyright 2026 Anthropic, PBC`，Apache-2.0）。本仓库的 DSH 适配修改同样以 Apache-2.0 提供，修改内容记录在 [`DSH-ADAPTATION.md`](DSH-ADAPTATION.md)。原 `LICENSE.txt` 保留未改。
