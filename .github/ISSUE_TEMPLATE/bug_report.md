---
name: Bug report
about: Report a reproducible problem with synthetic or redacted data only
title: "[Bug]: "
labels: bug
assignees: ""
---

## Summary

What broke, in one or two sentences.

## Environment

- agent-postmortem branch or version:
- Python version:
- Operating system:
- CLI that produced the logs (Claude Code, AGY/Antigravity, Codex, OpenCode, Cursor, Gemini CLI, Aider, generic):
- Adapter status from `docs/cli-adapters.md` (verified, partial, generic/stub):

## Steps to Reproduce

Use a synthetic session in `examples/demo_sessions/` style, or a fully redacted minimal session. Steps:

1.
2.
3.

Command(s) run:

```bash
#
```

## Expected Result

What should have happened.

## Actual Result

What happened instead. Paste short error output only. Redact paths, names, emails, and secrets.

## Minimal Sample

Attach or inline the smallest synthetic/redacted session that reproduces the problem. Do not attach real logs.

- [ ] I confirm this sample contains no real session logs, secrets, tokens, personal data, or private paths.
- [ ] I ran `python3 scripts/privacy_audit.py` on the sample folder or confirmed it is synthetic.
- [ ] Python 3.10+ (stdlib only) environment confirmed.

## Logs and Screenshots

Short, redacted excerpts only. Screenshots of `templates/workbench.html` or `templates/setup_wizard.html` are fine if they contain no private data.

## Additional Context

Anything else that helps: config keys you changed (values redacted), chunk size, pass that failed (snapshot, redact/chunk, Pass 1, Pass 2, catalog, workbench).
