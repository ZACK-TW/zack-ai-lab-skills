from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUITE_ROOT / "skills" / "zal" / "scripts"))

import discover  # noqa: E402


class TestDiscover(unittest.TestCase):
    def test_empty_project_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# demo\n", encoding="utf-8")
            result = discover.scan(root, home=root)
            self.assertEqual(result["project"], "empty")
            self.assertFalse(result["is_web_frontend"])
            self.assertEqual(result["antigravity_hook"], "missing")
            self.assertEqual(result["codex_hook"], "missing")
            self.assertEqual(result["guard_hook"], "missing")
            self.assertEqual(result["modules"]["需求文件"], "缺失")
            self.assertIn("zal", result["skills"])
            self.assertIn("zal-guard", result["skills"])
            self.assertEqual(len(result["skills"]), 11)

    def test_skips_installed_skill_dirs_and_non_code_test_docs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agents" / "skills" / "demo").mkdir(parents=True)
            (root / ".agents" / "skills" / "demo" / "helper.py").write_text("x = 1\n", encoding="utf-8")
            (root / ".codex" / "skills" / "demo").mkdir(parents=True)
            (root / ".codex" / "skills" / "demo" / "helper.py").write_text("y = 2\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests" / "README.md").write_text("# notes\n", encoding="utf-8")
            result = discover.scan(root, home=root)
            self.assertEqual(result["languages"], [])
            self.assertEqual(result["modules"]["測試/驗證"], "缺失")

    def test_existing_web_project_and_ready_antigravity_and_guard_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                json.dumps(
                    {
                        "dependencies": {"react": "^19.0.0"},
                        "devDependencies": {"typescript": "^5.8.0"},
                        "scripts": {"test": "vitest", "lint": "eslint ."},
                    }
                ),
                encoding="utf-8",
            )
            (root / "docs" / "specs").mkdir(parents=True)
            (root / "docs" / "specs" / "core.md").write_text("# core\n", encoding="utf-8")
            (root / "docs" / "adr").mkdir(parents=True)
            (root / "docs" / "adr" / "0001-stack.md").write_text("# stack\n", encoding="utf-8")
            (root / ".gitignore").write_text(".env\nnode_modules/\n", encoding="utf-8")
            (root / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("- docs/specs/core.md\n", encoding="utf-8")
            (root / ".agents").mkdir(parents=True)
            example_hooks = (
                SUITE_ROOT / "skills" / "zal" / "references" / "hooks.antigravity.example.json"
            ).read_text(encoding="utf-8")
            (root / ".agents" / "hooks.json").write_text(example_hooks, encoding="utf-8")

            result = discover.scan(root, home=root)
            self.assertEqual(result["project"], "existing")
            self.assertTrue(result["is_web_frontend"])
            self.assertIn("React", result["frameworks"])
            self.assertIn("TypeScript", result["languages"])
            self.assertEqual(result["modules"]["需求文件"], "已有")
            self.assertEqual(result["modules"]["架構/Lint"], "已有")
            self.assertEqual(result["modules"]["安全設定"], "已有")
            self.assertEqual(result["modules"]["根索引檔"], "已有")
            self.assertEqual(result["antigravity_hook"], "ready")
            self.assertEqual(result["guard_hook"], "active")
            self.assertIn("AGENTS.md", result["ai_rules"])

    def test_stale_antigravity_hook_detection_including_nested_session_start(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agents").mkdir()
            (root / ".agents" / "hooks.json").write_text(
                json.dumps({"Stop": [{"command": "python dune_comments.py --hook cursor"}]}),
                encoding="utf-8",
            )
            self.assertEqual(discover.antigravity_hook_status(root), "stale")

            (root / ".agents" / "hooks.json").write_text(
                json.dumps(
                    {
                        "SessionStart": [{"hooks": [{"command": "python check_comments.py --hook antigravity"}]}],
                        "Stop": [{"command": "python check_comments.py --hook antigravity"}],
                        "PostToolUse": [{"matcher": "write_file", "hooks": [{"command": "python hook_post_edit.py"}]}],
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(discover.antigravity_hook_status(root), "stale")

    def test_codex_hook_status_ready_and_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(discover.codex_hook_status(root), "missing")
            (root / ".codex").mkdir()
            codex_example = (
                SUITE_ROOT / "skills" / "zal" / "references" / "hooks.codex.example.json"
            ).read_text(encoding="utf-8")
            (root / ".codex" / "hooks.json").write_text(codex_example, encoding="utf-8")
            self.assertEqual(discover.codex_hook_status(root), "ready")
            self.assertEqual(discover.guard_hook_status(root), "active")

            (root / ".codex" / "hooks.json").write_text(
                json.dumps({"Stop": [{"command": "python check_comments.py --hook cursor"}]}),
                encoding="utf-8",
            )
            self.assertEqual(discover.codex_hook_status(root), "stale")

    def test_json_example_templates_are_valid(self) -> None:
        refs = SUITE_ROOT / "skills" / "zal" / "references"
        guardrails = json.loads((refs / "guardrails.example.json").read_text(encoding="utf-8"))
        self.assertIsInstance(guardrails["cosmetic_paths"], list)
        self.assertIsInstance(guardrails["foundation_paths"], list)
        self.assertIsInstance(guardrails["foundation_test_command"], list)
        self.assertIsInstance(guardrails["fast_check_command"], list)

        ag_hooks = json.loads((refs / "hooks.antigravity.example.json").read_text(encoding="utf-8"))
        self.assertTrue(discover.flat_event(ag_hooks["SessionStart"]))
        self.assertTrue(discover.flat_event(ag_hooks["PreInvocation"]))
        self.assertTrue(discover.flat_event(ag_hooks["Stop"]))
        self.assertIn("PreToolUse", ag_hooks)
        self.assertIn("PostToolUse", ag_hooks)

        codex_hooks = json.loads((refs / "hooks.codex.example.json").read_text(encoding="utf-8"))
        self.assertIn("hooks", codex_hooks)
        for ev in ("PreToolUse", "PostToolUse", "Stop", "SubagentStop"):
            self.assertIn(ev, codex_hooks["hooks"])
        for script_ref in re.findall(r"skills/[a-z0-9-]+/scripts/[a-z0-9_]+\.py", json.dumps(codex_hooks)):
            self.assertTrue((SUITE_ROOT / script_ref).is_file(), f"Missing Codex template script: {script_ref}")

    def test_all_suite_skills_branding_frontmatter_and_internal_links(self) -> None:
        skills_dir = SUITE_ROOT / "skills"
        expected = set(discover.SUITE_SKILL_NAMES)
        found = {p.name for p in skills_dir.iterdir() if p.is_dir()}
        self.assertEqual(found, expected)

        rel_ref_pattern = re.compile(r"`((?:\.\./)+zal[^`]*\.(?:md|json)|references/[a-z0-9.-]+\.(?:md|json))`")
        for name in expected:
            self.assertTrue(name == "zal" or name.startswith("zal-"))
            skill_md = skills_dir / name / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing {skill_md}")
            text = skill_md.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{name} missing YAML frontmatter")
            self.assertIn(f"name: {name}", text)
            self.assertIn("disable-model-invocation: true", text)

        for md_file in skills_dir.rglob("*.md"):
            content = md_file.read_text(encoding="utf-8")
            self.assertNotIn("/kele", content, f"Leftover /kele in {md_file}")
            self.assertNotIn("kele-", content, f"Leftover kele- in {md_file}")
            self.assertNotIn("/zack-ai-lab", content, f"Leftover /zack-ai-lab in {md_file}")
            self.assertNotIn("zack-ai-lab-", content, f"Leftover zack-ai-lab- in {md_file}")
            skill_root = md_file.parent if md_file.name == "SKILL.md" else md_file.parent.parent
            for match in rel_ref_pattern.findall(content):
                base = skill_root if match.startswith("references/") else md_file.parent
                target = (base / match).resolve()
                self.assertTrue(target.is_file(), f"Broken relative ref `{match}` in {md_file} -> {target}")


if __name__ == "__main__":
    unittest.main()
