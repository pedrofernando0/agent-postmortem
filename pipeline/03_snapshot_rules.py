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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Freeze rules files into a snapshot.")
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

    config_dir = (Path.cwd() / config_path).resolve().parent if not config_path.is_absolute() else config_path.resolve().parent
    data_raw = str(config.get("data_dir") or "data")
    data_dir = Path(data_raw).expanduser()
    if not data_dir.is_absolute():
        data_dir = Path.cwd() / data_dir
    snap_dir = data_dir / "rules_snapshot"
    snap_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict] = []
    for raw in config.get("rules_files") or []:
        pattern = str(raw)
        expanded = Path(pattern).expanduser()
        candidates: list[Path] = []
        bases = [Path.cwd(), config_dir] if not expanded.is_absolute() else [Path("/")]
        found_any = False
        for base in bases:
            cand = expanded if expanded.is_absolute() else base / expanded
            text = str(cand)
            matches: list[Path] = []
            if any(ch in text for ch in "*?["):
                matches = [Path(p) for p in sorted(glob.glob(text, recursive=True))]
            elif cand.is_file():
                matches = [cand]
            elif cand.is_dir():
                matches = [p for p in sorted(cand.rglob("*")) if p.is_file()]
            matches = [m for m in matches if m.is_file()]
            if matches:
                candidates = matches
                found_any = True
                break
        if not found_any:
            entries.append({
                "source_path": pattern,
                "snapshot_path": "",
                "sha256": "",
                "size_bytes": 0,
                "status": "missing",
            })
            print(f"missing: {pattern}")
            continue
        for source in candidates:
            safe = re.sub(r"[^A-Za-z0-9._-]+", "_", source.name) or "rules"
            short = hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:8]
            dest = snap_dir / f"{short}_{safe}"
            shutil.copyfile(source, dest)
            entries.append({
                "source_path": str(source),
                "snapshot_path": str(dest),
                "sha256": sha256_file(dest),
                "size_bytes": dest.stat().st_size,
                "status": "ok",
            })
            print(f"ok: {source}")

    index = {
        "schema_version": str(config.get("schema_version") or "1.0"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "entries": entries,
    }
    (snap_dir / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"rules_snapshot: {snap_dir / 'index.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
