#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, dict) else {}


def resolve_data_dir(config: dict, config_path: Path) -> Path:
    raw = str(config.get("data_dir") or "data")
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    return p


sys.path.insert(0, str(Path(__file__).resolve().parent))
from redaction_patterns import SecretRedactor as Redactor  # noqa: E402


def content_to_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, (int, float, bool)):
        return str(content)
    if isinstance(content, list):
        parts = []
        for item in content:
            parts.append(content_to_text(item))
        return "\n".join(p for p in parts if p)
    if isinstance(content, dict):
        for key in ("text", "content", "output", "result", "message"):
            if key in content and isinstance(content[key], (str, list)):
                prefix = ""
                if content.get("type") == "tool_use":
                    prefix = f"tool_use {content.get('name', '')} input={json.dumps(content.get('input', {}), ensure_ascii=False)}"
                    rest = content_to_text(content[key]) if key != "input" else ""
                    return (prefix + "\n" + rest).strip()
                return content_to_text(content[key])
        if content.get("type") == "tool_use":
            return f"tool_use {content.get('name', '')} input={json.dumps(content.get('input', {}), ensure_ascii=False)}"
        if content.get("type") == "tool_result":
            return content_to_text(content.get("content", ""))
        return json.dumps(content, ensure_ascii=False)
    return str(content)


