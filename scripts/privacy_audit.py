#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from redaction_patterns import detect_line  # noqa: E402

SKIP_DIRS = {".git", "node_modules", "__pycache__", "demo_out", ".venv", "venv"}
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz",
    ".tar", ".whl", ".exe", ".bin", ".so", ".dylib", ".class", ".pyc",
}
# Placeholder home usernames (alice/bob/example) are tolerated only inside
# these contexts; real usernames are hits everywhere.
PLACEHOLDER_HOME_CONTEXTS = {"tests", "docs", "examples"}


def iter_files(root: Path):
    root_resolved = root.resolve() if root.exists() else root
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        try:
            rel = path.resolve().relative_to(root_resolved)
        except ValueError:
            rel_parts = path.parts
        else:
            rel_parts = rel.parts
        # SKIP_DIRS is judged strictly relative to the scanned root: an
        # ancestor folder named e.g. "venv" must never skip everything.
        if any(part in SKIP_DIRS for part in rel_parts[:-1]):
            continue
        if rel_parts and rel_parts[0] in SKIP_DIRS:
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        yield path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan files for secrets and personal data. Never prints matched secrets.")
    parser.add_argument("root_dir", nargs="?", default=".")
    parser.add_argument("--blocklist-file", default=None, help="File with one private term per line to also scan for")
    args = parser.parse_args(argv)

    root = Path(args.root_dir).expanduser()
    if not root.exists():
        print(f"error: root not found: {args.root_dir}", file=sys.stderr)
        return 2

    blocklist: list[str] = []
    if args.blocklist_file:
        bl_path = Path(args.blocklist_file).expanduser()
        try:
            for raw_line in bl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                term = raw_line.strip()
                if term and not term.startswith("#"):
                    blocklist.append(term)
        except OSError as exc:
            print(f"error: could not read blocklist file: {exc}", file=sys.stderr)
            return 2

    hits: list[str] = []
    scanned = 0
    root_resolved = root.resolve() if root.exists() else root
    for path in iter_files(root):
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        scanned += 1
        if b"\x00" in raw[:8192]:
            continue
        # Placeholder home users allowed only in tests/docs/examples contexts.
        try:
            rel_parts = path.resolve().relative_to(root_resolved).parts if root.is_dir() else ()
        except ValueError:
            rel_parts = ()
        allow_placeholder_home = (
            root_resolved.name in PLACEHOLDER_HOME_CONTEXTS
            or any(part in PLACEHOLDER_HOME_CONTEXTS for part in rel_parts[:-1])
        )
        text = raw.decode("utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            rules = detect_line(line, allow_placeholder_home=allow_placeholder_home)
            lowered = line.lower()
            if any(term and term.lower() in lowered for term in blocklist):
                rules.append("blocklist")
            for rule in rules:
                hits.append(f"{path}:{lineno}:{rule}")

    if scanned == 0:
        print(
            f"error: privacy_audit scanned 0 files under {args.root_dir} (nothing to scan)",
            file=sys.stderr,
        )
        return 2
    if hits:
        for hit in hits:
            print(hit)
        print(f"privacy_audit: {len(hits)} hit(s) found")
        return 1
    print(f"privacy_audit: clean (0 hits across {scanned} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
