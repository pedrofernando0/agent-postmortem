#!/usr/bin/env python3
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

CLI_CATALOG = [
    {"id": "claude", "label": "Claude Code", "format": "claude_jsonl", "paths": ["~/.claude/projects/**/*.jsonl"]},
    {"id": "agy", "label": "Antigravity (AGY)", "format": "agy_jsonl", "paths": ["~/.gemini/antigravity-cli/brain/**/*.jsonl", "~/.gemini/antigravity/brain/**/*.jsonl"]},
    {"id": "codex", "label": "Codex CLI", "format": "codex_jsonl", "paths": ["~/.codex/sessions/**/*.jsonl"]},
    {"id": "opencode", "label": "OpenCode", "format": "opencode_json", "paths": ["~/.local/share/opencode/storage/session/**/*.json"]},
    {"id": "markdown_logs", "label": "Markdown logs", "format": "markdown", "paths": ["logs/**/*.md"]},
    {"id": "generic", "label": "Generic JSONL", "format": "generic_jsonl", "paths": ["sessions/**/*.jsonl"]},
]

PAIN_POINTS = [
    "rule_ignored_by_agent",
    "rule_contradiction_or_ambiguity",
    "manual_labor_in_main",
    "orchestration_or_delegation_failure",
    "subagent_cap_or_effort_violation",
    "banned_command_or_model",
    "quota_timeout_stall_or_watcher",
    "hook_error_or_friction",
    "repeated_user_reinforcement",
    "missing_verification_or_hallucination",
    "language_ai_tell_or_style",
    "secret_or_pii_exposure",
    "automation_opportunity",
]

DEFAULT_PAIN_POINTS = [
    "rule_ignored_by_agent",
    "manual_labor_in_main",
    "orchestration_or_delegation_failure",
    "missing_verification_or_hallucination",
    "repeated_user_reinforcement",
    "automation_opportunity",
]

TEXT = {
    "en": {
        "welcome": "agent-postmortem setup wizard",
        "project_name": "Project name [my-project]: ",
        "output_lang": "Output language (en or pt-BR) [en]: ",
        "privacy_tier": "Privacy tier (local_only, redacted_cloud, strict_airgapped) [local_only]: ",
        "date_format": "Date format (DD/MM/YYYY or YYYY-MM-DD) [YYYY-MM-DD]: ",
        "use_cli": "Use {label}?",
        "pain_point": "Track pain point {name}?",
        "stack_notes": "OS/stack notes (optional, stored in audit backend notes) []: ",
        "redact": "Redact {name}?",
        "backend_mode": "Audit backend mode (manual_copy, opencode, claude_subagent, codex, gemini, local_openai) [manual_copy]: ",
        "backend_model": "Audit backend model (optional) []: ",
        "rules_files": "Rules files, comma separated [CLAUDE.md,AGENTS.md,GEMINI.md,.cursorrules]: ",
        "yes_no": " [y/N]: ",
        "detected": "Detected local log files (count only, contents are not read):",
        "none_found": "  (none found)",
        "written": "Wrote config to {path}",
        "next": "Next commands:",
        "invalid_choice": "Please answer n or y, or just press Enter for the default.",
    },
    "pt-BR": {
        "welcome": "Assistente de configuração do agent-postmortem",
        "project_name": "Nome do projeto [my-project]: ",
        "output_lang": "Idioma de saída (en ou pt-BR) [en]: ",
        "privacy_tier": "Nível de privacidade (local_only, redacted_cloud, strict_airgapped) [local_only]: ",
        "date_format": "Formato de data (DD/MM/YYYY ou YYYY-MM-DD) [YYYY-MM-DD]: ",
        "use_cli": "Você usa {label}?",
        "pain_point": "Acompanhar o problema {name}?",
        "stack_notes": "Notas de SO/stack (opcional, salvo nas notas do backend) []: ",
        "redact": "Redigir {name}?",
        "backend_mode": "Modo do backend de auditoria (manual_copy, opencode, claude_subagent, codex, gemini, local_openai) [manual_copy]: ",
        "backend_model": "Modelo do backend de auditoria (opcional) []: ",
        "rules_files": "Arquivos de regras, separados por vírgula [CLAUDE.md,AGENTS.md,GEMINI.md,.cursorrules]: ",
        "yes_no": " [s/N]: ",
        "detected": "Arquivos de log local detectados (apenas contagem, conteúdo não é lido):",
        "none_found": "  (nenhum encontrado)",
        "written": "Configuração escrita em {path}",
        "next": "Próximos comandos:",
        "invalid_choice": "Responda s ou n, ou pressione Enter para o padrão.",
    },
}


