# Methodology

How agent-postmortem turns local AI coding CLI logs into evidence-verified decisions.

Core rule: a finding without a verifiable source quote does not count. Summaries are cheap. Quotes can be checked.

## Pipeline at a Glance

```mermaid
flowchart LR
    A["Snapshot"] --> B["Redact and Chunk"]
    B --> C["Verbatim Pass 1"]
    C --> D["Adversarial Pass 2"]
    D --> E["Human Decision Workbench"]
    E --> F["Agent Applies Approved JSON"]
```

Prerequisites: Python 3.10+ (stdlib only).

Scripts in order (`pipeline/01_discover_snapshot.py` through `pipeline/07_build_workbench.py`, with `pipeline/06b_apply_pass2_and_brief_catalog.py` between 06 and 07):

| Step | Script | Job |
| --- | --- | --- |
| 01 | `pipeline/01_discover_snapshot.py` | Find session files, snapshot them locally unchanged |
| 02 | `pipeline/02_normalize_redact_chunk.py` | Normalize, redact, chunk to `<= 45 KB` |
| 03 | `pipeline/03_snapshot_rules.py` | Freeze rules files into a snapshot |
| 04 | `pipeline/04_build_briefs.py` | Build Pass 1 extraction briefs (pain-point categories) |
| 05 | `pipeline/05_validate_verbatim.py` | Validate Pass 1 findings: required fields and literal excerpts |
| 06 | `pipeline/06_aggregate_and_adversarial.py` | Aggregate findings, build Pass 2 Angle A adversarial briefs |
| 06b | `pipeline/06b_apply_pass2_and_brief_catalog.py` | Apply Pass 2 Angle A verdicts (`keep|downgrade|reject|duplicate|unreviewed`) to produce `pass2_consolidated.json`, generate the catalog-authoring brief for the user's agent, and validate the catalog JSON schema (`--validate-catalog`) |
| 07 | `pipeline/07_build_workbench.py` | Embed the catalog JSON into the offline workbench template |

Optional: `pipeline/optional_triage.md` for a lighter pre-pass when logs are small.

Setup and privacy helpers live outside `pipeline/`: `scripts/setup.py` (`--demo` supported), `scripts/privacy_audit.py`, `templates/setup_wizard.html`, `templates/workbench.html`, and config starting point `audit.config.example.json`.

## Stage 1: Discover and Snapshot

- Locate session transcripts for the chosen CLI(s) under paths from `audit.config.json`.
- Copy or reference them into a local run folder under `data/` or `runs/` (git-ignored).
- Record counts: main sessions, subagents, total files, raw size in MB.
- Do not edit raw logs. Snapshot first, transform copies.

Output: inventory plus untouched raw snapshot.

## Stage 2: Normalize, Redact, Chunk

- Parse each format into a common text stream (see `docs/cli-adapters.md`).
- Redact common secret and PII patterns: tokens, keys, passwords, emails, and similar. `scripts/privacy_audit.py` uses the same idea as a scanner; run it before sharing anything.
- Split into chunks of `<= 45 KB` so an LLM pass has bounded context and failures stay local.
- Keep a map from chunk id back to source file and offset, so every excerpt can be traced.

Redaction limits, stated plainly:

- Pattern-based. Novel secret formats slip through.
- Redaction helps, never replaces judgment. Read chunks before sharing.
- Real runs stay in `data/` and `runs/`, never in git. Synthetic demo data lives in `examples/demo_sessions/`.

## Stage 3: Pass 1, Verbatim Extraction

Pass 1 asks a model (or a careful human-assisted process) to propose candidate findings from each chunk. Every candidate must include:

- Claim: what happened, in plain language
- Literal verbatim excerpt: an exact substring of the chunk, or a whitespace-normalized match against the chunk (see Verification below)
- Severity suggestion: low, medium, high, or critical, with a reason
- Type: error, repeated mistake, missed check, risky change, good practice worth keeping, or similar

Verification:

- Each excerpt is matched against the source chunk in two accepted forms: an exact substring match, or a match after whitespace normalization (runs of whitespace collapsed to single spaces, edges trimmed). Whitespace differences alone do not quarantine a finding.
- Match in either form: finding enters Pass 2.
- No match in either form: finding is quarantined. It does not enter Pass 2 as fact. Quarantine is a feature; it catches hallucinated quotes that look plausible.
- Partial or fuzzy matches beyond whitespace normalization need human review; do not auto-repair quotes. Re-extract or drop.

Runnable guidance: `pipeline/04_build_briefs.py` writes `runs/queue_pass1.tsv` with each job's brief path, chunk path, output path, and a ready-to-run `validator_cmd` for `pipeline/05_validate_verbatim.py`. Run that command for the job instead of typing placeholder paths.

Why verbatim matters: an LLM summary of 150 MB of logs will invent file names, error messages, and intentions. A verbatim excerpt either exists in the log (exactly or after whitespace normalization) or it does not. That check removes a whole class of errors before judgement starts.

## Stage 4: Pass 2, Adversarial Audit

Pass 2 rereads Pass 1 candidates with the opposite job: try to kill them.

For each batch, the auditor can:

- Reject: claim is unsupported, misquotes context, or describes a non-issue
- Downgrade: real, but severity was inflated
- Mark duplicate: same underlying issue as another finding
- Keep: supported by the excerpt and worth a human decision
- Unreviewed: no verdict returned for that finding; `pipeline/06b_apply_pass2_and_brief_catalog.py` keeps it by default

