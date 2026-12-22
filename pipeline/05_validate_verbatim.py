#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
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


def validate(chunk_text: str, answer_text: str) -> dict:
    errors: list[str] = []
    verified = 0
    unverified = 0
    obj, err = extract_json(answer_text)
    if err is not None or not isinstance(obj, dict):
        errors.append(err or "top_level_not_object")
        return {"ok": False, "verified": 0, "unverified": 0, "errors": errors, "answer": None}
    for key in TOP_REQUIRED:
        if key not in obj:
            errors.append(f"missing_top_level_key:{key}")
    findings = obj.get("findings")
    if not isinstance(findings, list):
        errors.append("findings_not_a_list")
        findings = []
    chunk_norm = normalize_ws(chunk_text)
    for idx, finding in enumerate(findings):
        label = f"finding[{idx}]"
        if not isinstance(finding, dict):
            errors.append(f"{label}:not_an_object")
            unverified += 1
            continue
        fid = finding.get("id")
        if isinstance(fid, str) and fid.strip():
            label = f"finding[{idx}] id={fid}"
        missing = [k for k in FINDING_REQUIRED if k not in finding]
        if missing:
            errors.append(f"{label}:schema_error missing={','.join(missing)}")
            unverified += 1
            continue
        excerpt = finding.get("literal_excerpt")
        if not isinstance(excerpt, str) or not excerpt.strip():
            errors.append(f"{label}:schema_error literal_excerpt_empty")
            unverified += 1
            continue
        if excerpt in chunk_text or normalize_ws(excerpt) in chunk_norm:
            verified += 1
        else:
            unverified += 1
            errors.append(f"{label}:unverified_verbatim")
    return {"ok": False, "verified": verified, "unverified": unverified, "errors": errors, "answer": obj}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Pass 1 answer JSON against verbatim excerpts.")
    parser.add_argument("chunk_md")
    parser.add_argument("answer_md")
    parser.add_argument("--allow-partial", action="store_true", help="Exit 0 if schema is valid even when some findings are unverified.")
    args = parser.parse_args(argv)

    chunk_path = Path(args.chunk_md)
    answer_path = Path(args.answer_md)
    errors: list[str] = []
    chunk_text = ""
    answer_text = ""
    try:
        chunk_text = chunk_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        errors.append("chunk_unreadable")
    try:
        answer_text = answer_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        errors.append("answer_unreadable")

    if errors:
        summary = {"ok": False, "verified": 0, "unverified": 0, "errors": errors}
        print(json.dumps(summary, ensure_ascii=False))
        return 1

    result = validate(chunk_text, answer_text)
    schema_errors = [e for e in result["errors"] if "schema_error" in e or "missing_top_level_key" in e or "not_a_list" in e or "json_parse_failed" in e or "not_an_object" in e or "top_level" in e]
    has_schema_error = bool(schema_errors)
    unverified = result["unverified"]
    if args.allow_partial:
        ok = not has_schema_error
    else:
        ok = (not result["errors"]) and unverified == 0
    summary = {
        "ok": bool(ok),
        "verified": int(result["verified"]),
        "unverified": int(unverified),
        "errors": list(result["errors"]),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
