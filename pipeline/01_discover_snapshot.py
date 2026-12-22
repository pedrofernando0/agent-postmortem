#!/usr/bin/env python3
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("config must be a JSON object")
    return data


def resolve_base(config_path: Path) -> Path:
    return Path.cwd()


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def _by_mtime_desc(paths: list[Path]) -> list[Path]:
    return sorted(paths, key=lambda p: (-_mtime(p), str(p)))


def resolve_candidate(raw: str, base: Path, config_dir: Path) -> list[Path]:
    expanded = Path(raw).expanduser()
    if not expanded.is_absolute():
        candidates = [base / expanded, config_dir / expanded]
    else:
        candidates = [expanded]
    found: list[Path] = []
    seen: set[str] = set()
    for cand in candidates:
        matches: list[Path] = []
        text = str(cand)
        if any(ch in text for ch in "*?["):
            matches = [Path(p) for p in glob.glob(text, recursive=True)]
        elif cand.is_dir():
            matches = [p for p in cand.rglob("*") if p.is_file()]
        elif cand.is_file():
            matches = [cand]
        for m in matches:
            if m.is_file():
                rp = str(m.resolve()) if m.exists() else str(m)
                if rp not in seen:
                    seen.add(rp)
                    found.append(m)
        if found:
            break
    found = _by_mtime_desc(found)
    return found


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_name(source: Path) -> str:
    short = hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:8]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", source.name)
    if not name:
        name = "session"
    return f"{short}_{name}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover session files and snapshot them.")
    parser.add_argument("--config", default="audit.config.json", help="Path to audit config JSON")
    args = parser.parse_args(argv)

    config_path = Path(args.config).expanduser()
    if not config_path.is_file():
        print(f"error: config not found: {args.config}", file=sys.stderr)
        return 2
    try:
        config = load_config(config_path)
    except (OSError, ValueError) as exc:
        print(f"error: could not read config: {exc}", file=sys.stderr)
        return 2

    config_dir = config_path.resolve().parent if config_path.is_absolute() else (Path.cwd() / config_path).resolve().parent
    base = resolve_base(config_path)
    data_dir_raw = str(config.get("data_dir") or "data")
    data_dir = Path(data_dir_raw).expanduser()
    if not data_dir.is_absolute():
        data_dir = base / data_dir
    snapshot_root = data_dir / "raw_snapshot"

    entries: list[dict] = []
    exclusions: list[dict] = []
    counts: dict[str, int] = {}
    searched_paths: list[str] = []

    for cli in config.get("clis") or []:
        if not isinstance(cli, dict) or not cli.get("enabled", True):
            continue
        cli_id = str(cli.get("id") or "cli")
        fmt = str(cli.get("format") or "generic_jsonl")
        min_bytes = int(cli.get("min_bytes") or 0)
        max_sessions = int(cli.get("max_sessions") or 0)
        include_re = str(cli.get("include_regex") or "")
        exclude_re = str(cli.get("exclude_regex") or "")
        try:
            include_pat = re.compile(include_re) if include_re else None
        except re.error as exc:
            print(f"error: invalid include_regex for cli '{cli_id}': {exc}", file=sys.stderr)
            return 2
        try:
            exclude_pat = re.compile(exclude_re) if exclude_re else None
        except re.error as exc:
            print(f"error: invalid exclude_regex for cli '{cli_id}': {exc}", file=sys.stderr)
            return 2

        discovered: list[Path] = []
        seen_paths: set[str] = set()
        for raw in cli.get("paths") or []:
            searched_paths.append(str(raw))
            for cand in resolve_candidate(str(raw), base, config_dir):
                key = str(cand.resolve()) if cand.exists() else str(cand)
                if key not in seen_paths:
                    seen_paths.add(key)
                    discovered.append(cand)
        discovered = _by_mtime_desc(discovered)

        kept = 0
        for source in discovered:
            try:
                size = source.stat().st_size
            except OSError:
                exclusions.append({"cli_id": cli_id, "path": str(source), "reason": "stat_failed"})
                continue
            text_path = str(source)
            if size < min_bytes:
                exclusions.append({"cli_id": cli_id, "path": text_path, "reason": "below_min_bytes", "size_bytes": size})
                continue
            if include_pat and not include_pat.search(text_path):
                exclusions.append({"cli_id": cli_id, "path": text_path, "reason": "include_regex_mismatch"})
                continue
            if exclude_pat and exclude_pat.search(text_path):
                exclusions.append({"cli_id": cli_id, "path": text_path, "reason": "exclude_regex_match"})
                continue
            if max_sessions and kept >= max_sessions:
                exclusions.append({"cli_id": cli_id, "path": text_path, "reason": "over_max_sessions"})
                continue
            kept += 1
            dest_dir = snapshot_root / cli_id
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / safe_name(source)
            shutil.copyfile(source, dest)
            entries.append({
                "cli_id": cli_id,
                "format": fmt,
                "source_path": text_path,
                "snapshot_path": str(dest),
                "size_bytes": size,
                "sha256": sha256_file(dest),
            })
        counts[cli_id] = kept
        print(f"{cli_id}: discovered={len(discovered)} kept={kept}")

    if not entries:
        searched = ", ".join(searched_paths) if searched_paths else "(no enabled CLIs or no paths configured)"
        print(
            f"error: no session files found (0 matches across all enabled CLIs). Searched paths: {searched}",
            file=sys.stderr,
        )
        return 2

    data_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": str(config.get("schema_version") or "1.0"),
        "project_name": str(config.get("project_name") or ""),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_dir": str(data_dir),
        "counts": counts,
        "total_snapshots": len(entries),
        "entries": entries,
        "exclusions": exclusions,
    }
    manifest_path = data_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"manifest: {manifest_path}")
    print(f"total_snapshots: {len(entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
