#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REQUIRED_KEYS = ["schema_version", "decisions", "trail", "interactions"]
OPEN_TAG = '<script type="application/json" id="catalogData">'


def escape_json_for_html(payload: str) -> str:
    # Escape every '<' (and '>', '&', U+2028/U+2029) so payload text can never
    # break out of the <script type="application/json"> block, e.g. via
    # '</script>', '<!--<script>' or '<script>' sequences. \uXXXX escapes are
    # valid inside JSON strings, so JSON.parse recovers the original value.
    return (
        payload.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Embed a catalog JSON into an HTML workbench template.")
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--template", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    catalog_path = Path(args.catalog).expanduser()
    template_path = Path(args.template).expanduser()
    output_path = Path(args.output).expanduser()

    if not catalog_path.is_file():
        print(f"error: catalog not found: {args.catalog}", file=sys.stderr)
        return 2
    if not template_path.is_file():
        print(f"error: template not found: {args.template}", file=sys.stderr)
        return 2
    try:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: could not read catalog: {exc}", file=sys.stderr)
        return 2
    if not isinstance(catalog, dict):
        print("error: catalog must be a JSON object", file=sys.stderr)
        return 2
    missing = [k for k in REQUIRED_KEYS if k not in catalog]
    if missing:
        print(f"error: catalog missing required keys: {','.join(missing)}", file=sys.stderr)
        return 2

    try:
        template = template_path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"error: could not read template: {exc}", file=sys.stderr)
        return 2

    payload = escape_json_for_html(json.dumps(catalog, ensure_ascii=False))
    pattern = re.compile(r'<script\s+type="application/json"\s+id="catalogData"[^>]*>.*?</script\s*>', flags=re.DOTALL | re.IGNORECASE)
    block = f"{OPEN_TAG}\n{payload}\n</script>"
    if pattern.search(template):
        output = pattern.sub(lambda m: block, template, count=1)
    elif OPEN_TAG in template:
        idx = template.index(OPEN_TAG)
        end = template.find("</script>", idx)
        if end == -1:
            output = template[:idx] + block + template[idx + len(OPEN_TAG):]
        else:
            output = template[:idx] + block + template[end + len("</script>"):]
    elif "</body>" in template:
        output = template.replace("</body>", block + "\n</body>", 1)
    else:
        output = template.rstrip() + "\n" + block + "\n"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output, encoding="utf-8")
    print(f"workbench: {output_path} ({output_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
