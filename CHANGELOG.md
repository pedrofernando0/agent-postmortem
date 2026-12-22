# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html) once a first tagged release exists. Until then, changes land on the main branch and are listed under Unreleased.

Dates below use `DD/MM/YYYY` format.

## [Unreleased]

### Added

- Initial open-source packaging for `agent-postmortem`: `README.md`, `README.pt-BR.md`, `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, and `.gitignore`.
- GitHub issue templates: `.github/ISSUE_TEMPLATE/bug_report.md` and `.github/ISSUE_TEMPLATE/cli_adapter.md`.
- Documentation: `docs/methodology.md` (pipeline passes, verbatim verification, adversarial audit, decision workbench) and `docs/cli-adapters.md` (verified vs generic/community-extensible adapters).
- Repository layout documented in both READMEs: `audit.config.example.json`, `scripts/setup.py` (interactive wizard, `--demo` supported), `scripts/privacy_audit.py` (secret/PII scanner), `templates/setup_wizard.html`, `templates/workbench.html`, `pipeline/01_discover_snapshot.py` through `pipeline/07_build_workbench.py`, including `pipeline/06b_apply_pass2_and_brief_catalog.py`, `pipeline/optional_triage.md`, `examples/demo_sessions/`, `examples/demo_rules/AGENTS.md`, `examples/demo_decisions_catalog.json`, `examples/demo_workbench.html`, and `tests/test_pipeline.py`.

### Notes

- Verified on real logs: Claude Code JSONL and Antigravity / AGY JSONL.
- Generic or community-extensible: Codex CLI, OpenCode, Cursor, Gemini CLI, Aider, and generic JSONL/Markdown. See `docs/cli-adapters.md` for honest per-CLI status.
- Anonymized dogfood benchmark from 21/12/2026 documented in `README.md` and `README.pt-BR.md`: 150 transcripts (20 main sessions + 130 subagents) across 2 CLIs, 147.7 MB raw logs reduced to 2.76 MB in 79 chunks (`<= 45 KB` each), 994 Pass 1 proposed (993 verified verbatim, 1 quarantined), and a Pass 2 Angle A audit (46 batches) that rejected 344, downgraded 412, marked 48 duplicates, kept 186 unchanged by Pass 2, and left 3 unreviewed (kept by default): 344 + 412 + 48 + 186 + 3 = 993. Surviving overall: 601 (186 + 412 + 3; effective severity 65 high, 116 medium, 420 low). An independent review on top caught 20 extra false positives and 12 missed or underweighted issues. The benchmark predates the generalized published scripts.

## [0.1.0] - 21/12/2026

First public release.

### Added

- Pipeline and templates as documented in the Unreleased section above.

[Unreleased]: https://github.com/pedrofernando0/agent-postmortem/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pedrofernando0/agent-postmortem/releases/tag/v0.1.0