`pipeline/06b_apply_pass2_and_brief_catalog.py` then applies the Angle A verdicts (`keep|downgrade|reject|duplicate|unreviewed`) to produce `pass2_consolidated.json`, generates the catalog-authoring brief for the user's agent, and validates the catalog JSON schema with `--validate-catalog`.

Rules:

- The excerpt is ground truth. If the claim goes beyond the excerpt, reject or downgrade.
- Context inside the chunk beats the claim's framing.
- Duplicates merge into one catalog entry with all source excerpts linked.
- Severity re-weighting happens here: counts, frequency, and blast radius adjust the Pass 1 suggestion.

An independent review pass (separate reader or separate run) adds value. In the benchmark run it caught 20 extra false positives and 12 missed or underweighted issues. Expect Pass 2 to miss things too. The human workbench is the last gate, not a formality.

## Stage 5: Decisions Catalog

Surviving findings become a catalog. `examples/demo_decisions_catalog.json` shows the shape with synthetic data.

Each entry should carry:

- Id, title, claim
- Verbatim excerpt(s) and source pointer (file, chunk)
- Final severity after Pass 2
- Pass 2 verdict history (kept, downgraded, duplicate-of)
- Conflicts: decisions that cannot both apply
- Dependencies: decisions that only make sense together or in order
- Proposed action, written so an agent can apply it without guessing
- Human decision field: pending, approved, rejected, edited

## Stage 6: Human Decision Workbench

`pipeline/07_build_workbench.py` renders `templates/workbench.html` filled with the catalog into a standalone single-file HTML (`examples/demo_workbench.html` is the demo version). For a real run, write to `runs/workbench.html`, not a workbench file in the repo root. Example: `python3 pipeline/07_build_workbench.py --catalog runs/catalog.json --template templates/workbench.html --output runs/workbench.html`.

Workbench properties:

- Offline: open with `file://`, zero network calls, zero telemetry
- Review: approve, reject, or edit each decision
- Warnings: conflict and dependency alerts between decisions
- Comparison: before/after view for proposed changes
- Keyboard shortcuts for fast triage of large catalogs
- Export: approved decisions as JSON, ready to hand back to the user's AI agent

English / pt-BR in `templates/workbench.html` and `templates/setup_wizard.html`.

## Stage 7: Agent Applies Approved JSON

The user gives the exported JSON to their agent with an instruction such as: apply only approved decisions, list anything ambiguous instead of guessing.

The agent applies changes to rules (`AGENTS.md` style files), code, or workflow, then the user verifies the diff. agent-postmortem ends at export; it does not mutate the user's project on its own in the workbench step.

## Benchmark: What the Numbers Mean

Anonymized dogfood run, 21/12/2026, personal machine, 2 CLIs:

| Metric | Result |
| --- | --- |
| Transcripts | 20 main sessions + 130 subagents = 150 |
| Raw logs | 147.7 MB |
| Normalized/redacted | 2.76 MB, 79 chunks, `<= 45 KB` each |
| Pass 1 proposed | 994 (993 verified verbatim, 1 quarantined) |
| Pass 1 verbatim | 99.9% verified, 1 quarantined |
| Pass 2 Angle A batches | 46 |
| Pass 2 Angle A rejected | 344 |
| Pass 2 Angle A downgraded | 412 |
| Pass 2 Angle A duplicates | 48 |
| Pass 2 Angle A kept unchanged | 186 |
| Pass 2 Angle A unreviewed (kept by default) | 3 |
| Surviving overall after re-weighting | 601 (186 + 412 + 3; effective severity: 65 high, 116 medium, 420 low) |
| Independent review | 20 extra false positives, 12 missed/underweighted |

The Pass 2 Angle A verdicts add up: 344 + 412 + 48 + 186 + 3 = 993 verified Pass 1 findings. Read the table as a warning about Pass 1 alone: 993 verified candidates became 186 kept unchanged by Pass 2 after adversarial review, plus 412 downgraded and 3 unreviewed kept by default, for 601 surviving overall at lower effective severities (65 high, 116 medium, 420 low). A pipeline that only summarizes would ship all 994 proposed findings as fact. An independent review on top caught 20 extra false positives and 12 missed or underweighted issues.

The anonymized 21/12/2026 dogfood benchmark predates the generalized published scripts in `pipeline/` (including `pipeline/06b_apply_pass2_and_brief_catalog.py`).

## Failure Modes and Limits

- Excerpt present, claim still wrong. Verbatim checks quotation, not interpretation. Pass 2 and the human gate exist for that.
- Chunking loses context across boundaries. Keep chunk ids and source maps; check neighbors when a claim feels thin.
- Redaction misses secrets. Run `scripts/privacy_audit.py`, read diffs, never commit `data/` or `runs/`.
- Model variance. Pass 1 and Pass 2 quality depends on the model and prompts used in a run. Record model and settings in the run folder (locally, not in git).
- Adapter gaps. Formats beyond Claude Code JSONL and AGY JSONL are generic or community-extensible until proven. See `docs/cli-adapters.md`.

## Reproducing the Demo

Prerequisites: Python 3.10+ (stdlib only).

```bash
python3 scripts/setup.py --demo
python3 -m unittest discover -s tests -v
xdg-open examples/demo_workbench.html
```

Demo inputs: `examples/demo_sessions/`, `examples/demo_rules/AGENTS.md`, `examples/demo_decisions_catalog.json`.