def t(lang: str, key: str) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, TEXT["en"].get(key, key))


def detect_counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for cli in CLI_CATALOG:
        total = 0
        for raw in cli["paths"]:
            expanded = str(Path(raw).expanduser())
            if any(ch in expanded for ch in "*?["):
                total += len([p for p in glob.glob(expanded, recursive=True) if Path(p).is_file()])
            elif Path(expanded).is_file():
                total += 1
        counts[cli["id"]] = total
    return counts


def print_detection(lang: str) -> None:
    print(t(lang, "detected"))
    counts = detect_counts()
    any_found = False
    for cli in CLI_CATALOG:
        n = counts.get(cli["id"], 0)
        if n:
            any_found = True
            print(f"  {cli['label']}: {n} file(s)")
    if not any_found:
        print(t(lang, "none_found"))


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def ask_yes_no(prompt: str, lang: str, default: bool = False) -> bool:
    suffix = t(lang, "yes_no")
    if default:
        suffix = suffix.replace("N", "Y")
    while True:
        raw = ask(prompt + suffix).lower()
        if not raw:
            return default
        if raw in ("y", "yes", "s", "sim"):
            return True
        if raw in ("n", "no", "nao", "não"):
            return False
        print(t(lang, "invalid_choice"))


def default_config(lang: str) -> dict:
    return {
        "schema_version": "1.0",
        "project_name": "my-project",
        "output_lang": "en" if lang == "en" else "pt-BR",
        "privacy_tier": "local_only",
        "date_format": "YYYY-MM-DD",
        "clis": [
            {
                "id": c["id"],
                "enabled": c["id"] in ("claude", "agy"),
                "label": c["label"],
                "paths": list(c["paths"]),
                "format": c["format"],
                "max_sessions": 50,
                "min_bytes": 1024,
                "include_regex": "",
                "exclude_regex": "",
            }
            for c in CLI_CATALOG
        ],
        "rules_files": ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules"],
        "pain_points": list(DEFAULT_PAIN_POINTS),
        "redaction": {
            "api_keys": True,
            "jwts": True,
            "emails": True,
            "cpf_br": True,
            "ssn_us": True,
            "phone_numbers": True,
            "base64_images": True,
            "home_paths": True,
        },
        "chunking": {"max_chars": 45000, "max_result_normal": 650, "max_result_error": 1800},
        "audit_backend": {"mode": "manual_copy", "model": "", "notes": ""},
        "data_dir": "data",
        "work_dir": "runs",
        "custom_banned_patterns": [r"\bsudo\s+rm\b", r"\brm\s+-rf\s+/\s*$", r"DROP\s+TABLE"],
    }


def demo_config(lang: str) -> dict:
    cfg = default_config(lang)
    cfg["project_name"] = "agent-postmortem-demo"
    cfg["clis"] = [
        {
            "id": "claude",
            "enabled": True,
            "label": "Claude Code (demo)",
            "paths": ["examples/demo_sessions/claude_demo_01.jsonl"],
            "format": "claude_jsonl",
            "max_sessions": 10,
            "min_bytes": 0,
            "include_regex": "",
            "exclude_regex": "",
        },
        {
            "id": "agy",
            "enabled": True,
            "label": "Antigravity (AGY demo)",
            "paths": ["examples/demo_sessions/agy_demo_01.jsonl"],
            "format": "agy_jsonl",
            "max_sessions": 10,
            "min_bytes": 0,
            "include_regex": "",
            "exclude_regex": "",
        },
        {
            "id": "generic_markdown",
            "enabled": True,
            "label": "Generic Markdown (demo)",
            "paths": ["examples/demo_sessions/generic_demo_01.md"],
            "format": "markdown",
            "max_sessions": 10,
            "min_bytes": 0,
            "include_regex": "",
            "exclude_regex": "",
        },
    ]
    cfg["rules_files"] = ["examples/demo_rules/AGENTS.md"]
    cfg["pain_points"] = [
        "rule_ignored_by_agent",
        "rule_contradiction_or_ambiguity",
        "manual_labor_in_main",
        "orchestration_or_delegation_failure",
        "subagent_cap_or_effort_violation",
        "banned_command_or_model",
        "quota_timeout_stall_or_watcher",
        "hook_error_or_friction",
        "repeated_user_reinforcement",
        "missing_verification_or_hallucination",
        "automation_opportunity",
    ]
    cfg["data_dir"] = "demo_out/data"
    cfg["work_dir"] = "demo_out/runs"
    cfg["audit_backend"] = {
        "mode": "manual_copy",
        "model": "",
        "notes": "Demo config. Run the pipeline in order, then answer the briefs in demo_out/runs/briefs/pass1.",
    }
    return cfg


