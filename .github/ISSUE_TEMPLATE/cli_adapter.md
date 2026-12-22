---
name: CLI adapter proposal
about: Propose or contribute support for a new AI coding CLI log format
title: "[CLI Adapter]: "
labels: cli-adapter, enhancement
assignees: ""
---

## CLI Name and Version

- CLI name:
- Version tested:
- Log format: JSONL / JSON / Markdown / other:
- Link to CLI documentation for session storage, if public:

## Where Sessions Live

Describe default session locations with placeholders only. No personal usernames or home paths.

Example shape (adapt to your CLI):

- Main sessions: `/path/to/sessions/`
- Subagents or side tasks: `/path/to/sessions/<session-id>/subagents/` if applicable

## Format Notes

- File extension and encoding:
- One record per line, or pretty-printed JSON?
- Fields for role (user/assistant/system/tool):
- Fields for text content and tool calls:
- Fields for timestamps, session id, subagent id, model:
- How are tool results, errors, and retries represented?
- Any nested or escaped JSON to watch for:

## Sample Session

Provide a small synthetic session (invented content) in a code block, or link a file under `examples/demo_sessions/` in your pull request. Keep it under a few KB if possible.

- [ ] Sample is synthetic or fully redacted. No real logs, secrets, names, emails, or private paths.
- [ ] Sample includes at least: one user turn, one assistant turn, one tool call or tool result, if the CLI has them.

## Proposed Adapter Behavior

- Normalization: how records map to the shared chunk format used by `pipeline/02_normalize_redact_chunk.py`
- Redaction concerns specific to this CLI (known token patterns in headers, URLs with credentials):
- Unknowns and edge cases:

## Status You Are Claiming

Pick one and explain the evidence:

- [ ] Verified on real logs (redacted before sharing): tested end to end through Pass 1, Pass 2, and the workbench
- [ ] Partial: parser works on synthetic samples, end-to-end run not yet proven
- [ ] Generic/stub: generic JSONL/Markdown handling only for now
- [ ] Community-extensible: proposal only, looking for a contributor

## Test Plan

- [ ] Synthetic sample added (path: )
- [ ] Test added or updated in `tests/test_pipeline.py`
- [ ] `python3 -m unittest discover -s tests -v` passes
- [ ] `python3 scripts/privacy_audit.py` passes on the sample
- [ ] `docs/cli-adapters.md` status row drafted for this CLI

## Additional Context

Links, screenshots of the CLI's session folder structure (redacted), or anything that helps a reviewer.
