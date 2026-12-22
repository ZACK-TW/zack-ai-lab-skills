from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUITE_ROOT / "skills" / "zal" / "scripts"))

import hook_post_edit  # noqa: E402
import hook_stop_gate  # noqa: E402


class TestGuardrailHooks(unittest.TestCase):
    def test_post_edit_ignores_external_and_cosmetic_paths_and_flags_foundation_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside_tmp:
            root = Path(tmp)
            outside_file = Path(outside_tmp) / "artifact.py"
            config = {
                "cosmetic_paths": ["docs/*", "*.css"],
                "foundation_paths": ["src/core/*"],
                "fast_check_command": [sys.executable, "-c", "import sys; print('type error'); sys.exit(1)"],
                "timeout_seconds": 10,
            }
            outside_res = hook_post_edit.evaluate_post_edit(
                {"toolCall": {"args": {"Path": str(outside_file)}}},
                "antigravity",
                root,
                config,
            )
            self.assertEqual(outside_res, {})

            cosmetic_res = hook_post_edit.evaluate_post_edit(
                {"toolCall": {"args": {"Path": str(root / "docs" / "guide.md")}}},
                "antigravity",
                root,
                config,
            )
            self.assertEqual(cosmetic_res, {})

            foundation_res = hook_post_edit.evaluate_post_edit(
                {"toolCall": {"args": {"Path": str(root / "src" / "core" / "auth.py")}}},
                "antigravity",
                root,
                config,
            )
            self.assertIn("overwriteResult", foundation_res)
            self.assertIn("type error", foundation_res["overwriteResult"])

    def test_stop_gate_catches_blanket_cheats_allows_specific_noqa_and_circuit_breaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diff_self_hook = (
                "+++ b/.agents/hooks/hook_stop_gate.py\n"
                "@@ -1,0 +1,1 @@\n"
                "+pattern = '@ts-ignore'\n"
            )
            self.assertEqual(
                hook_stop_gate.evaluate_stop_gate({}, "antigravity", root, {}, diff_override=diff_self_hook),
                {},
            )

            diff_specific_noqa = (
                "+++ b/tests/test_app.py\n"
                "@@ -1,0 +1,2 @@\n"
                "+import app  # noqa: E402\n"
                "+x = cast_val  # type: ignore[arg-type]\n"
            )
            self.assertEqual(
                hook_stop_gate.evaluate_stop_gate({}, "antigravity", root, {}, diff_override=diff_specific_noqa),
                {},
            )

            diff_cheat = (
                "+++ b/src/app.test.ts\n"
                "@@ -10,0 +11,4 @@\n"
                "+// @ts-ignore\n"
                "+it.skip('broken case', () => {});\n"
                "+foo()  # noqa\n"
                "+bar()  # type: ignore\n"
            )
            ag_res = hook_stop_gate.evaluate_stop_gate({}, "antigravity", root, {}, diff_override=diff_cheat)
            self.assertEqual(ag_res["decision"], "continue")
            self.assertIn("ts-suppress", ag_res["reason"])
            self.assertIn("test-skip", ag_res["reason"])
            self.assertIn("noqa-blanket", ag_res["reason"])
            self.assertIn("type-ignore-blanket", ag_res["reason"])

            cur_res = hook_stop_gate.evaluate_stop_gate({}, "cursor", root, {}, diff_override=diff_cheat)
            self.assertIn("followup_message", cur_res)

            claude_res = hook_stop_gate.evaluate_stop_gate({}, "claude", root, {}, diff_override=diff_cheat)
            self.assertEqual(claude_res["decision"], "block")

            self.assertEqual(
                hook_stop_gate.evaluate_stop_gate(
                    {"continuationActive": True}, "antigravity", root, {}, diff_override=diff_cheat
                ),
                {},
            )

    def test_post_edit_codex_apply_patch_multifile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = {
                "cosmetic_paths": ["docs/*", "*.md"],
                "foundation_paths": ["src/core/*"],
                "fast_check_command": [sys.executable, "-c", "import sys; print('codex lint fail'); sys.exit(1)"],
                "timeout_seconds": 10,
            }
            cosmetic_patch = "*** Begin Patch\n*** Update File: docs/notes.md\n@@\n+hello\n*** End Patch\n"
            self.assertEqual(
                hook_post_edit.evaluate_post_edit({"tool_input": {"patch": cosmetic_patch}}, "codex", root, config),
                {},
            )

            mixed_patch = (
                "*** Begin Patch\n"
                "*** Update File: docs/notes.md\n@@\n+hello\n"
                "*** Update File: src/core/engine.py\n@@\n+x = 1\n"
                "*** End Patch\n"
            )
            res = hook_post_edit.evaluate_post_edit({"tool_input": {"input": mixed_patch}}, "codex", root, config)
            self.assertEqual(res["decision"], "block")
            self.assertIn("codex lint fail", res["reason"])

    def test_stop_gate_scans_new_untracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            (root / "src").mkdir()
            (root / "src" / "new_spec.test.ts").write_text("it.only('shortcut', () => {});\n", encoding="utf-8")
            res = hook_stop_gate.evaluate_stop_gate({}, "antigravity", root, {})
            self.assertEqual(res["decision"], "continue")
            self.assertIn("test-only", res["reason"])


if __name__ == "__main__":
    unittest.main()
