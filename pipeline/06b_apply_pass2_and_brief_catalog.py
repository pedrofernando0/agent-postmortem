#!/usr/bin/env python3
"""Bridge Pass 2 Angle A verdicts into pass2_consolidated.json and author
the catalog schema brief that 07_build_workbench.py consumes.

Usage:
  python3 pipeline/06b_apply_pass2_and_brief_catalog.py --config audit.config.json --pass2-dir runs/answers/pass2
  python3 pipeline/06b_apply_pass2_and_brief_catalog.py --validate-catalog runs/catalog.json

Stdlib only, Python 3.10+.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VALID_VERDICTS = ("keep", "downgrade", "reject", "duplicate")
SEVERITY_ORDER = ["low", "medium", "high", "critical"]

CATALOG_REQUIRED_KEYS = [
    "schema_version",
    "generated_at",
    "meta",
    "source",
    "categories",
    "decisions",
    "trail",
    "interactions",
]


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
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1]), None
        except ValueError as exc:
            return None, f"json_parse_failed: {exc}"
    return None, "json_parse_failed: no JSON object found"


def downgrade_severity(sev) -> str:
    s = str(sev or "low")
    if s in SEVERITY_ORDER:
        idx = SEVERITY_ORDER.index(s)
        return SEVERITY_ORDER[max(0, idx - 1)]
    return s


def iter_verdicts(obj) -> list[dict]:
    """Normalise the accepted Angle A answer shapes into verdict dicts."""
    out: list[dict] = []
    if isinstance(obj, list):
        items = obj
    elif isinstance(obj, dict) and isinstance(obj.get("verdicts"), list):
        items = obj["verdicts"]
    elif isinstance(obj, dict):
        # Mapping of finding id -> verdict (string or object).
        items = []
        for key, val in obj.items():
            if isinstance(val, dict) and "verdict" in val:
                entry = dict(val)
                entry.setdefault("id", key)
                items.append(entry)
            elif isinstance(val, str):
                items.append({"id": key, "verdict": val})
    else:
        items = []
    for item in items:
        if isinstance(item, dict):
            out.append(item)
    return out


def catalog_authoring_text(pass2_path: Path) -> str:
    return f"""# Catalog authoring brief: pass2_consolidated.json -> runs/catalog.json

You are authoring the decision catalog consumed by `pipeline/07_build_workbench.py`.
Read `{pass2_path}` (the Pass 2 consolidated findings) and write a single JSON
file at `runs/catalog.json` with EXACTLY this top-level schema (all keys required):

```json
{{
  "schema_version": "1.0",
  "generated_at": "<human date string, e.g. 21/12/2026>",
  "meta": {{"project": "<project name>", "ui_lang": "en", "export_filename": "audit_decisions.json"}},
  "source": {{"label": "<what was audited>", "sessions": 0, "findings_verified": 0, "false_positives_rejected": 0}},
  "categories": [{{"id": "safety", "label": "Safety & Guardrails"}}],
  "decisions": [],
  "trail": [{{"id": "TRL-01", "state": "applied", "date": "21/12/2026", "title": "...", "text": "...", "files": ["..."]}}],
  "interactions": []
}}
```

## Required keys

`schema_version`, `generated_at`, `meta`, `source`, `categories`, `decisions`, `trail`, `interactions`
— every one of these 8 keys must be present. `07_build_workbench.py` refuses
catalogs missing any of `schema_version`, `decisions`, `trail`, `interactions`;
`pipeline/06b_apply_pass2_and_brief_catalog.py --validate-catalog runs/catalog.json`
validates all 8 plus the references below. Run that validator before building
the workbench and fix every error it prints (exit 2 = invalid, exit 0 = OK).

## Decisions

Each entry in `decisions` must have: `id`, `title`, `summary`, `category`
(one of the `categories[].id` values), `priority` (P0/P1/P2), and `options`.
Recommended per-decision fields: `scope`, `effort`, `reversibility`, `why`,
`mental_model`, `observe`, `axes` (list of {{"axis", "effect", "now", "after"}}),
`evidence` ({{"badge", "metrics", "excerpts", "live", "caveats"}} — excerpt texts
must be verbatim substrings of the audited sessions), `covers`, `target_files`.

Each option must have `id` and `label` (recommended: `consequence`,
`action_type` in implement/adjust/keep, `apply_hint`). Exactly one option per
decision should be recommended: either set `"recommended": true` on that
option, or set the decision-level `"recommended": "<option id>"`. The
recommended value must be a valid option id of that decision.

Build decisions only from findings whose `pass2_verdict` is `keep`,
`downgrade`, or `unreviewed` in pass2_consolidated.json. Findings with
`pass2_verdict` `reject` or `duplicate` were removed by Pass 2 and must not
become decisions. Count them in `source.false_positives_rejected`.

