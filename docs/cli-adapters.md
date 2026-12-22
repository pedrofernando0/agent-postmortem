# CLI Adapters

Status per AI coding CLI: what is verified on real logs, what is generic, and what the community can extend.

Honesty rule: "verified" means tested end to end on real logs from that CLI (redacted before sharing), through snapshot, redaction/chunking, Pass 1, Pass 2, and the workbench. Anything else is labeled honestly below. Never overclaim an adapter.

Repository layout for adapters: `pipeline/01_discover_snapshot.py` through `pipeline/07_build_workbench.py` (including `pipeline/06b_apply_pass2_and_brief_catalog.py` between 06 and 07), config in `audit.config.example.json`, setup in `scripts/setup.py` and `templates/setup_wizard.html`, tests in `tests/test_pipeline.py`, demo data in `examples/demo_sessions/`. Prerequisites: Python 3.10+ (stdlib only).

## Status Table

| CLI | Format | Status | Notes |
| --- | --- | --- | --- |
| Claude Code | JSONL | Verified on real logs | End-to-end dogfood run completed (see benchmark in `README.md`) |
| Antigravity / AGY | JSONL | Verified on real logs | End-to-end dogfood run completed (see benchmark in `README.md`) |
| Codex CLI | JSONL / JSON (varies) | Generic / community-extensible | Generic JSONL handling; CLI-specific fields need samples and tests |
| OpenCode | JSONL / JSON (varies) | Generic / community-extensible | Generic handling; storage layout and fields need confirmation |
| Cursor | JSONL / export formats (varies) | Generic / community-extensible | Session storage varies by version; needs samples |
| Gemini CLI | JSONL / Markdown (varies) | Generic / community-extensible | Generic handling; needs samples and field mapping |
| Aider | Markdown / chat history files | Generic / community-extensible | Markdown path exists; Aider-specific parsing needs samples |
| Generic | JSONL / Markdown | Generic | Fallback for unknown CLIs with line-delimited or Markdown logs |

"Varies" means the on-disk session format differs by CLI version or export path. Treat generic rows as a starting point for parsing, not a proven pipeline.

## Verified Adapters

### Claude Code (JSONL)

- Status: Verified on real logs
- Input: JSONL transcripts, including subagent transcripts stored alongside main sessions
- Pipeline fit: discovery, normalization, redaction/chunking, Pass 1 verbatim extraction, Pass 2 audit, and workbench build all exercised in the anonymized 21/12/2026 dogfood run
- Caveats: file layout and internal fields can change between Claude Code versions. If a run produces empty chunks, check the version's transcript shape against `tests/test_pipeline.py` fixtures first

### Antigravity / AGY (JSONL)

- Status: Verified on real logs
- Input: JSONL transcripts from AGY sessions, including subagents
- Pipeline fit: same end-to-end dogfood run (2 CLIs total, 150 transcripts)
- Caveats: treat AGY as the less-documented of the two verified adapters. Field names may differ from Claude Code JSONL; normalization belongs in the adapter layer, not in Pass 1 prompts

## Generic and Community-Extensible Adapters

These CLIs are explicit contribution targets. A generic JSONL/Markdown reader can often normalize a session well enough to chunk and extract, but role names, tool-call shapes, subagent storage, and redaction edge cases differ per CLI. Until a contributor lands samples and tests, call the status what it is.

### Codex CLI

- Status: Generic / community-extensible
- Needed: stable session locations, record schema (role/content/tool fields), how subagents or threads appear
- First PR goal: synthetic sample session plus parser test, then a redacted real-log end-to-end run

### OpenCode

- Status: Generic / community-extensible
- Needed: storage layout (project-local vs global), export format, session and subagent ids

### Cursor

- Status: Generic / community-extensible
- Needed: where chat/agent sessions persist per version, export shape, composer vs agent transcript differences

### Gemini CLI

- Status: Generic / community-extensible
- Needed: session file locations, JSONL or Markdown shape, tool-result representation

### Aider

- Status: Generic / community-extensible
- Needed: chat history file locations and Markdown conventions, edit-block representation, repo-map noise handling

### Generic JSONL / Markdown

- Status: Generic fallback
- Use when: a CLI stores one message per line, or a readable Markdown transcript
- Limits: custom fields are ignored unless mapped; subagent structure may flatten into the main transcript

## How the Pipeline Uses an Adapter

```mermaid
flowchart LR
    A["Snapshot"] --> B["Redact and Chunk"]
    B --> C["Verbatim Pass 1"]
    C --> D["Adversarial Pass 2"]
    D --> E["Human Decision Workbench"]
    E --> F["Agent Applies Approved JSON"]
```

Adapter responsibilities sit in the first two stages:

1. Discover: find files for the CLI from `audit.config.json` paths
2. Snapshot: copy raw files unchanged into `data/` or `runs/` (git-ignored)
3. Normalize: map records to the shared text stream with role, content, tool calls, and ids preserved
4. Hand off: redaction and chunking (`<= 45 KB`) run the same way for every CLI

Pass 1, Pass 2, the catalog, and `templates/workbench.html` are CLI-agnostic once normalization is done.

## Adding an Adapter

1. Open `.github/ISSUE_TEMPLATE/cli_adapter.md` with format notes (no real logs, no personal paths; use `/path/to/sessions/` style placeholders).
2. Add a small synthetic sample session. Invented content only. See `examples/demo_sessions/` for the expected shape.
3. Wire discovery and normalization into the `pipeline/` flow.
4. Add a test in `tests/test_pipeline.py` style that parses the synthetic sample.
5. Run `python3 scripts/privacy_audit.py` on the sample and `python3 -m unittest discover -s tests -v`.
6. Update the status table above with honest wording: verified, partial, or generic/stub, plus what was actually tested.

Reviewers will push back on status claims without evidence. That is intentional.

## Selecting an Adapter in Config

Start from `audit.config.example.json`, or generate a config with `python3 scripts/setup.py` (add `--demo` for synthetic data) or `templates/setup_wizard.html` (offline, English / pt-BR). `audit.config.json` is git-ignored and may contain local paths; never commit it.

## Privacy Notes for Adapter Contributors

- Run `scripts/privacy_audit.py` before committing samples.
- Replace names, emails, hosts, and paths with placeholders such as `<you>` and `<repo>`.
- Real logs stay out of the repository, including under `examples/`. That folder holds synthetic demo data only.
- If a CLI embeds credentials in headers or URLs inside transcripts, note the pattern for redaction without posting real values. Report active secrets privately per `SECURITY.md`.
