# agent-postmortem

Your AI coding agent keeps making the same mistakes. Reading 150 MB of logs by hand is impossible; asking an LLM to summarize them hallucinates.

agent-postmortem turns messy local AI coding CLI logs into evidence-verified decisions. Every finding quotes the exact line it came from. A second, adversarial pass tries to reject it. You decide in an offline workbench. Only your approved decisions go back to your agent.

[![agent-postmortem: evidence-verified decisions from AI coding logs. Click to watch the 20-second demo.](docs/assets/social_preview.png)](https://github.com/pedrofernando0/agent-postmortem/releases/download/v0.1.0/demo_workbench.mp4)

[Watch the 20-second demo (MP4, attached to release v0.1.0)](https://github.com/pedrofernando0/agent-postmortem/releases/download/v0.1.0/demo_workbench.mp4) · [Full-size workbench screenshot](docs/assets/demo_workbench.png)

The video `demo_workbench.mp4` is attached to release `v0.1.0`.

*Demo workbench from synthetic logs in `examples/demo_sessions/`. Real runs stay local in `data/` and `runs/`.*

## Why

AI coding CLIs save long session logs: prompts, tool calls, retries, dead ends, files read, errors ignored. Useful lessons are buried in there. Summaries sound plausible and invent details. Raw logs are too big to review.

Fixed summaries are the problem. agent-postmortem keeps the chain from claim to source:

1. Snapshot the raw logs locally, unchanged.
2. Redact secrets and personal data, then split into small chunks.
3. Extract findings with a literal verbatim excerpt for each one. No excerpt, no finding.
4. Audit findings adversarially: reject weak claims, downgrade severity, merge duplicates.
5. Review conflicts and dependencies in a standalone HTML workbench.
6. Export approved decisions as JSON and hand it back to your agent.

## Pipeline

```mermaid
flowchart LR
    A["Snapshot"] --> B["Redact and Chunk"]
    B --> C["Verbatim Pass 1"]
    C --> D["Adversarial Pass 2"]
    D --> E["Human Decision Workbench"]
    E --> F["Agent Applies Approved JSON"]
```

Pipeline scripts live in `pipeline/`:

- `pipeline/01_discover_snapshot.py` (discover and snapshot)
- `pipeline/02_normalize_redact_chunk.py` (normalize, redact, chunk)
- `pipeline/03_snapshot_rules.py` (freeze rules into a snapshot)
- `pipeline/04_build_briefs.py` (build extraction briefs)
- `pipeline/05_validate_verbatim.py` (verbatim validation)
- `pipeline/06_aggregate_and_adversarial.py` (aggregate and adversarial Pass 2)
- `pipeline/06b_apply_pass2_and_brief_catalog.py` (apply Pass 2 Angle A verdicts `keep|downgrade|reject|duplicate|unreviewed`, produce `pass2_consolidated.json`, generate the catalog-authoring brief for your agent, and validate the catalog JSON schema with `--validate-catalog`)
- `pipeline/07_build_workbench.py` (build the workbench)

Run them in numeric order; see [docs/methodology.md](docs/methodology.md).

Optional triage notes: `pipeline/optional_triage.md`.

## Quickstart

Prerequisites: Python 3.10+ (stdlib only). No extra packages to install.

Run the demo first. It uses synthetic logs in `examples/demo_sessions/`. Nothing leaves your machine.

```bash
python3 scripts/setup.py --demo
python3 -m unittest discover -s tests -v
xdg-open examples/demo_workbench.html
```

On macOS, replace `xdg-open` with `open`. The demo workbench is `examples/demo_workbench.html`. Demo rules are in `examples/demo_rules/AGENTS.md`. Demo decisions are in `examples/demo_decisions_catalog.json`.

Three commands, zero risk: the demo never touches your real logs.

## Interactive Setup

Two ways to configure a run:

- CLI wizard: `python3 scripts/setup.py` walks you through project name, output language, privacy tier, date format, which CLIs to use, pain points, audit backend, redaction options, and rules files. It does not prompt for chunk size; the generated `audit.config.json` carries the default chunking setting (`max_chars`: 45000), which you can edit by hand. It writes `audit.config.json`. Use `--demo` for the synthetic demo config: `python3 scripts/setup.py --demo`.
- Web wizard: open `templates/setup_wizard.html` in a browser. It works offline (English / pt-BR) and generates the same config JSON. Copy the output to `audit.config.json`.

Start from `audit.config.example.json` if you prefer to edit by hand. Never commit `audit.config.json`; it is git-ignored and may contain local paths.

Before a run, check your config and inputs:

```bash
python3 scripts/privacy_audit.py
python3 scripts/privacy_audit.py --help
```

`scripts/privacy_audit.py` scans for secrets and PII patterns. Run it before you publish anything, push a fork, or share a workbench.

## Supported CLIs

Verified on real logs:

- Claude Code (JSONL)
- Antigravity / AGY (JSONL)

Generic or community-extensible adapters:

- Codex CLI
- OpenCode
- Cursor
- Gemini CLI
- Aider
- Generic JSONL / Markdown

Honest status matters. Adapters beyond the verified two are parsers to extend, not proven pipelines. See [docs/cli-adapters.md](docs/cli-adapters.md) for format notes, status per CLI, and how to add an adapter.

## Real Dogfood Benchmark

Anonymized run from 21/12/2026 on a personal machine. No project name, employer, or user name is included. Numbers below come from that run's logs.

| Metric | Result |
| --- | --- |
| Main sessions + subagents | 20 + 130 = 150 transcripts |
| CLIs involved | 2 |
| Raw logs | 147.7 MB |
| Normalized and redacted | 2.76 MB in 79 chunks (`<= 45 KB` each) |
| Pass 1 proposed | 994 (993 verified verbatim, 1 quarantined) |
| Pass 1 verbatim verification | 99.9% verified verbatim, 1 quarantined |
| Pass 2 Angle A batches | 46 |
| Pass 2 Angle A rejected | 344 findings |
| Pass 2 Angle A downgraded | 412 findings |
| Pass 2 Angle A duplicates | 48 findings |
| Pass 2 Angle A kept unchanged | 186 findings |
| Pass 2 Angle A unreviewed (kept by default) | 3 findings |
| Surviving overall after severity re-weighting | 601 (186 + 412 + 3; effective severity: 65 high, 116 medium, 420 low) |
| Independent review extra false positives caught | 20 |
| Independent review missed / underweighted issues found | 12 |

Pass 2 Angle A verdicts add up: 344 + 412 + 48 + 186 + 3 = 993 verified Pass 1 findings. Surviving overall is 186 + 412 + 3 = 601.

The anonymized 21/12/2026 dogfood benchmark predates the generalized published scripts in `pipeline/` (including `pipeline/06b_apply_pass2_and_brief_catalog.py`). Treat the numbers as a record of that run, not as output of the current scripts word for word.

An independent review on top of Pass 2 caught 20 extra false positives and 12 missed or underweighted issues.

Output: a standalone offline single-file HTML decision workbench (`file://`, zero network) with conflict and dependency warnings, keyboard shortcuts, before/after comparison, and JSON export back to your AI agent.

The lesson from Pass 2 is blunt: most first-pass findings should not survive. Rejection and downgrading are features, not failures.

## How a Run Works

1. Discover and snapshot session files into `data/` or `runs/` (both git-ignored).
2. Normalize to text, redact secrets/PII, chunk to `<= 45 KB`.
3. Pass 1 extracts candidate findings, each with a literal excerpt. Matching accepts an exact match or a whitespace-normalized match against the source chunk; excerpts that match in neither form are quarantined. `pipeline/04_build_briefs.py` writes `runs/queue_pass1.tsv`, which lists each job with its brief path, chunk path, output path, and a ready-to-run `validator_cmd` for `pipeline/05_validate_verbatim.py`; run that command instead of typing placeholder paths.
4. Pass 2 re-reads candidates adversarially in batches. It rejects, downgrades, or marks duplicates.
5. `pipeline/06b_apply_pass2_and_brief_catalog.py` applies the Pass 2 Angle A verdicts (`keep|downgrade|reject|duplicate|unreviewed`) to produce `pass2_consolidated.json`, generates the catalog-authoring brief for your agent, and validates the catalog JSON schema with `--validate-catalog`. Build the decisions catalog from that brief (`examples/demo_decisions_catalog.json` shows the shape).
6. Render `templates/workbench.html` filled with your catalog to `runs/workbench.html` (not a workbench file in the repo root): approve, reject, or edit each decision. Export approved JSON. Example: `python3 pipeline/07_build_workbench.py --catalog runs/catalog.json --template templates/workbench.html --output runs/workbench.html`.
7. Give that JSON to your agent with clear instructions to apply only approved changes.

Full detail: [docs/methodology.md](docs/methodology.md).

## Privacy Guarantee

Local-first. Zero telemetry. Redaction helps, never replaces judgment.

- No network calls in the pipeline or the workbench. The workbench opens via `file://`.
- Raw logs, snapshots, runs, and real configs stay out of git (see `.gitignore`).
- Redaction removes common secret and PII patterns before Pass 1. It cannot catch everything. Read chunks before you share them.
- Run `scripts/privacy_audit.py` before publishing. If in doubt, do not publish the run.
- Synthetic demo data in `examples/` is safe to share. Your real `data/` and `runs/` are not.

## Repository Layout

- `README.md`, `README.pt-BR.md`
- `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, `.gitignore`
- `.github/ISSUE_TEMPLATE/bug_report.md`, `.github/ISSUE_TEMPLATE/cli_adapter.md`
- `audit.config.example.json`
- `scripts/setup.py`, `scripts/privacy_audit.py`
- `templates/setup_wizard.html`, `templates/workbench.html`
- `pipeline/01_discover_snapshot.py` through `pipeline/07_build_workbench.py`, including `pipeline/06b_apply_pass2_and_brief_catalog.py` between `06_aggregate_and_adversarial.py` and `07_build_workbench.py`
- `pipeline/optional_triage.md`
- `examples/demo_sessions/`, `examples/demo_rules/AGENTS.md`, `examples/demo_decisions_catalog.json`, `examples/demo_workbench.html`
- `tests/test_pipeline.py`
- `docs/methodology.md`, `docs/cli-adapters.md`

## Roadmap

- [ ] Harden generic adapters (Codex, OpenCode, Cursor, Gemini CLI, Aider) with community sample logs and tests
- [ ] Add adapter conformance fixtures: one small synthetic session per CLI
- [ ] Improve redaction patterns and add a pre-push privacy check
- [ ] Workbench polish: filters, saved views, conflict graph view
- [ ] Config presets per CLI in `audit.config.example.json`

## Contributing

Contributions are welcome, especially community CLI adapters.

Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Open a bug with `.github/ISSUE_TEMPLATE/bug_report.md`. Propose an adapter with `.github/ISSUE_TEMPLATE/cli_adapter.md`.

Adapter PRs help most when they include:

- A small synthetic or fully redacted sample session (no real logs, no secrets, no private paths)
- Format notes: file locations, JSONL/Markdown shape, role fields, tool-call fields
- A test in `tests/test_pipeline.py` style that proves parsing works
- Honest status wording: verified, partial, or stub

Please follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Report security issues privately per [SECURITY.md](SECURITY.md). Never open a public issue with secrets or real session logs.

## License

MIT. See [LICENSE](LICENSE). Copyright (c) 2026 agent-postmortem contributors.

## Docs

- [Methodology](docs/methodology.md): passes, verification, quarantine rules, decision catalog
- [CLI Adapters](docs/cli-adapters.md): supported formats and how to add one
