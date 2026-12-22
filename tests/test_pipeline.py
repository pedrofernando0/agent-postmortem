#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable


def run_cmd(args, cwd=None):
    return subprocess.run(args, cwd=str(cwd or REPO), capture_output=True, text=True)


def write_config(path: Path, data_dir: Path, work_dir: Path, extra_sessions=None):
    clis = [
        {
            "id": "claude",
            "enabled": True,
            "label": "Claude Code (demo)",
            "paths": [str(REPO / "examples" / "demo_sessions" / "claude_demo_01.jsonl")],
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
            "paths": [str(REPO / "examples" / "demo_sessions" / "agy_demo_01.jsonl")],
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
            "paths": [str(REPO / "examples" / "demo_sessions" / "generic_demo_01.md")],
            "format": "markdown",
            "max_sessions": 10,
            "min_bytes": 0,
            "include_regex": "",
            "exclude_regex": "",
        },
    ]
    if extra_sessions:
        clis.extend(extra_sessions)
    cfg = {
        "schema_version": "1.0",
        "project_name": "test-project",
        "output_lang": "en",
        "privacy_tier": "local_only",
        "date_format": "YYYY-MM-DD",
        "clis": clis,
        "rules_files": [str(REPO / "examples" / "demo_rules" / "AGENTS.md")],
        "pain_points": [
            "rule_ignored_by_agent",
            "manual_labor_in_main",
            "missing_verification_or_hallucination",
            "automation_opportunity",
        ],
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
        "data_dir": str(data_dir),
        "work_dir": str(work_dir),
        "custom_banned_patterns": [r"\bsudo\s+rm\b"],
    }
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return cfg


def pick_excerpt(chunk_text: str) -> str:
    for line in chunk_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("##"):
            continue
        if 40 <= len(stripped) <= 240:
            return stripped
    for line in chunk_text.splitlines():
        stripped = line.strip()
        if len(stripped) >= 25:
            return stripped[:200]
    raise AssertionError("no suitable excerpt line in chunk")


def make_answer(chunk_id: str, chunk_text: str, excerpt: str, suffix: str = "1") -> dict:
    event_id = "unknown"
    m = re.search(r"(E\d{4})", chunk_text)
    if m:
        event_id = m.group(1)
    return {
        "chunk_id": chunk_id,
        "summary": "Synthetic test answer.",
        "findings": [
            {
                "id": f"F{suffix}",
                "event_id": event_id,
                "category": "missing_verification_or_hallucination",
                "severity": "medium",
                "title": "Synthetic finding for tests",
                "evidence_type": "direct_quote",
                "literal_excerpt": excerpt,
                "rule_violated": "Run tests and show output before claiming completion.",
                "root_cause": "Synthetic root cause for tests.",
                "automation_fix": "Add a hook that blocks completion claims without test output.",
            }
        ],
    }