def extract_events_from_obj(obj, fmt: str) -> list[dict]:
    events: list[dict] = []

    def add(role: str, kind: str, text: str, is_error: bool = False) -> None:
        text = (text or "").strip()
        if text:
            events.append({"role": role or "unknown", "kind": kind or "text", "text": text, "is_error": bool(is_error)})

    def from_block(block, default_role: str) -> None:
        if isinstance(block, str):
            add(default_role, "text", block)
            return
        if not isinstance(block, dict):
            add(default_role, "text", content_to_text(block))
            return
        btype = str(block.get("type") or "")
        role = str(block.get("role") or default_role)
        if btype == "tool_use":
            add(role, "tool_call", f"tool_use {block.get('name', '')} input={json.dumps(block.get('input', {}), ensure_ascii=False)}")
        elif btype == "tool_result":
            add(role, "tool_result", content_to_text(block.get("content")), bool(block.get("is_error")))
        elif btype in ("tool_call", "function_call"):
            add(role, "tool_call", f"tool_call {block.get('name', '')} {content_to_text(block.get('input') or block.get('arguments') or block.get('content') or '')}")
        elif btype in ("tool_output", "function_call_output"):
            add(role, "tool_result", content_to_text(block.get("output") or block.get("content")), bool(block.get("is_error")))
        else:
            txt = None
            for key in ("text", "content", "message", "output"):
                if block.get(key) is not None:
                    txt = content_to_text(block.get(key))
                    break
            if txt is None:
                txt = content_to_text(block)
            add(role, btype or "text", txt, bool(block.get("is_error")))

    def walk(node, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(node, list):
            for item in node:
                walk(item, depth + 1)
            return
        if not isinstance(node, dict):
            return
        payload = node.get("payload") if isinstance(node.get("payload"), dict) else node
        target = payload if payload is not node else node
        role = str(target.get("role") or node.get("role") or "")
        ntype = str(target.get("type") or node.get("type") or "")
        if str(node.get("type") or "") in ("response_item", "event_msg"):
            walk(target, depth + 1)
            return
        content = None
        for key in ("content", "text", "message", "input_text", "output_text"):
            if target.get(key) is not None:
                content = target.get(key)
                break
        if content is not None:
            if isinstance(content, list):
                for item in content:
                    from_block(item, role or "user")
            else:
                from_block(content, role or "user")
            if target is not node and content is None:
                walk(target, depth + 1)
            return
        if target.get("tool_calls") is not None:
            walk(target.get("tool_calls"), depth + 1)
            txt = content_to_text(target.get("name", ""))
            if txt:
                add(role or "assistant", "tool_call", txt)
            return
        if ntype in ("tool_use", "tool_call", "function_call"):
            from_block(target, role or "assistant")
            return
        if ntype in ("tool_result", "tool_output", "function_call_output"):
            from_block(target, role or "user")
            return
        for key in ("messages", "items", "events", "records"):
            if isinstance(target.get(key), list):
                walk(target.get(key), depth + 1)
                return
        txt = content_to_text(target)
        if txt and txt != "{}":
            add(role or ntype or "unknown", "text", txt)

    walk(obj)
    return events


def parse_file(path: Path, fmt: str) -> list[dict]:
    events: list[dict] = []
    if fmt == "markdown" or fmt.endswith("_md") or fmt.endswith("markdown"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        current_role = "unknown"
        buf: list[str] = []

        def flush() -> None:
            if buf:
                joined = "\n".join(buf).strip()
                if joined:
                    events.append({"role": current_role, "kind": "text", "text": joined, "is_error": False})
                buf.clear()

        for line in text.splitlines():
            low = line.strip().lower()
            if line.startswith("## "):
                flush()
                current_role = "user" if "user" in low else ("assistant" if "assistant" in low else "unknown")
                buf.append(line)
            elif line.startswith("# "):
                flush()
                current_role = "unknown"
                buf.append(line)
            else:
                buf.append(line)
        flush()
        return events

    raw = path.read_text(encoding="utf-8", errors="ignore")
    stripped = raw.strip()
    if not stripped:
        return events
    if fmt == "opencode_json" and (path.suffix == ".json"):
        try:
            obj = json.loads(stripped)
        except ValueError:
            obj = None
        if obj is not None:
            events.extend(extract_events_from_obj(obj, fmt))
            if events:
                return events
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        evs = extract_events_from_obj(obj, fmt)
        for ev in evs:
            events.append(ev)
    if not events and stripped.startswith(("[", "{")):
        try:
            obj = json.loads(stripped)
            events.extend(extract_events_from_obj(obj, fmt))
        except ValueError:
            pass
    return events


def sanitize_id(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return cleaned or "session"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Normalize, redact, generate telemetry, and chunk transcripts.")
    parser.add_argument("--config", default="audit.config.json")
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

    data_dir = resolve_data_dir(config, config_path)
    chunking = config.get("chunking") if isinstance(config.get("chunking"), dict) else {}
    max_chars = int(chunking.get("max_chars") or 45000)
    if max_chars < 1000:
        max_chars = 1000
    redaction_flags = config.get("redaction") if isinstance(config.get("redaction"), dict) else {}
    banned_raw = config.get("custom_banned_patterns") or []
    banned_pats = []
    for pat in banned_raw:
        try:
            banned_pats.append(re.compile(str(pat)))
        except re.error:
            continue

    manifest_path = data_dir / "manifest.json"
    if not manifest_path.is_file():
        print(
            f"error: manifest not found: {manifest_path}. "
            "Run pipeline/01_discover_snapshot.py first to create it.",
            file=sys.stderr,
        )
        return 2
    entries: list[dict] = []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = manifest.get("entries") or []
    except (OSError, ValueError) as exc:
        print(f"error: could not read manifest {manifest_path}: {exc}", file=sys.stderr)
        return 2

    chunks_dir = data_dir / "chunks"
    normalized_dir = data_dir / "normalized"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    normalized_dir.mkdir(parents=True, exist_ok=True)

    telemetry_sessions: list[dict] = []
    chunk_index: list[dict] = []
    total_redactions: Counter = Counter()

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        snapshot_raw = str(entry.get("snapshot_path") or "")
        snap_path = Path(snapshot_raw).expanduser()
        if not snap_path.is_absolute():
            snap_path = Path.cwd() / snap_path
        if not snap_path.is_file():
            continue
        fmt = str(entry.get("format") or "generic_jsonl")
        cli_id = str(entry.get("cli_id") or "cli")
        session_id = sanitize_id(snap_path.stem)
        try:
            raw_events = parse_file(snap_path, fmt)
        except OSError:
            continue

        redactor = Redactor(redaction_flags)
        norm_events: list[dict] = []
        human_turns = 0
        assistant_blocks = 0
        tool_calls = 0
        tool_errors = 0
        hook_blocks = 0
        quota_signals = 0
        timeout_signals = 0
        em_dash_count = 0
        banned_hits = 0

        for idx, ev in enumerate(raw_events, start=1):
            raw_text = ev.get("text") or ""
            em_dash_count += raw_text.count("\u2014")
            for pat in banned_pats:
                banned_hits += len(pat.findall(raw_text))
            text = redactor.redact(raw_text)
            role = str(ev.get("role") or "unknown")
            kind = str(ev.get("kind") or "text")
            is_error = bool(ev.get("is_error"))
            low = text.lower()
            if role == "user" and kind == "text":
                human_turns += 1
            if role == "assistant":
                assistant_blocks += 1
            if kind == "tool_call" or "tool_use " in low or low.startswith("tool_call"):
                tool_calls += 1
            if kind == "tool_result" and is_error:
                tool_errors += 1
            elif kind == "tool_result" and ("error" in low or "exited with code 2" in low):
                tool_errors += 1
            if "hook" in low and ("error" in low or "block" in low or "exited" in low):
                hook_blocks += 1
            if "429" in text or "quota" in low or "rate limit" in low or "too many requests" in low:
                quota_signals += 1
            if "timeout" in low or "timed out" in low or "stall" in low:
                timeout_signals += 1
            norm_events.append({
                "event_id": f"{session_id}#E{idx:04d}",
                "role": role,
                "kind": kind,
                "text": text,
                "is_error": is_error,
            })

        # Write a readable normalized transcript.
        transcript_lines = [f"# {session_id}", f"format: {fmt}", f"cli: {cli_id}", ""]
        for ev in norm_events:
            transcript_lines.append(f"## {ev['event_id']} [{ev['role']}/{ev['kind']}]")
            transcript_lines.append(ev["text"])
            transcript_lines.append("")
        (normalized_dir / f"{session_id}.md").write_text("\n".join(transcript_lines), encoding="utf-8")

        counts = dict(redactor.counts)
        for k, v in counts.items():
            total_redactions[k] += v
        telemetry_sessions.append({
            "session_id": session_id,
            "cli_id": cli_id,
            "format": fmt,
            "snapshot_path": snapshot_raw,
            "event_count": len(norm_events),
            "human_turns": human_turns,
            "assistant_blocks": assistant_blocks,
            "tool_calls": tool_calls,
            "tool_errors": tool_errors,
            "hook_blocks": hook_blocks,
            "quota_429_signals": quota_signals,
            "timeout_stall_signals": timeout_signals,
            "em_dash_count": em_dash_count,
            "banned_pattern_hits": banned_hits,
            "redaction_counts": counts,
        })

        # Chunk at event boundaries.
        chunk_no = 1
        cur_lines: list[str] = []
        cur_ids: list[str] = []
        cur_len = 0

        def flush_chunk() -> None:
            nonlocal chunk_no, cur_lines, cur_ids, cur_len
            if not cur_lines:
                return
            chunk_id = f"{session_id}__chunk_{chunk_no:03d}"
            content = "\n".join(cur_lines).rstrip() + "\n"
            (chunks_dir / f"{chunk_id}.md").write_text(content, encoding="utf-8")
            chunk_index.append({
                "chunk_id": chunk_id,
                "path": f"chunks/{chunk_id}.md",
                "session_id": session_id,
                "cli_id": cli_id,
                "format": fmt,
                "chars": len(content),
                "event_count": len(cur_ids),
                "event_ids": list(cur_ids),
            })
            chunk_no += 1
            cur_lines = []
            cur_ids = []
            cur_len = 0

        header = f"# {session_id} chunk"
        for ev in norm_events:
            block = f"## {ev['event_id']} [{ev['role']}/{ev['kind']}]\n{ev['text']}\n"
            # Hard-split a single oversized event so the size cap still holds.
            pieces = [block]
            if len(block) > max_chars:
                pieces = []
                start = 0
                while start < len(block):
                    pieces.append(block[start:start + max_chars])
                    start += max_chars
            for piece in pieces:
                extra = len(piece) + 1 + (len(header) + 1 if not cur_lines else 0)
                if cur_lines and cur_len + extra > max_chars:
                    flush_chunk()
                if not cur_lines:
                    cur_lines.append(header)
                    cur_len += len(header) + 1
                cur_lines.append(piece.rstrip("\n"))
                cur_ids.append(ev["event_id"])
                cur_len += len(piece) + 1
        flush_chunk()

    telemetry = {
        "schema_version": str(config.get("schema_version") or "1.0"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sessions": telemetry_sessions,
        "totals": {
            "sessions": len(telemetry_sessions),
            "chunks": len(chunk_index),
            "redaction_counts": dict(total_redactions),
        },
    }
    (normalized_dir / "telemetry.json").write_text(json.dumps(telemetry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (chunks_dir / "index.json").write_text(json.dumps({"schema_version": "1.0", "chunks": chunk_index}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"sessions: {len(telemetry_sessions)}")
    print(f"chunks: {len(chunk_index)}")
    print(f"telemetry: {normalized_dir / 'telemetry.json'}")
    print(f"chunk_index: {chunks_dir / 'index.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
