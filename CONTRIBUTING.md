# Contributing to agent-postmortem

Thanks for helping make AI coding logs reviewable without hallucinated summaries.

## Ground Rules

- Follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- Never commit real session logs, secrets, tokens, private paths, names, emails, or employer/internal project details.
- Use synthetic or fully redacted samples only. Demo data lives in `examples/demo_sessions/`.
- Be honest about adapter status: verified on real logs, partial, or stub. Do not overclaim.
- Keep changes small, focused, and tested. One concern per pull request is easier to review.

## Ways to Contribute

1. Community CLI adapters (most wanted)
2. Bug reports with a synthetic reproduction
3. Redaction and privacy improvements
4. Workbench and setup wizard fixes
5. Documentation: methodology notes, adapter status, examples
6. Tests for `tests/test_pipeline.py`

## Setup

Prerequisites: Python 3.10+ (stdlib only). The default branch is `main`.

```bash
git clone https://github.com/pedrofernando0/agent-postmortem.git
cd agent-postmortem
python3 scripts/setup.py --demo
python3 -m unittest discover -s tests -v
python3 scripts/privacy_audit.py
```

Fork `pedrofernando0/agent-postmortem` if you want to open a PR. The demo uses synthetic logs and is safe to run anywhere.

Start from `audit.config.example.json` for a hand-edited config. `audit.config.json` and `audit.config.demo.json` are git-ignored; never commit them.

## Run the Demo

```bash
python3 scripts/setup.py --demo
xdg-open examples/demo_workbench.html
```

On macOS, use `open` instead of `xdg-open`. Demo rules: `examples/demo_rules/AGENTS.md`. Demo decisions: `examples/demo_decisions_catalog.json`.

## Adding a CLI Adapter

Use `.github/ISSUE_TEMPLATE/cli_adapter.md` to propose one, then open a pull request when you have a working parser.

An adapter pull request should include:

- Where the CLI stores sessions (paths relative to a home or project folder, no personal username examples)
- File format: JSONL, JSON, or Markdown, with the key fields for role, content, tool calls, timestamps, and session/subagent ids
- How subagents or side tasks appear, if at all
- A small synthetic sample session under `examples/` or in tests (invented content only)
- Parser code wired into the `pipeline/` flow (`pipeline/01_discover_snapshot.py` through `pipeline/07_build_workbench.py`, including `pipeline/06b_apply_pass2_and_brief_catalog.py`)
- A test that parses the synthetic sample and checks normalized output
- A status row update in `docs/cli-adapters.md` with honest wording

Status vocabulary used in `docs/cli-adapters.md`:

- Verified: tested end to end on real logs from that CLI (redacted before sharing)
- Partial: parser works on samples, end-to-end flow not yet proven on real logs
- Generic / stub: generic JSONL or Markdown handling only, CLI-specific quirks not handled
- Community-extensible: designed so the community can add and test it

Current verified adapters: Claude Code JSONL and Antigravity / AGY JSONL. Codex CLI, OpenCode, Cursor, Gemini CLI, and Aider are generic or community-extensible until someone contributes samples and tests. See `docs/cli-adapters.md`.

## Privacy Rules for Contributions

- Run `python3 scripts/privacy_audit.py` before every commit that touches examples, docs, or fixtures.
- Replace real names, emails, hosts, and paths with placeholders such as `<you>`, `<repo>`, `/path/to/session`.
- If you found a secret in a log, do not paste it into an issue or pull request. Report it privately. See `SECURITY.md`.
- Redaction helps, never replaces judgment. Read your diff before you push.

## Pull Request Checklist

- [ ] Change is focused and described in plain language
- [ ] Tests added or updated in `tests/test_pipeline.py` (or explain why not)
- [ ] `python3 -m unittest discover -s tests -v` passes
- [ ] `python3 scripts/privacy_audit.py` passes with no findings on your change
- [ ] No real logs, secrets, personal data, or local config files in the diff
- [ ] Docs updated (`README.md`, `docs/methodology.md`, or `docs/cli-adapters.md`) when behavior or status changes
- [ ] Adapter status claims match evidence in the pull request

## Reporting Bugs

Use `.github/ISSUE_TEMPLATE/bug_report.md`. Include:

- CLI and version, adapter type
- Command you ran and what happened
- A synthetic or fully redacted minimal session that reproduces it
- Steps to reproduce, expected result, actual result

Do not attach raw real logs to a public issue.

## Security Reports

Do not open a public security issue. Follow `SECURITY.md`.

## Style

- Clear, short sentences. No hype.
- Match the surrounding code and docs style.
- Dates in `DD/MM/YYYY` format in docs and changelog entries.
- Code comments concise: explain why, not what.