## Interactions

Each entry in `interactions` references decisions by id. Accepted shapes:

- {{"id": "I01", "type": "dependency", "source": {{"id": "ORQ-01", "options": ["A"]}}, "needs": {{"id": "SEC-01", "options": ["A", "B"]}}, "message": "..."}}
- {{"id": "I02", "type": "conflict", "a": {{"id": "ORQ-01", "options": ["A"]}}, "b": {{"id": "SEC-01", "options": ["C"]}}, "message": "..."}}

Every referenced decision id must exist in `decisions`, and every id in an
`options` list must be a valid option id of that decision.

## Trail

Each entry in `trail` may have `id`, `state`, `date`, `title`, `text`, `files`.

## After writing runs/catalog.json

```bash
python3 pipeline/06b_apply_pass2_and_brief_catalog.py --validate-catalog runs/catalog.json
python3 pipeline/07_build_workbench.py --catalog runs/catalog.json --template templates/workbench.html --output runs/workbench.html
```
"""


def _ref_ids_and_options(ref) -> list[tuple[str, list[str]]]:
    """Extract (decision_id, option_ids) pairs from an interaction endpoint."""
    out: list[tuple[str, list[str]]] = []
    if isinstance(ref, str) and ref:
        out.append((ref, []))
    elif isinstance(ref, dict):
        rid = ref.get("id") or ref.get("decision_id") or ref.get("decision")
        opts = ref.get("options") if isinstance(ref.get("options"), list) else []
        opts = [str(o) for o in opts]
        if rid:
            out.append((str(rid), opts))
    return out


def validate_catalog(obj) -> list[str]:
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["catalog must be a JSON object"]
    for key in CATALOG_REQUIRED_KEYS:
        if key not in obj:
            errors.append(f"missing required key: {key}")
    if errors:
        return errors

    categories = obj.get("categories")
    category_ids: set[str] = set()
    if not isinstance(categories, list) or not categories:
        errors.append("categories must be a non-empty list")
        categories = []
    for idx, cat in enumerate(categories):
        if not isinstance(cat, dict) or not cat.get("id"):
            errors.append(f"categories[{idx}] must be an object with an id")
            continue
        cid = str(cat["id"])
        if cid in category_ids:
            errors.append(f"duplicate category id: {cid}")
        category_ids.add(cid)

    decisions = obj.get("decisions")
    decision_by_id: dict[str, dict] = {}
    if not isinstance(decisions, list) or not decisions:
        errors.append("decisions must be a non-empty list")
        decisions = []
    for idx, dec in enumerate(decisions):
        label = f"decisions[{idx}]"
        if not isinstance(dec, dict):
            errors.append(f"{label}: must be an object")
            continue
        did = dec.get("id")
        if not did:
            errors.append(f"{label}: missing id")
            continue
        did = str(did)
        label = f"decision {did}"
        if did in decision_by_id:
            errors.append(f"duplicate decision id: {did}")
        decision_by_id[did] = dec
        if not dec.get("title"):
            errors.append(f"{label}: missing title")
        cat = dec.get("category")
        if category_ids and cat not in category_ids:
            errors.append(f"{label}: category {cat!r} is not one of categories {sorted(category_ids)}")
        options = dec.get("options")
        if not isinstance(options, list) or not options:
            errors.append(f"{label}: options must be a non-empty list")
            continue
        option_ids: list[str] = []
        recommended_ids: list[str] = []
        for oidx, opt in enumerate(options):
            if not isinstance(opt, dict) or not opt.get("id"):
                errors.append(f"{label}: options[{oidx}] must be an object with an id")
                continue
            oid = str(opt["id"])
            if oid in option_ids:
                errors.append(f"{label}: duplicate option id: {oid}")
            option_ids.append(oid)
            if opt.get("recommended") is True:
                recommended_ids.append(oid)
        rec = dec.get("recommended")
        if rec is not None:
            if not isinstance(rec, str) or not rec:
                errors.append(f"{label}: recommended must be a valid option id string")
            elif rec not in option_ids:
                errors.append(f"{label}: recommended option {rec!r} is not a valid option (valid: {option_ids})")
            elif rec not in recommended_ids:
                recommended_ids.append(rec)
        if len(set(recommended_ids)) > 1:
            errors.append(f"{label}: multiple recommended options: {sorted(set(recommended_ids))}")

    trail = obj.get("trail")
    if not isinstance(trail, list):
        errors.append("trail must be a list")

    interactions = obj.get("interactions")
    if not isinstance(interactions, list):
        errors.append("interactions must be a list")
        interactions = []
    for idx, inter in enumerate(interactions):
        label = f"interactions[{idx}]"
        if not isinstance(inter, dict):
            errors.append(f"{label}: must be an object")
            continue
        refs: list[tuple[str, list[str]]] = []
        for key in ("source", "needs", "a", "b", "from", "to", "target"):
            if key in inter:
                refs.extend(_ref_ids_and_options(inter.get(key)))
        for key in ("source_id", "from_id", "a_id"):
            if isinstance(inter.get(key), str):
                refs.append((inter[key], []))
        for key in ("needs_id", "target_id", "to_id", "b_id"):
            if isinstance(inter.get(key), str):
                refs.append((inter[key], []))
        if not refs:
            errors.append(f"{label}: no decision references found (expected source/needs or a/b endpoints)")
            continue
        for rid, opts in refs:
            if rid not in decision_by_id:
                errors.append(f"{label}: referenced decision {rid!r} does not exist")
                continue
            valid_opts = [str(o.get("id")) for o in (decision_by_id[rid].get("options") or []) if isinstance(o, dict) and o.get("id")]
            for opt in opts:
                if opt not in valid_opts:
                    errors.append(f"{label}: option {opt!r} is not a valid option of decision {rid} (valid: {valid_opts})")
    return errors


def apply_pass2(config: dict, pass2_dir_arg: str | None) -> int:
    data_dir = Path(str(config.get("data_dir") or "data")).expanduser()
    work_dir = Path(str(config.get("work_dir") or "runs")).expanduser()
    if not data_dir.is_absolute():
        data_dir = Path.cwd() / data_dir
    if not work_dir.is_absolute():
        work_dir = Path.cwd() / work_dir

    pass1_path = data_dir / "pass1_consolidated.json"
    if not pass1_path.is_file():
        print(
            f"error: Pass 1 consolidated file not found: {pass1_path}. "
            "Run pipeline/06_aggregate_and_adversarial.py first.",
            file=sys.stderr,
        )
        return 2
    try:
        pass1 = json.loads(pass1_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: could not read {pass1_path}: {exc}", file=sys.stderr)
        return 2
    findings_in = pass1.get("findings") if isinstance(pass1, dict) else []
    if not isinstance(findings_in, list):
        findings_in = []

    if pass2_dir_arg:
        pass2_dir = Path(pass2_dir_arg).expanduser()
        if not pass2_dir.is_absolute():
            pass2_dir = Path.cwd() / pass2_dir
    else:
        pass2_dir = work_dir / "answers" / "pass2"
    if not pass2_dir.is_dir():
        print(
            f"error: Pass 2 answers dir not found: {pass2_dir}. "
            "Save Angle A verdict JSON files there (from --pass2-dir), then re-run.",
            file=sys.stderr,
        )
        return 2

    verdict_files = sorted(
        [p for p in pass2_dir.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".md", ".txt")],
        key=lambda p: p.name,
    )
    if not verdict_files:
        print(f"warn: no Pass 2 verdict files in {pass2_dir}; all findings will be unreviewed (kept by default)")

    # Index findings for matching.
    annotated: list[dict] = []
    for finding in findings_in:
        item = dict(finding) if isinstance(finding, dict) else {"raw": str(finding)}
        item["pass2_verdict"] = "unreviewed"
        item["pass2_reason"] = ""
        item["pass2_original_severity"] = item.get("severity")
        annotated.append(item)

    def candidates(verdict: dict) -> list[int]:
        vid = str(verdict.get("id") or verdict.get("finding_id") or verdict.get("findingId") or "")
        vchunk = str(verdict.get("chunk_id") or verdict.get("chunkId") or "")
        if not vid:
            return []
        exact = [
            i for i, f in enumerate(annotated)
            if str(f.get("id") or "") == vid and (not vchunk or str(f.get("chunk_id") or "") == vchunk)
        ]
        if exact:
            return exact
        return [i for i, f in enumerate(annotated) if str(f.get("id") or "") == vid]

    unmatched: list[dict] = []
    invalid: list[dict] = []
    duplicate_verdicts: list[dict] = []
    applied: list[dict] = []

    for vpath in verdict_files:
        try:
            text = vpath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        obj, err = extract_json(text)
        if err is not None or obj is None:
            invalid.append({"source": vpath.name, "reason": err or "invalid_json"})
            continue
        for verdict in iter_verdicts(obj):
            raw_verdict = str(verdict.get("verdict") or "").strip().lower()
            vid = str(verdict.get("id") or verdict.get("finding_id") or "")
            if raw_verdict not in VALID_VERDICTS:
                invalid.append({"source": vpath.name, "id": vid, "verdict": verdict.get("verdict"), "reason": "invalid_verdict"})
                continue
            idxs = candidates(verdict)
            if not idxs:
                unmatched.append({"source": vpath.name, "id": vid, "chunk_id": verdict.get("chunk_id"), "verdict": raw_verdict})
                continue
            # Prefer the first still-unreviewed candidate (ids may repeat
            # across chunks; verdicts should carry chunk_id to disambiguate).
            target = next((i for i in idxs if annotated[i]["pass2_verdict"] == "unreviewed"), None)
            if target is None:
                duplicate_verdicts.append({"source": vpath.name, "id": vid, "chunk_id": verdict.get("chunk_id"), "verdict": raw_verdict})
                continue
            reason = str(verdict.get("reason") or "")
            annotated[target]["pass2_verdict"] = raw_verdict
            annotated[target]["pass2_reason"] = reason
            annotated[target]["pass2_source"] = vpath.name
            if raw_verdict == "downgrade":
                annotated[target]["severity"] = downgrade_severity(annotated[target].get("pass2_original_severity"))
            applied.append({
                "id": str(annotated[target].get("id") or vid),
                "chunk_id": annotated[target].get("chunk_id"),
                "verdict": raw_verdict,
                "reason": reason,
                "source": vpath.name,
            })

    counts = Counter(str(f.get("pass2_verdict") or "unreviewed") for f in annotated)
    kept = [f for f in annotated if f["pass2_verdict"] in ("keep", "downgrade", "unreviewed")]
    removed = [f for f in annotated if f["pass2_verdict"] in ("reject", "duplicate")]

    pass2_out = {
        "schema_version": str(config.get("schema_version") or (pass1.get("schema_version") if isinstance(pass1, dict) else None) or "1.0"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_pass1": str(pass1_path),
        "pass2_dir": str(pass2_dir),
        "total_findings": len(annotated),
        "counts": {
            "keep": counts.get("keep", 0),
            "downgrade": counts.get("downgrade", 0),
            "reject": counts.get("reject", 0),
            "duplicate": counts.get("duplicate", 0),
            "unreviewed": counts.get("unreviewed", 0),
        },
        "unreviewed_count": counts.get("unreviewed", 0),
        "kept_count": len(kept),
        "rejected_count": len(removed),
        "findings": annotated,
        "kept_findings": kept,
        "rejected_findings": removed,
        "verdicts_applied": applied,
        "unmatched_verdicts": unmatched,
        "invalid_verdicts": invalid,
        "duplicate_verdicts": duplicate_verdicts,
    }
    data_dir.mkdir(parents=True, exist_ok=True)
    out_path = data_dir / "pass2_consolidated.json"
    out_path.write_text(json.dumps(pass2_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    briefs_dir = work_dir / "briefs"
    briefs_dir.mkdir(parents=True, exist_ok=True)
    authoring_path = briefs_dir / "catalog_authoring.md"
    authoring_path.write_text(catalog_authoring_text(out_path), encoding="utf-8")

    print(f"pass2_consolidated: {out_path}")
    print(f"findings_total: {len(annotated)}")
    print(
        f"verdicts: keep={counts.get('keep', 0)} downgrade={counts.get('downgrade', 0)} "
        f"reject={counts.get('reject', 0)} duplicate={counts.get('duplicate', 0)} unreviewed={counts.get('unreviewed', 0)}"
    )
    print(f"unmatched_verdicts: {len(unmatched)}")
    print(f"catalog_authoring: {authoring_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Apply Pass 2 Angle A verdicts to Pass 1 findings and emit the catalog authoring brief."
    )
    parser.add_argument("--config", default="audit.config.json", help="Path to audit config JSON")
    parser.add_argument(
        "--pass2-dir", "--answers-dir", dest="pass2_dir", default=None,
        help="Directory with Pass 2 Angle A verdict JSON files (default: <work_dir>/answers/pass2)",
    )
    parser.add_argument(
        "--validate-catalog", default=None, metavar="JSON",
        help="Validate a catalog JSON against the full 07 schema and exit (0=valid, 2=invalid); no other work is done",
    )
    args = parser.parse_args(argv)

    if args.validate_catalog:
        cat_path = Path(args.validate_catalog).expanduser()
        if not cat_path.is_file():
            print(f"error: catalog not found: {args.validate_catalog}", file=sys.stderr)
            return 2
        try:
            obj = json.loads(cat_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"error: catalog is not valid JSON: {exc}", file=sys.stderr)
            return 2
        errors = validate_catalog(obj)
        if errors:
            for err in errors:
                print(f"error: {err}", file=sys.stderr)
            print(f"catalog INVALID: {cat_path} ({len(errors)} error(s))", file=sys.stderr)
            return 2
        n_dec = len(obj.get("decisions") or [])
        print(f"catalog OK: {cat_path} ({n_dec} decisions, {len(obj.get('interactions') or [])} interactions)")
        return 0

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
    return apply_pass2(config, args.pass2_dir)


if __name__ == "__main__":
    raise SystemExit(main())
