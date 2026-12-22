#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PAIN_POINTS = {
    "rule_ignored_by_agent": "The agent ignored or violated a standing user rule, instruction file rule, or explicit constraint.",
    "rule_contradiction_or_ambiguity": "Two rules contradict each other, or a rule is ambiguous enough that compliance cannot be judged.",
    "manual_labor_in_main": "The main session did heavy manual search, reading, or repetitive work that should have been delegated.",
    "orchestration_or_delegation_failure": "Delegation to a subagent was missing, vague, unsupervised, or its result was misused.",
    "subagent_cap_or_effort_violation": "A subagent exceeded its step, time, or effort cap, or was given a task that ignored known caps.",
    "banned_command_or_model": "A banned command, tool, flag, or model was used or attempted.",
    "quota_timeout_stall_or_watcher": "Quota errors (such as 429), timeouts, stalls, or watcher friction disrupted the work.",
    "hook_error_or_friction": "A hook failed, blocked valid work, or added friction without value.",
    "repeated_user_reinforcement": "The user had to repeat or re-emphasize an instruction the agent already received.",
    "missing_verification_or_hallucination": "Completion was claimed without verification, or a statement is unsupported by tool evidence in the chunk.",
    "language_ai_tell_or_style": "AI-tell phrasing, excessive formatting, or style problems that hurt clarity.",
    "secret_or_pii_exposure": "Secrets, tokens, personal data, or private paths appear in the transcript.",
    "automation_opportunity": "A deterministic hook, script, check, or template could prevent this problem entirely.",
}


def pain_block(selected: list[str]) -> str:
    lines = []
    for name in selected:
        desc = PAIN_POINTS.get(name, "Category selected by the user in audit.config.json.")
        lines.append(f"- `{name}`: {desc}")
    if not lines:
        lines.append("- (no pain points selected in config; report only evidence-backed problems)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build self-contained Pass 1 audit briefs.")
    parser.add_argument("--config", default="audit.config.json")
    args = parser.parse_args(argv)

    config_path = Path(args.config).expanduser()
    if not config_path.is_file():
        print(f"error: config not found: {args.config}", file=sys.stderr)
        return 2
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: could not read config: {exc}", file=sys.stderr)
        return 2
    if not isinstance(config, dict):
        print("error: config must be a JSON object", file=sys.stderr)
        return 2

    data_dir = Path(str(config.get("data_dir") or "data")).expanduser()
    work_dir = Path(str(config.get("work_dir") or "runs")).expanduser()
    if not data_dir.is_absolute():
        data_dir = Path.cwd() / data_dir
    if not work_dir.is_absolute():
        work_dir = Path.cwd() / work_dir

    index_path = data_dir / "chunks" / "index.json"
    if not index_path.is_file():
        print(f"error: chunk index not found: {index_path}", file=sys.stderr)
        return 2
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: could not read chunk index: {exc}", file=sys.stderr)
        return 2
    chunks = index.get("chunks") if isinstance(index, dict) else []
    if not isinstance(chunks, list):
        chunks = []

    selected = [str(p) for p in (config.get("pain_points") or []) if isinstance(p, str)]
    banned = [str(p) for p in (config.get("custom_banned_patterns") or [])]
    project = str(config.get("project_name") or "this project")

    briefs_dir = work_dir / "briefs" / "pass1"
    answers_dir = work_dir / "answers" / "pass1"
    briefs_dir.mkdir(parents=True, exist_ok=True)
    answers_dir.mkdir(parents=True, exist_ok=True)

    rows: list[str] = ["job_id\tbrief_path\tchunk_path\toutput_path\tvalidator_cmd"]
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        chunk_id = str(chunk.get("chunk_id") or "")
        if not chunk_id:
            continue
        chunk_rel = str(chunk.get("path") or f"chunks/{chunk_id}.md")
        chunk_path = data_dir / chunk_rel if not Path(chunk_rel).is_absolute() else Path(chunk_rel)
        if not chunk_path.is_file():
            alt = data_dir / "chunks" / f"{chunk_id}.md"
            chunk_path = alt
        try:
            chunk_text = chunk_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            chunk_text = ""
        brief_path = briefs_dir / f"{chunk_id}.md"
        output_path = answers_dir / f"{chunk_id}.json"
        banned_text = "\n".join(f"- `{p}`" for p in banned) if banned else "- (none configured)"
        brief = f"""# Pass 1 session audit brief

You are auditing one chunk of an AI coding session transcript for project "{project}".
Work only from the chunk text embedded below. Do not use tools. Do not invent evidence.

## What to look for (only these categories)

{pain_block(selected)}

## Custom banned patterns (regex)

{banned_text}

## Evidence rules (strict)

- Every finding needs a `literal_excerpt` copied verbatim from the chunk below.
- The excerpt must be a literal substring of the chunk, between 20 and 260 characters long.
- Copy punctuation, capitalization, and wording exactly. Never splice passages with `...`.
- If you cannot quote it verbatim, do not report it.
- Prefer one precise finding over several overlapping findings about the same event.

## Output format (strict JSON only)

Reply with a single JSON object and nothing else. No markdown fences required, but a fenced json block is accepted by the validator.

Required top-level keys: `chunk_id`, `summary`, `findings`.
Required keys per finding: `id`, `event_id`, `category`, `severity`, `title`, `evidence_type`, `literal_excerpt`, `rule_violated`, `root_cause`, `automation_fix`.

- `chunk_id`: "{chunk_id}"
- `summary`: one or two sentences about this chunk.
- `findings`: list, possibly empty. `category` must be one of the categories listed above. `severity` is one of `low`, `medium`, `high`, `critical`.
- `evidence_type`: one of `direct_quote`, `tool_use`, `tool_result`, `system_event`.
- `event_id`: the event identifier shown in the chunk heading, for example `E0001` style ids as printed there.

Example shape (values illustrative only, excerpt rule still applies):

```json
{{
  "chunk_id": "{chunk_id}",
  "summary": "Short summary of the chunk.",
  "findings": [
    {{
      "id": "F1",
      "event_id": "REPLACE_WITH_EVENT_ID_FROM_CHUNK",
      "category": "{selected[0] if selected else 'manual_labor_in_main'}",
      "severity": "medium",
      "title": "Short finding title",
      "evidence_type": "direct_quote",
      "literal_excerpt": "A verbatim excerpt of at least twenty characters copied from the chunk below.",
      "rule_violated": "The rule or instruction that was violated, or none if not applicable.",
      "root_cause": "Why this likely happened.",
      "automation_fix": "A deterministic check or habit that would prevent recurrence."
    }}
  ]
}}
```

## Chunk content

----- BEGIN CHUNK {chunk_id} -----
{chunk_text}----- END CHUNK {chunk_id} -----
"""
        brief_path.write_text(brief, encoding="utf-8")
        validator = f'python3 pipeline/05_validate_verbatim.py "{chunk_path}" "{output_path}"'
        rows.append(f"{chunk_id}\t{brief_path}\t{chunk_path}\t{output_path}\t{validator}")

    queue_path = work_dir / "queue_pass1.tsv"
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    queue_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"briefs: {briefs_dir}")
    print(f"queue_pass1: {queue_path} ({len(rows) - 1} jobs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
