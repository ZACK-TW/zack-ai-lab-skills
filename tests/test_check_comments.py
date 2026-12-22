from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUITE_ROOT / "skills" / "zal-hygiene" / "scripts"))

import check_comments  # noqa: E402


class TestCheckComments(unittest.TestCase):
    def test_python_pragmatic_allows_docstrings_and_why_blocks_slop(self) -> None:
        code = (
            "#!/usr/bin/env python3\n"
            '"""Public module docstring."""\n'
            "def fetch(url: str) -> str:\n"
            '    """Fetch remote resource."""\n'
            "    # WHY: upstream returns 429 on bursts\n"
            "    endpoint = 'https://example.com/#anchor'\n"
            "    # TODO: temporary fix for next agent\n"
            "    return endpoint\n"
        )
        hits = check_comments.scan_python_source(code, mode="pragmatic")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0][0], 7)
        self.assertIn("TODO", hits[0][2])

    def test_python_strict_flags_comments_and_docstrings_keeps_directives(self) -> None:
        code = (
            "#!/usr/bin/env python3\n"
            "# -*- coding: utf-8 -*-\n"
            '"""Docstring should be flagged in strict mode."""\n'
            "x = 'https://example.com/#not-a-comment'\n"
            "# regular comment\n"
        )
        hits = check_comments.scan_python_source(code, mode="strict")
        lines = {start for start, _, _ in hits}
        self.assertEqual(lines, {3, 5})

    def test_slash_scanner_handles_js_regex_go_raw_string_and_rust_lifetimes(self) -> None:
        ts_code = (
            '/// <reference types="node" />\n'
            'const url = "https://example.com//path";\n'
            "const re = /https?:\\/\\/foo\\/\\*bar\\*\\//gi;\n"
            "/** JSDoc comment allowed in pragmatic */\n"
            "// WHY: Safari quirk\n"
            "// HACK: quick workaround\n"
        )
        pragmatic_hits = check_comments.scan_slash_source(ts_code, mode="pragmatic", ext=".ts")
        self.assertEqual([start for start, _, _ in pragmatic_hits], [6])

        strict_hits = check_comments.scan_slash_source(ts_code, mode="strict", ext=".ts")
        self.assertEqual([start for start, _, _ in strict_hits], [4, 5, 6])

        go_code = (
            "package main\n"
            "//go:embed assets/*\n"
            "var winPath = `C:\\Users\\demo\\`\n"
            "// TODO: temporary hack\n"
        )
        go_hits = check_comments.scan_slash_source(go_code, mode="pragmatic", ext=".go")
        self.assertEqual([start for start, _, _ in go_hits], [4])

        rs_code = (
            "fn parse<'a>(input: &'a str) -> &'a str {\n"
            "    let slash = '/';\n"
            "    // FIXME: temporary workaround\n"
            "    input\n"
            "}\n"
        )
        rs_hits = check_comments.scan_slash_source(rs_code, mode="pragmatic", ext=".rs")
        self.assertEqual([start for start, _, _ in rs_hits], [3])

    def test_multiline_block_comment_diff_and_hook_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp, check=True)

            target = root / "app.ts"
            target.write_text("/*\n * existing note\n */\nexport const x = 1;\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.ts"], cwd=tmp, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp, check=True, capture_output=True)

            code, out, _ = check_comments.handle_hook(
                "antigravity",
                "pragmatic",
                root,
                {"event": "SessionStart", "rootConversationId": "conv-1"},
            )
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out), {})

            target.write_text("/*\n * existing note\n * TODO: temporary fix\n */\nexport const x = 1;\n", encoding="utf-8")
            code, out, _ = check_comments.handle_hook(
                "antigravity",
                "pragmatic",
                root,
                {"event": "Stop", "rootConversationId": "conv-1", "continuationActive": False, "executionNum": 0},
            )
            self.assertEqual(code, 0)
            parsed = json.loads(out)
            self.assertEqual(parsed["decision"], "continue")
            self.assertIn("app.ts:1", parsed["reason"])

            code, out, _ = check_comments.handle_hook(
                "antigravity",
                "pragmatic",
                root,
                {"event": "Stop", "rootConversationId": "conv-1", "continuationActive": True, "executionNum": 1},
            )
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out), {})

    def test_skips_skills_and_hooks_directories(self) -> None:
        self.assertTrue(check_comments.skipped_path(".agents/skills/zal/scripts/discover.py"))
        self.assertTrue(check_comments.skipped_path(".codex/skills/zal/scripts/discover.py"))
        self.assertTrue(check_comments.skipped_path(".agents/hooks/stop.py"))
        self.assertTrue(check_comments.skipped_path("zack-ai-lab-skills/skills/zal/scripts/discover.py"))
        self.assertFalse(check_comments.skipped_path("src/service.py"))


if __name__ == "__main__":
    unittest.main()
