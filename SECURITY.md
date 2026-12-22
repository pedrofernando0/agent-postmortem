# Security Policy

## Supported Versions

agent-postmortem is pre-release. Security fixes land on the `main` branch, the default branch. There is no stable release branch yet.

| Version | Supported |
| --- | --- |
| Main branch (pre-release) | Yes |
| Older forks | No, fix upstream first |

## Reporting a Vulnerability

Report privately. Do not open a public issue, pull request, or discussion with exploit details, secrets, or real session logs.

Use one of these private channels:

- GitHub private vulnerability reporting on the repository, if enabled: use the Security tab and "Report a vulnerability"
- Otherwise, contact the maintainer via GitHub private vulnerability reporting on `https://github.com/pedrofernando0/agent-postmortem/security`

Do not publish a personal email address or real log excerpts in public vulnerability reports.

Include in your report:

- Affected component (`pipeline/`, `scripts/`, `templates/`, or a specific file)
- Steps to reproduce with synthetic data only
- Impact: secret leakage, data exposure, unsafe HTML/JS execution, path handling, or other
- Suggested fix, if you have one

Do not attach real session logs. Redact secrets and personal data first, or describe the pattern without the secret value.

## Response Expectations

- Acknowledgement target: within 7 days
- Fix or mitigation target: depends on severity and maintainer availability; pre-release software has no service-level guarantee
- Credit: reporters who want credit are named in `CHANGELOG.md` with permission, using a handle they choose

## Privacy Model

agent-postmortem is local-first:

- Pipeline scripts run locally. The workbench in `templates/workbench.html` is a single offline HTML file opened via `file://`, with zero network calls by design.
- Raw logs, snapshots under `data/` and `runs/`, and local configs such as `audit.config.json` are git-ignored and must never be committed.
- Redaction in the chunking step removes common secret and PII patterns before extraction. Redaction helps, never replaces judgment. It is pattern-based and will miss novel formats.
- `scripts/privacy_audit.py` scans for secret and PII patterns. Run it before publishing a fork, a workbench, or any example derived from real logs.

Treat any generated workbench or catalog from real logs as sensitive until you have reviewed it. It can quote source excerpts verbatim by design.

## Scope

In scope:

- Secret or PII leakage through pipeline output, workbench rendering, or exports
- Unsafe handling of untrusted log content in `templates/workbench.html` or `templates/setup_wizard.html` (for example, script injection through a finding excerpt)
- Path traversal or unsafe file writes in `scripts/setup.py` or `pipeline/` steps
- Redaction bypasses for common, documented token/key formats

Out of scope:

- Issues in third-party CLIs that produced the logs
- Costs or quality issues from an LLM used in Pass 1 or Pass 2
- Social engineering, physical attacks, or attacks on the reporter's own machine

## Disclosure

Coordinated disclosure is appreciated. Do not publish details until a fix or mitigation is available, or until 90 days have passed since a complete report, whichever comes first.