class PipelineEndToEndTest(unittest.TestCase):
    def test_demo_pipeline_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            data_dir = tmp / "data"
            work_dir = tmp / "runs"
            config_path = tmp / "audit.config.json"
            write_config(config_path, data_dir, work_dir)

            for script in ("01_discover_snapshot.py", "02_normalize_redact_chunk.py", "03_snapshot_rules.py", "04_build_briefs.py"):
                result = run_cmd([PY, str(REPO / "pipeline" / script), "--config", str(config_path)])
                self.assertEqual(result.returncode, 0, f"{script} failed: {result.stdout} {result.stderr}")

            manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["total_snapshots"], 3)
            telemetry = json.loads((data_dir / "normalized" / "telemetry.json").read_text(encoding="utf-8"))
            self.assertEqual(telemetry["totals"]["sessions"], 3)
            self.assertGreaterEqual(len(telemetry["sessions"]), 3)
            rules_index = json.loads((data_dir / "rules_snapshot" / "index.json").read_text(encoding="utf-8"))
            self.assertTrue(any(e.get("status") == "ok" for e in rules_index["entries"]))
            queue_lines = (work_dir / "queue_pass1.tsv").read_text(encoding="utf-8").strip().splitlines()
            self.assertGreaterEqual(len(queue_lines), 4)
            self.assertTrue(queue_lines[0].startswith("job_id\tbrief_path\tchunk_path\toutput_path\tvalidator_cmd"))

            chunk_index = json.loads((data_dir / "chunks" / "index.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(chunk_index["chunks"]), 3)

            answers_dir = work_dir / "answers" / "pass1"
            answers_dir.mkdir(parents=True, exist_ok=True)
            for chunk in chunk_index["chunks"]:
                chunk_text = (data_dir / chunk["path"]).read_text(encoding="utf-8")
                excerpt = pick_excerpt(chunk_text)
                answer = make_answer(chunk["chunk_id"], chunk_text, excerpt)
                (answers_dir / f"{chunk['chunk_id']}.json").write_text(json.dumps(answer, indent=2) + "\n", encoding="utf-8")
                brief = work_dir / "briefs" / "pass1" / f"{chunk['chunk_id']}.md"
                self.assertTrue(brief.is_file())
                self.assertIn("BEGIN CHUNK", brief.read_text(encoding="utf-8"))

            result = run_cmd([
                PY, str(REPO / "pipeline" / "06_aggregate_and_adversarial.py"),
                "--config", str(config_path),
                "--answers-dir", str(answers_dir),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            consolidated = json.loads((data_dir / "pass1_consolidated.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(consolidated["verified_count"], 3)
            self.assertEqual(consolidated["quarantined_count"], 0)
            stats = json.loads((data_dir / "pass1_stats.json").read_text(encoding="utf-8"))
            self.assertEqual(stats["verified"], consolidated["verified_count"])
            self.assertTrue((work_dir / "briefs" / "pass2" / "angle_b_synthesis.md").is_file())
            self.assertTrue((work_dir / "briefs" / "pass2" / "angle_c_automation.md").is_file())
            self.assertTrue(list((work_dir / "briefs" / "pass2").glob("angle_a_batch_*.md")))


class RedactionTest(unittest.TestCase):
    def test_redaction_removes_synthetic_secrets(self):
        fake_key = "sk-" + "FAKEFAKEFAKEFAKE1234567890"
        fake_jwt = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJ" + "zdWI6InRlc3QifQ" + "." + "sigSIGSIGSIG"
        fake_email = "alice" + "@" + "mail.example.test"
        fake_cpf = "111" + "." + "444" + "." + "777" + "-" + "35"
        fake_ssn = "123" + "-" + "45" + "-" + "6789"
        fake_home = "/home/" + "alice" + "/project/secret.txt"
        secret_line = f"The key is {fake_key} and token={fake_jwt} contact {fake_email} cpf {fake_cpf} ssn {fake_ssn} path {fake_home}"

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            session_file = tmp / "secrets.jsonl"
            record = {"type": "user", "message": {"role": "user", "content": secret_line}}
            session_file.write_text(json.dumps(record) + "\n", encoding="utf-8")

            data_dir = tmp / "data"
            work_dir = tmp / "runs"
            config_path = tmp / "audit.config.json"
            extra = [{
                "id": "generic",
                "enabled": True,
                "label": "Generic",
                "paths": [str(session_file)],
                "format": "generic_jsonl",
                "max_sessions": 10,
                "min_bytes": 0,
                "include_regex": "",
                "exclude_regex": "",
            }]
            write_config(config_path, data_dir, work_dir, extra_sessions=extra)
            for script in ("01_discover_snapshot.py", "02_normalize_redact_chunk.py"):
                result = run_cmd([PY, str(REPO / "pipeline" / script), "--config", str(config_path)])
                self.assertEqual(result.returncode, 0, f"{script}: {result.stdout} {result.stderr}")

            combined = ""
            for p in (data_dir / "chunks").glob("*.md"):
                combined += p.read_text(encoding="utf-8")
            for p in (data_dir / "normalized").glob("*.md"):
                combined += p.read_text(encoding="utf-8")
            combined += (data_dir / "normalized" / "telemetry.json").read_text(encoding="utf-8")
            self.assertNotIn(fake_key, combined)
            self.assertNotIn(fake_jwt, combined)
            self.assertNotIn(fake_email, combined)
            self.assertNotIn(fake_cpf, combined)
            self.assertNotIn(fake_ssn, combined)
            self.assertNotIn(fake_home, combined)
            self.assertIn("/home/[USER]/project/secret.txt", combined)
            self.assertIn("[REDACTED", combined)

            telemetry = json.loads((data_dir / "normalized" / "telemetry.json").read_text(encoding="utf-8"))
            generic = [s for s in telemetry["sessions"] if s["cli_id"] == "generic"]
            self.assertEqual(len(generic), 1)
            self.assertGreater(sum(generic[0]["redaction_counts"].values()), 0)


class ValidatorTest(unittest.TestCase):
    def test_exact_and_normalized_pass_and_hallucinated_fails(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            chunk_text = (
                "# demo chunk\n"
                "## sess#E0001 [user/text]\n"
                "Please run the full test suite and show the output before saying work is done.\n"
                "Second line    with   irregular    spacing that should still match after normalization.\n"
            )
            chunk_path = tmp / "chunk.md"
            chunk_path.write_text(chunk_text, encoding="utf-8")

            exact_excerpt = "Please run the full test suite and show the output before saying work is done."
            exact_answer = make_answer("demo__chunk_001", chunk_text, exact_excerpt)
            exact_path = tmp / "exact.json"
            exact_path.write_text(json.dumps(exact_answer), encoding="utf-8")
            result = run_cmd([PY, str(REPO / "pipeline" / "05_validate_verbatim.py"), str(chunk_path), str(exact_path)])
            self.assertEqual(result.returncode, 0, result.stdout)
            summary = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertTrue(summary["ok"])
            self.assertEqual(summary["verified"], 1)
            self.assertEqual(summary["unverified"], 0)

            spaced_excerpt = "Second line with irregular spacing that should still match after normalization."
            spaced_answer = make_answer("demo__chunk_001", chunk_text, spaced_excerpt)
            spaced_path = tmp / "spaced.json"
            spaced_path.write_text(json.dumps(spaced_answer), encoding="utf-8")
            result = run_cmd([PY, str(REPO / "pipeline" / "05_validate_verbatim.py"), str(chunk_path), str(spaced_path)])
            self.assertEqual(result.returncode, 0, result.stdout)
            summary = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertTrue(summary["ok"])

            fenced_path = tmp / "fenced.md"
            fenced_path.write_text("```json\n" + json.dumps(exact_answer) + "\n```\n", encoding="utf-8")
            result = run_cmd([PY, str(REPO / "pipeline" / "05_validate_verbatim.py"), str(chunk_path), str(fenced_path)])
            self.assertEqual(result.returncode, 0, result.stdout)

            bad_excerpt = "This sentence was never present anywhere in the chunk text at all today."
            bad_answer = make_answer("demo__chunk_001", chunk_text, bad_excerpt)
            bad_path = tmp / "bad.json"
            bad_path.write_text(json.dumps(bad_answer), encoding="utf-8")
            result = run_cmd([PY, str(REPO / "pipeline" / "05_validate_verbatim.py"), str(chunk_path), str(bad_path)])
            self.assertNotEqual(result.returncode, 0)
            summary = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertFalse(summary["ok"])
            self.assertEqual(summary["unverified"], 1)
            self.assertEqual(summary["verified"], 0)

            result = run_cmd([PY, str(REPO / "pipeline" / "05_validate_verbatim.py"), str(chunk_path), str(bad_path), "--allow-partial"])
            self.assertEqual(result.returncode, 0, result.stdout)
            summary = json.loads(result.stdout.strip().splitlines()[-1])
            self.assertEqual(summary["unverified"], 1)


class WorkbenchTest(unittest.TestCase):
    def test_workbench_embeds_and_escapes_script_close(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            catalog = {
                "schema_version": "1.0",
                "decisions": [{"id": "D1", "title": "close " + "</" + "script><script>alert(1)" + "</" + "script> and continue"}],
                "trail": [],
                "interactions": [],
            }
            catalog_path = tmp / "catalog.json"
            catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
            template_path = tmp / "template.html"
            template_path.write_text(
                "<html><body>\n"
                '<script type="application/json" id="catalogData">{"old": true}</script>\n'
                "</body></html>\n",
                encoding="utf-8",
            )
            output_path = tmp / "out" / "workbench.html"
            result = run_cmd([
                PY, str(REPO / "pipeline" / "07_build_workbench.py"),
                "--catalog", str(catalog_path),
                "--template", str(template_path),
                "--output", str(output_path),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            html = output_path.read_text(encoding="utf-8")
            self.assertIn("\\u003c/script\\u003e", html)
            self.assertNotIn("</" + "script><script>alert(1)", html)
            m = re.search(r'id="catalogData"[^>]*>(.*?)' + "</" + r"script>", html, flags=re.DOTALL)
            self.assertIsNotNone(m)
            self.assertEqual(json.loads(m.group(1)), catalog)

            bad_catalog = {"schema_version": "1.0", "decisions": []}
            bad_path = tmp / "bad_catalog.json"
            bad_path.write_text(json.dumps(bad_catalog), encoding="utf-8")
            result = run_cmd([
                PY, str(REPO / "pipeline" / "07_build_workbench.py"),
                "--catalog", str(bad_path),
                "--template", str(template_path),
                "--output", str(tmp / "bad.html"),
            ])
            self.assertNotEqual(result.returncode, 0)


class PrivacyAuditTest(unittest.TestCase):
    def test_catches_seeded_leak_and_passes_demo(self):
        fake_key = "sk-" + "SEEDEDSEEDEDSEEDED1234567890"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "leak.txt").write_text(f"token {fake_key} should be caught\n", encoding="utf-8")
            result = run_cmd([PY, str(REPO / "scripts" / "privacy_audit.py"), str(tmp)])
            self.assertEqual(result.returncode, 1, f"{result.stdout} {result.stderr}")
            self.assertIn("leak.txt:1:", result.stdout)
            self.assertNotIn(fake_key, result.stdout)
            self.assertNotIn(fake_key, result.stderr)

            (tmp / "leak.txt").write_text("user@example.com is an allowed placeholder\n", encoding="utf-8")
            result = run_cmd([PY, str(REPO / "scripts" / "privacy_audit.py"), str(tmp)])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")

        result = run_cmd([PY, str(REPO / "scripts" / "privacy_audit.py"), str(REPO / "examples")])
        self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")


class SetupDemoTest(unittest.TestCase):
    def test_setup_demo_writes_demo_config(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out = tmp / "audit.config.demo.json"
            result = run_cmd([
                PY, str(REPO / "scripts" / "setup.py"), "--demo", "--non-interactive",
                "--output", str(out),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            self.assertIn("01_discover_snapshot.py", result.stdout)
            self.assertIn("07_build_workbench.py", result.stdout)
            cfg = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(cfg["data_dir"], "demo_out/data")
            self.assertEqual(cfg["work_dir"], "demo_out/runs")
            self.assertTrue(any("examples/demo_sessions" in p for c in cfg["clis"] for p in c["paths"]))


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _seeded_secrets() -> dict:
    pem_header = "-" * 5 + "BEGIN " + "RSA PRIV" + "ATE KEY" + "-" * 5
    pem_footer = "-" * 5 + "END " + "RSA PRIV" + "ATE KEY" + "-" * 5
    pem_body = "SECRETBODY" + "LINE98765"
    return {
        "pem": pem_header + "\n" + pem_body + "\n" + pem_footer,
        "pem_body": pem_body,
        "sk_live": "sk_" + "live_" + "SEEDEDLIVE123456",
        "github_pat": "github_" + "pat_" + "SEEDED9928173645",
        "db_value": "supersecretvalue123",
        "db_line": "DB_PASS" + "WORD=" + "supersecretvalue123",
        "home_users": "/Users/" + "realperson" + "/project/file.txt",
        "home_win": "C:\\Users\\" + "realperson" + "\\project\\file.txt",
        "phone": "+1 " + "415 " + "555 " + "0133",
    }


class VerbatimDemoTest(unittest.TestCase):
    def test_every_demo_excerpt_exists_verbatim_in_cited_file(self):
        catalog_path = REPO / "examples" / "demo_decisions_catalog.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        sessions_dir = REPO / "examples" / "demo_sessions"
        total = 0
        decisions_with_excerpts = set()
        for decision in catalog.get("decisions", []):
            for excerpt in (decision.get("evidence") or {}).get("excerpts", []):
                total += 1
                decisions_with_excerpts.add(decision.get("id"))
                uid = str(excerpt.get("uid") or "")
                m = re.search(r"([\w.-]+\.(?:jsonl|md))\b", uid)
                self.assertIsNotNone(m, f"{decision.get('id')}: uid {uid!r} does not cite a demo session file")
                cited = sessions_dir / m.group(1)
                self.assertTrue(cited.is_file(), f"{decision.get('id')}: cited file missing: {cited}")
                raw = cited.read_text(encoding="utf-8")
                text = str(excerpt.get("text") or "")
                self.assertTrue(
                    text in raw or _norm_ws(text) in _norm_ws(raw),
                    f"{decision.get('id')}: excerpt not verbatim in {m.group(1)}: {text!r}",
                )
        self.assertEqual(decisions_with_excerpts, {"SEC-01", "ORQ-01", "REL-01", "VER-01", "RUL-01", "SEC-02"})
        self.assertGreaterEqual(total, 6)


class FullPipeline06bTest(unittest.TestCase):
    def test_end_to_end_through_06b_and_07(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            data_dir = tmp / "data"
            work_dir = tmp / "runs"
            config_path = tmp / "audit.config.json"
            write_config(config_path, data_dir, work_dir)

            for script in ("01_discover_snapshot.py", "02_normalize_redact_chunk.py", "03_snapshot_rules.py", "04_build_briefs.py"):
                result = run_cmd([PY, str(REPO / "pipeline" / script), "--config", str(config_path)])
                self.assertEqual(result.returncode, 0, f"{script}: {result.stdout} {result.stderr}")

            chunk_index = json.loads((data_dir / "chunks" / "index.json").read_text(encoding="utf-8"))
            answers_dir = work_dir / "answers" / "pass1"
            answers_dir.mkdir(parents=True, exist_ok=True)
            for i, chunk in enumerate(chunk_index["chunks"]):
                chunk_text = (data_dir / chunk["path"]).read_text(encoding="utf-8")
                answer = make_answer(chunk["chunk_id"], chunk_text, pick_excerpt(chunk_text), suffix=str(10 + i))
                (answers_dir / f"{chunk['chunk_id']}.json").write_text(json.dumps(answer, indent=2) + "\n", encoding="utf-8")

            result = run_cmd([
                PY, str(REPO / "pipeline" / "06_aggregate_and_adversarial.py"),
                "--config", str(config_path), "--answers-dir", str(answers_dir),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            pass1 = json.loads((data_dir / "pass1_consolidated.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(pass1["verified_count"], 3)

            # Synthetic Pass 2 Angle A answers: keep / downgrade / reject.
            pass2_dir = work_dir / "answers" / "pass2"
            pass2_dir.mkdir(parents=True, exist_ok=True)
            verdicts = []
            plan = ["keep", "downgrade", "reject"]
            for i, finding in enumerate(pass1["findings"]):
                verdicts.append({
                    "id": finding.get("id"),
                    "chunk_id": finding.get("chunk_id"),
                    "verdict": plan[i] if i < len(plan) else "keep",
                    "reason": "synthetic pass2 reason",
                })
            (pass2_dir / "angle_a.json").write_text(json.dumps({"verdicts": verdicts}, indent=2) + "\n", encoding="utf-8")

            result = run_cmd([
                PY, str(REPO / "pipeline" / "06b_apply_pass2_and_brief_catalog.py"),
                "--config", str(config_path), "--pass2-dir", str(pass2_dir),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            pass2 = json.loads((data_dir / "pass2_consolidated.json").read_text(encoding="utf-8"))
            self.assertEqual(sum(pass2["counts"].values()), pass2["total_findings"])
            self.assertEqual(pass2["counts"]["unreviewed"], 0)
            self.assertEqual(pass2["counts"]["reject"], 1)
            self.assertEqual(pass2["counts"]["downgrade"], 1)
            self.assertEqual(pass2["rejected_count"], 1)
            self.assertEqual(pass2["kept_count"] + pass2["rejected_count"], pass2["total_findings"])
            authoring = work_dir / "briefs" / "catalog_authoring.md"
            self.assertTrue(authoring.is_file())
            authoring_text = authoring.read_text(encoding="utf-8")
            for key in ("schema_version", "generated_at", "meta", "source", "categories", "decisions", "trail", "interactions"):
                self.assertIn(key, authoring_text)

            catalog = {
                "schema_version": "1.0",
                "generated_at": "21/12/2026",
                "meta": {"project": "test-project", "ui_lang": "en", "export_filename": "audit_decisions.json"},
                "source": {
                    "label": "Synthetic test audit",
                    "sessions": 3,
                    "findings_verified": pass2["kept_count"],
                    "false_positives_rejected": pass2["rejected_count"],
                },
                "categories": [{"id": "verification", "label": "Verification & Tests"}],
                "decisions": [{
                    "id": "D1",
                    "title": "Synthetic decision from pass2",
                    "summary": "Authored from pass2_consolidated.json kept findings.",
                    "category": "verification",
                    "options": [
                        {"id": "A", "label": "Apply the fix", "recommended": True},
                        {"id": "B", "label": "Keep as-is"},
                    ],
                }],
                "trail": [],
                "interactions": [],
            }
            catalog_path = work_dir / "catalog.json"
            catalog_path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
            result = run_cmd([PY, str(REPO / "pipeline" / "06b_apply_pass2_and_brief_catalog.py"), "--validate-catalog", str(catalog_path)])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            self.assertIn("catalog OK", result.stdout)

            bad = json.loads(json.dumps(catalog))
            bad["decisions"][0]["recommended"] = "Z9"
            bad["interactions"] = [{"id": "I1", "type": "dependency", "source": {"id": "D1", "options": ["A"]}, "needs": {"id": "NOPE-99", "options": ["A"]}, "message": "bad ref"}]
            bad_path = tmp / "bad_catalog.json"
            bad_path.write_text(json.dumps(bad), encoding="utf-8")
            result = run_cmd([PY, str(REPO / "pipeline" / "06b_apply_pass2_and_brief_catalog.py"), "--validate-catalog", str(bad_path)])
            self.assertEqual(result.returncode, 2, f"{result.stdout} {result.stderr}")

            output_path = work_dir / "workbench.html"
            result = run_cmd([
                PY, str(REPO / "pipeline" / "07_build_workbench.py"),
                "--catalog", str(catalog_path),
                "--template", str(REPO / "templates" / "workbench.html"),
                "--output", str(output_path),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            html = output_path.read_text(encoding="utf-8")
            self.assertIn("Synthetic decision from pass2", html)
            m = re.search(r'id="catalogData"[^>]*>(.*?)' + "</" + r"script>", html, flags=re.DOTALL)
            self.assertIsNotNone(m)
            self.assertEqual(json.loads(m.group(1)), catalog)


class ScriptPayloadTest(unittest.TestCase):
    def test_html_comment_script_payload_is_escaped(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            evil = "<!" + "--<scr" + "ipt>alert(1)</scr" + "ipt> and <!-- again"
            catalog = {
                "schema_version": "1.0",
                "decisions": [{"id": "D1", "title": evil}],
                "trail": [],
                "interactions": [],
            }
            catalog_path = tmp / "catalog.json"
            catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
            template_path = tmp / "template.html"
            template_path.write_text(
                "<html><body>\n"
                '<script type="application/json" id="catalogData">{"old": true}</script>\n'
                "</body></html>\n",
                encoding="utf-8",
            )
            output_path = tmp / "out.html"
            result = run_cmd([
                PY, str(REPO / "pipeline" / "07_build_workbench.py"),
                "--catalog", str(catalog_path),
                "--template", str(template_path),
                "--output", str(output_path),
            ])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            html = output_path.read_text(encoding="utf-8")
            self.assertNotIn("<!--<scr" + "ipt>", html)
            self.assertNotIn("</scr" + "ipt>alert(1)", html)
            self.assertIn("\\u003c!--\\u003cscript\\u003e", html)
            self.assertEqual(html.count("</" + "script>"), 1)
            m = re.search(r'id="catalogData"[^>]*>(.*?)' + "</" + r"script>", html, flags=re.DOTALL)
            self.assertIsNotNone(m)
            self.assertEqual(json.loads(m.group(1)), catalog)


class SeededSecretsTest(unittest.TestCase):
    def test_pipeline_redacts_seeded_secret_kinds(self):
        secrets = _seeded_secrets()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            session_file = tmp / "seeded.jsonl"
            text = "\n".join([
                "live key " + secrets["sk_live"],
                "pat " + secrets["github_pat"],
                secrets["db_line"],
                "pem block follows",
                secrets["pem"],
                "paths " + secrets["home_users"] + " and " + secrets["home_win"],
                "call " + secrets["phone"],
            ])
            record = {"type": "user", "message": {"role": "user", "content": text}}
            session_file.write_text(json.dumps(record) + "\n", encoding="utf-8")
            data_dir = tmp / "data"
            work_dir = tmp / "runs"
            config_path = tmp / "audit.config.json"
            extra = [{
                "id": "generic", "enabled": True, "label": "Generic",
                "paths": [str(session_file)], "format": "generic_jsonl",
                "max_sessions": 10, "min_bytes": 0, "include_regex": "", "exclude_regex": "",
            }]
            write_config(config_path, data_dir, work_dir, extra_sessions=extra)
            for script in ("01_discover_snapshot.py", "02_normalize_redact_chunk.py"):
                result = run_cmd([PY, str(REPO / "pipeline" / script), "--config", str(config_path)])
                self.assertEqual(result.returncode, 0, f"{script}: {result.stdout} {result.stderr}")
            combined = ""
            for p in (data_dir / "chunks").glob("*.md"):
                combined += p.read_text(encoding="utf-8")
            for p in (data_dir / "normalized").glob("*.md"):
                combined += p.read_text(encoding="utf-8")
            combined += (data_dir / "normalized" / "telemetry.json").read_text(encoding="utf-8")
            for secret in (secrets["sk_live"], secrets["github_pat"], secrets["pem_body"], secrets["db_value"], "realperson", secrets["phone"]):
                self.assertNotIn(secret, combined)
            self.assertIn("[REDACTED", combined)

    def test_privacy_audit_catches_seeded_kinds_without_printing_secrets(self):
        secrets = _seeded_secrets()
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            content = "\n".join([
                secrets["pem"],
                secrets["sk_live"],
                secrets["github_pat"],
                secrets["db_line"],
                secrets["home_users"],
                secrets["home_win"],
                secrets["phone"],
            ]) + "\n"
            (tmp / "seeded.txt").write_text(content, encoding="utf-8")
            result = run_cmd([PY, str(REPO / "scripts" / "privacy_audit.py"), str(tmp)])
            self.assertEqual(result.returncode, 1, f"{result.stdout} {result.stderr}")
            self.assertIn("seeded.txt:", result.stdout)
            for secret in (secrets["sk_live"], secrets["github_pat"], secrets["pem_body"], secrets["db_value"], "realperson", secrets["phone"]):
                self.assertNotIn(secret, result.stdout)
                self.assertNotIn(secret, result.stderr)

    def test_privacy_audit_zero_files_exits_2(self):
        with tempfile.TemporaryDirectory() as td:
            result = run_cmd([PY, str(REPO / "scripts" / "privacy_audit.py"), td])
            self.assertEqual(result.returncode, 2, f"{result.stdout} {result.stderr}")
            self.assertIn("0 files", result.stdout + result.stderr)

    def test_privacy_audit_ancestor_named_venv_is_scanned(self):
        with tempfile.TemporaryDirectory() as td:
            inner = Path(td) / "venv" / "inner"
            inner.mkdir(parents=True)
            (inner / "clean.txt").write_text("perfectly benign line of text\n", encoding="utf-8")
            result = run_cmd([PY, str(REPO / "scripts" / "privacy_audit.py"), str(inner)])
            self.assertEqual(result.returncode, 0, f"{result.stdout} {result.stderr}")
            self.assertIn("across 1 files", result.stdout)


class DiscoveryErrorsTest(unittest.TestCase):
    def _write_minimal_config(self, path: Path, cli: dict, data_dir: Path, work_dir: Path) -> None:
        cfg = {
            "schema_version": "1.0",
            "project_name": "test-project",
            "output_lang": "en",
            "privacy_tier": "local_only",
            "date_format": "YYYY-MM-DD",
            "clis": [cli],
            "rules_files": [],
            "pain_points": [],
            "redaction": {k: True for k in ("api_keys", "jwts", "emails", "cpf_br", "ssn_us", "phone_numbers", "base64_images", "home_paths")},
            "chunking": {"max_chars": 45000},
            "audit_backend": {"mode": "manual_copy", "model": "", "notes": ""},
            "data_dir": str(data_dir),
            "work_dir": str(work_dir),
            "custom_banned_patterns": [],
        }
        path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    def test_01_empty_discovery_exits_2_naming_searched_paths(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            missing_glob = str(tmp / "nope" / "**" / "*.jsonl")
            config_path = tmp / "audit.config.json"
            self._write_minimal_config(config_path, {
                "id": "claude", "enabled": True, "label": "Claude",
                "paths": [missing_glob], "format": "claude_jsonl",
                "max_sessions": 10, "min_bytes": 0, "include_regex": "", "exclude_regex": "",
            }, tmp / "data", tmp / "runs")
            result = run_cmd([PY, str(REPO / "pipeline" / "01_discover_snapshot.py"), "--config", str(config_path)])
            self.assertEqual(result.returncode, 2, f"{result.stdout} {result.stderr}")
            combined = result.stdout + result.stderr
            self.assertIn("no session files found", combined)
            self.assertIn("nope", combined)
            self.assertNotIn("Traceback", combined)

    def test_01_invalid_regex_exits_2_without_traceback(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            config_path = tmp / "audit.config.json"
            self._write_minimal_config(config_path, {
                "id": "claude", "enabled": True, "label": "Claude",
                "paths": [str(REPO / "examples" / "demo_sessions" / "claude_demo_01.jsonl")],
                "format": "claude_jsonl", "max_sessions": 10, "min_bytes": 0,
                "include_regex": "[", "exclude_regex": "",
            }, tmp / "data", tmp / "runs")
            result = run_cmd([PY, str(REPO / "pipeline" / "01_discover_snapshot.py"), "--config", str(config_path)])
            self.assertEqual(result.returncode, 2, f"{result.stdout} {result.stderr}")
            combined = result.stdout + result.stderr
            self.assertIn("invalid include_regex", combined)
            self.assertNotIn("Traceback", combined)

    def test_02_missing_manifest_exits_2_pointing_at_01(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            config_path = tmp / "audit.config.json"
            self._write_minimal_config(config_path, {
                "id": "claude", "enabled": True, "label": "Claude",
                "paths": [], "format": "claude_jsonl",
                "max_sessions": 10, "min_bytes": 0, "include_regex": "", "exclude_regex": "",
            }, tmp / "data", tmp / "runs")
            result = run_cmd([PY, str(REPO / "pipeline" / "02_normalize_redact_chunk.py"), "--config", str(config_path)])
            self.assertEqual(result.returncode, 2, f"{result.stdout} {result.stderr}")
            combined = result.stdout + result.stderr
            self.assertIn("01_discover_snapshot.py", combined)
            self.assertNotIn("Traceback", combined)

    def test_06_no_pass1_answers_exits_2_naming_answers_dir(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            config_path = tmp / "audit.config.json"
            empty_answers = tmp / "empty_answers"
            empty_answers.mkdir()
            self._write_minimal_config(config_path, {
                "id": "claude", "enabled": True, "label": "Claude",
                "paths": [], "format": "claude_jsonl",
                "max_sessions": 10, "min_bytes": 0, "include_regex": "", "exclude_regex": "",
            }, tmp / "data", tmp / "runs")
            result = run_cmd([
                PY, str(REPO / "pipeline" / "06_aggregate_and_adversarial.py"),
                "--config", str(config_path), "--answers-dir", str(empty_answers),
            ])
            self.assertEqual(result.returncode, 2, f"{result.stdout} {result.stderr}")
            combined = result.stdout + result.stderr
            self.assertIn("--answers-dir", combined)
            self.assertIn("empty_answers", combined)

    def test_02_markdown_formats_produce_events(self):
        for fmt in ("gemini_md", "aider_md"):
            with self.subTest(fmt=fmt), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                session_file = tmp / "session.md"
                session_file.write_text(
                    "# Demo markdown session\n\n"
                    "## User turn 1\n\nPlease refactor the settings module carefully.\n\n"
                    "## Assistant turn 1\n\nI will refactor it and run the tests afterwards.\n",
                    encoding="utf-8",
                )
                data_dir = tmp / "data"
                work_dir = tmp / "runs"
                config_path = tmp / "audit.config.json"
                self._write_minimal_config(config_path, {
                    "id": "markdown_logs", "enabled": True, "label": "Markdown logs",
                    "paths": [str(session_file)], "format": fmt,
                    "max_sessions": 10, "min_bytes": 0, "include_regex": "", "exclude_regex": "",
                }, data_dir, work_dir)
                for script in ("01_discover_snapshot.py", "02_normalize_redact_chunk.py"):
                    result = run_cmd([PY, str(REPO / "pipeline" / script), "--config", str(config_path)])
                    self.assertEqual(result.returncode, 0, f"{fmt} {script}: {result.stdout} {result.stderr}")
                telemetry = json.loads((data_dir / "normalized" / "telemetry.json").read_text(encoding="utf-8"))
                self.assertEqual(telemetry["totals"]["sessions"], 1)
                self.assertGreater(telemetry["sessions"][0]["event_count"], 0)
                self.assertGreater(telemetry["totals"]["chunks"], 0)


if __name__ == "__main__":
    unittest.main()
