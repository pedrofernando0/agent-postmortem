#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TOP_REQUIRED = ["chunk_id", "summary", "findings"]
FINDING_REQUIRED = [
    "id", "event_id", "category", "severity", "title",
    "evidence_type", "literal_excerpt", "rule_violated", "root_cause", "automation_fix",
]


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_json(text: str):
    stripped = text.strip()
    try:
        return json.loads(stripped), None
    except ValueError:
        pass
    fences = re.findall(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    for block in fences:
        try:
            return json.loads(block.strip()), None
        except ValueError:
            continue
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1]), None
        except ValueError as exc:
            return None, f"json_parse_failed: {exc}"
    return None, "json_parse_failed: no JSON object found"


def check_finding(chunk_text: str, chunk_norm: str, finding) -> tuple[bool, str]:
    if not isinstance(finding, dict):
        return False, "not_an_object"
    missing = [k for k in FINDING_REQUIRED if k not in finding]
    if missing:
        return False, "schema_error:" + ",".join(missing)
    excerpt = finding.get("literal_excerpt")
    if not isinstance(excerpt, str) or not excerpt.strip():
        return False, "schema_error:literal_excerpt_empty"
    if excerpt in chunk_text or normalize_ws(excerpt) in chunk_norm:
        return True, ""
    return False, "unverified_verbatim"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate Pass 1 answers and build Pass 2 adversarial briefs.")
    parser.add_argument("--config", default="audit.config.json")
    parser.add_argument("--answers-dir", default=None)
    parser.add_argument("--batch-size", type=int, default=25)
    args = parser.parse_args(argv)
    batch_size = max(1, int(args.batch_size))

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

    if args.answers_dir:
        answers_dir = Path(args.answers_dir).expanduser()
        if not answers_dir.is_absolute():
            answers_dir = Path.cwd() / answers_dir
    else:
        answers_dir = work_dir / "answers" / "pass1"

    answer_files: list[Path] = []
    if answers_dir.is_dir():
        answer_files = sorted(
            [p for p in answers_dir.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".md", ".txt")],
            key=lambda p: p.name,
        )
    if not answer_files:
        print(
            f"error: no Pass 1 answers found in --answers-dir {answers_dir} ({len(answer_files)} files). "
            "Save Pass 1 answer JSON files there first (see runs/queue_pass1.tsv), then re-run 06_aggregate_and_adversarial.py.",
            file=sys.stderr,
        )
        return 2

    verified_findings: list[dict] = []
    quarantined: list[dict] = []
    by_category: Counter = Counter()
    by_severity: Counter = Counter()
    by_chunk: dict[str, dict] = {}
    total_findings = 0

    for answer_path in answer_files:
        try:
            answer_text = answer_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        obj, err = extract_json(answer_text)
        if err is not None or not isinstance(obj, dict):
            quarantined.append({"source_answer": answer_path.name, "reason": err or "invalid_json", "finding_id": ""})
            continue
        chunk_id = str(obj.get("chunk_id") or answer_path.stem)
        chunk_path = data_dir / "chunks" / f"{chunk_id}.md"
        if not chunk_path.is_file():
            alt = data_dir / "chunks" / f"{answer_path.stem}.md"
            chunk_path = alt
            if alt.is_file():
                chunk_id = answer_path.stem
        chunk_text = ""
        if chunk_path.is_file():
            chunk_text = chunk_path.read_text(encoding="utf-8", errors="ignore")
        chunk_norm = normalize_ws(chunk_text)
        findings = obj.get("findings")
        if not isinstance(findings, list):
            findings = []
        by_chunk.setdefault(chunk_id, {"verified": 0, "quarantined": 0})
        for finding in findings:
            total_findings += 1
            ok, reason = check_finding(chunk_text, chunk_norm, finding)
            fid = ""
            if isinstance(finding, dict):
                fid = str(finding.get("id") or "")
            if ok:
                item = dict(finding)
                item["chunk_id"] = chunk_id
                item["source_answer"] = answer_path.name
                verified_findings.append(item)
                by_chunk[chunk_id]["verified"] += 1
                by_category[str(finding.get("category") or "unknown")] += 1
                by_severity[str(finding.get("severity") or "unknown")] += 1
            else:
                by_chunk[chunk_id]["quarantined"] += 1
                quarantined.append({
                    "source_answer": answer_path.name,
                    "chunk_id": chunk_id,
                    "finding_id": fid,
                    "reason": reason,
                    "finding": finding if isinstance(finding, dict) else {"raw": str(finding)},
                })

    data_dir.mkdir(parents=True, exist_ok=True)
    consolidated = {
        "schema_version": str(config.get("schema_version") or "1.0"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_answers": len(answer_files),
        "total_findings": total_findings,
        "verified_count": len(verified_findings),
        "quarantined_count": len(quarantined),
        "findings": verified_findings,
        "quarantined": quarantined,
    }
    stats = {
        "schema_version": str(config.get("schema_version") or "1.0"),
        "generated_at": consolidated["generated_at"],
        "total_answers": len(answer_files),
        "total_findings": total_findings,
        "verified": len(verified_findings),
        "quarantined": len(quarantined),
        "by_category": dict(sorted(by_category.items())),
        "by_severity": dict(sorted(by_severity.items())),
        "by_chunk": by_chunk,
    }
    (data_dir / "pass1_consolidated.json").write_text(json.dumps(consolidated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (data_dir / "pass1_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    pass2_dir = work_dir / "briefs" / "pass2"
    pass2_dir.mkdir(parents=True, exist_ok=True)

    batches = [verified_findings[i:i + batch_size] for i in range(0, len(verified_findings), batch_size)]
    for bi, batch in enumerate(batches, start=1):
        lines = [
            "# Pass 2 Angle A: false-positive hunter",
            "",
            "You are an adversarial reviewer. Assume many Pass 1 findings are false positives.",
            "For each finding id below, output exactly one verdict: `keep`, `downgrade`, `reject`, or `duplicate`.",
            "Reject findings whose excerpt does not prove the claim, whose category does not match the selected pain points, or that duplicate another finding.",
            "Reply with a single JSON object: {\"verdicts\": [{\"id\": \"F1\", \"verdict\": \"keep\", \"reason\": \"short reason\"}]}",
            "",
            "## Findings in this batch",
            "",
        ]
        for f in batch:
            lines.append(f"- id={f.get('id')} chunk={f.get('chunk_id')} category={f.get('category')} severity={f.get('severity')} title={f.get('title')}")
            lines.append(f"  excerpt: {f.get('literal_excerpt')}")
            lines.append(f"  rule_violated: {f.get('rule_violated')}")
        (pass2_dir / f"angle_a_batch_{bi:03d}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary_lines = Counter(str(f.get("category") or "unknown") for f in verified_findings)
    angle_b = f"""# Pass 2 Angle B: synthesis

Cluster the verified Pass 1 findings by root cause. Surface contradictions between findings, repeated patterns across chunks, and blind spots (pain points with no findings, or sessions with no coverage).

Verified findings: {len(verified_findings)}
Quarantined findings (excluded, do not use as evidence): {len(quarantined)}

## Category counts

{json.dumps(dict(sorted(summary_lines.items())), indent=2, ensure_ascii=False)}

## Verified findings (id, chunk, category, severity, title)

{chr(10).join(f"- id={f.get('id')} chunk={f.get('chunk_id')} category={f.get('category')} severity={f.get('severity')} title={f.get('title')}" for f in verified_findings) or "- (none)"}

## Output

Reply with JSON: {{"clusters": [{{"root_cause": "...", "finding_ids": ["..."], "evidence": "..."}}], "contradictions": ["..."], "blind_spots": ["..."]}}
"""
    (pass2_dir / "angle_b_synthesis.md").write_text(angle_b, encoding="utf-8")

    angle_c = f"""# Pass 2 Angle C: automation ranking

Rank automation opportunities from the verified Pass 1 findings by return on investment.
Deterministic hooks, scripts, templates, and validators come first. Vague advice ("be more careful") ranks last and should be rewritten as a concrete check.

Verified findings: {len(verified_findings)}

## Verified findings (id, category, title, proposed fix)

{chr(10).join(f"- id={f.get('id')} category={f.get('category')} title={f.get('title')} fix={f.get('automation_fix')}" for f in verified_findings) or "- (none)"}

## Output

Reply with JSON: {{"ranked": [{{"rank": 1, "finding_id": "...", "automation": "...", "roi_note": "..."}}]}}
"""
    (pass2_dir / "angle_c_automation.md").write_text(angle_c, encoding="utf-8")

    print(f"answers: {len(answer_files)}")
    print(f"findings_total: {total_findings}")
    print(f"verified: {len(verified_findings)}")
    print(f"quarantined: {len(quarantined)}")
    print(f"pass2_briefs: {pass2_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