def interactive_config(lang: str) -> dict:
    print(t(lang, "welcome"))
    print_detection(lang)
    cfg = default_config(lang)

    raw = ask(t(lang, "project_name"))
    if raw:
        cfg["project_name"] = raw
    raw = ask(t(lang, "output_lang"))
    if raw in ("en", "pt-BR"):
        cfg["output_lang"] = raw
    raw = ask(t(lang, "privacy_tier"))
    if raw in ("local_only", "redacted_cloud", "strict_airgapped"):
        cfg["privacy_tier"] = raw
    raw = ask(t(lang, "date_format"))
    if raw in ("DD/MM/YYYY", "YYYY-MM-DD"):
        cfg["date_format"] = raw

    for cli in cfg["clis"]:
        default_on = cli["id"] in ("claude", "agy")
        cli["enabled"] = ask_yes_no(t(lang, "use_cli").format(label=cli["label"]), lang, default=default_on)

    selected_pain = []
    for name in PAIN_POINTS:
        if ask_yes_no(t(lang, "pain_point").format(name=name), lang, default=name in DEFAULT_PAIN_POINTS):
            selected_pain.append(name)
    cfg["pain_points"] = selected_pain

    notes = ask(t(lang, "stack_notes"))
    raw = ask(t(lang, "backend_mode"))
    mode = raw if raw in ("manual_copy", "opencode", "claude_subagent", "codex", "gemini", "local_openai") else "manual_copy"
    model = ask(t(lang, "backend_model"))
    cfg["audit_backend"] = {"mode": mode, "model": model, "notes": notes}

    for key in list(cfg["redaction"].keys()):
        cfg["redaction"][key] = ask_yes_no(t(lang, "redact").format(name=key), lang, default=True)

    raw = ask(t(lang, "rules_files"))
    if raw:
        cfg["rules_files"] = [p.strip() for p in raw.split(",") if p.strip()]
    return cfg


def next_commands(config_path: str, work_dir: str = "runs") -> list[str]:
    w = work_dir.rstrip("/") or "runs"
    return [
        f"python3 pipeline/01_discover_snapshot.py --config {config_path}",
        f"python3 pipeline/02_normalize_redact_chunk.py --config {config_path}",
        f"python3 pipeline/03_snapshot_rules.py --config {config_path}",
        f"python3 pipeline/04_build_briefs.py --config {config_path}",
        f"# Answer each brief in {w}/briefs/pass1, then run the per-row validator command from column 5 of {w}/queue_pass1.tsv",
        f"python3 pipeline/06_aggregate_and_adversarial.py --config {config_path}",
        f"python3 pipeline/06b_apply_pass2_and_brief_catalog.py --config {config_path} --pass2-dir {w}/answers/pass2",
        f"# Author {w}/catalog.json from {w}/briefs/catalog_authoring.md, validate it, then build the workbench:",
        f"python3 pipeline/06b_apply_pass2_and_brief_catalog.py --validate-catalog {w}/catalog.json",
        f"python3 pipeline/07_build_workbench.py --catalog {w}/catalog.json --template templates/workbench.html --output {w}/workbench.html",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive setup wizard for agent-postmortem.")
    parser.add_argument("--non-interactive", action="store_true", help="Write a config with defaults, no prompts")
    parser.add_argument("--demo", action="store_true", help="Write a ready demo config pointing at examples/")
    parser.add_argument("--config", default=None, help="Config path to write (alias for --output)")
    parser.add_argument("--output", default=None, help="Config path to write")
    parser.add_argument("--lang", choices=["en", "pt-BR"], default="en")
    args = parser.parse_args(argv)

    lang = args.lang
    if args.demo:
        cfg = demo_config(lang)
        default_out = "audit.config.demo.json"
    elif args.non_interactive:
        cfg = default_config(lang)
        default_out = "audit.config.json"
    else:
        cfg = interactive_config(lang)
        default_out = "audit.config.json"
        if cfg.get("output_lang") in ("en", "pt-BR"):
            lang = str(cfg["output_lang"])

    out = args.output or args.config or default_out
    out_path = Path(out).expanduser()
    if out_path.parent and str(out_path.parent) not in ("", "."):
        out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(t(lang, "written").format(path=out))
    print(t(lang, "next"))
    for cmd in next_commands(out, str(cfg.get("work_dir", "runs"))):
        print(cmd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
