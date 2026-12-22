# Optional pre-triage before Pass 1

Pass 1 is the expensive step: every chunk is sent to an audit model. On large archives (many sessions), a cheap pre-triage pass can skip chunks that almost certainly contain no findings, saving tokens and time. Triage is optional. Never use it to skip chunks you care about, and always keep the full Pass 1 path available.

## When triage helps

- You have hundreds of sessions and only some of them had problems.
- Telemetry from step 02 already shows clean sessions (no tool errors, no quota signals, no banned-pattern hits, few human turns).
- You want a shortlist first, then a deep audit of the shortlist.

## Option 1: telemetry rule filter (no extra model)

Write a small script or shell filter over `data/normalized/telemetry.json` and only queue chunks whose session has any of:

- `tool_errors > 0` or `hook_blocks > 0` or `banned_pattern_hits > 0`
- `quota_429_signals > 0` or `timeout_stall_signals > 0`
- `human_turns >= 3` (repeated user reinforcement becomes possible)

Everything else is marked `skipped_by_triage` in your own notes. This is deterministic, free, and easy to audit.

## Option 2: local small model (for example Ollama)

Run a small local model over each chunk with a yes/no prompt such as: "Does this transcript chunk contain a user repeating an instruction, a tool error, a quota or timeout problem, or an unverified completion claim? Answer yes or no with one short reason."

- Keep the model local so transcripts never leave the machine.
- Treat a `no` as a hint, not proof. Spot-check a few skipped chunks.
- Save triage verdicts next to the chunk index so the decision is reproducible later.

## Option 3: small cloud model

Use the cheapest capable model you have, with the same yes/no prompt and a strict one-line output format. Batch chunks when the provider supports it. Only do this under a privacy tier that allows it (see `privacy_tier` in the config), and remember that step 02 has already redacted common secrets.

## Keeping it safe

- Triage decides what to audit first. It must never silently delete evidence.
- Record which chunks were skipped, by which rule or model, and when.
- Re-run the full Pass 1 on a sample of skipped chunks to estimate the false-negative rate before trusting the filter on a large archive.
