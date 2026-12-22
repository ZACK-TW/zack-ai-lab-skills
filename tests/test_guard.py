from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUITE_ROOT / "skills" / "zal-guard" / "scripts"))

import guard_check  # noqa: E402


class TestGuardCheck(unittest.TestCase):
    def test_command_guard_levels_bypass_resistance_and_safe_exceptions(self) -> None:
        self.assertEqual(guard_check.inspect_command("rm -rf /")[0], "deny")
        self.assertEqual(guard_check.inspect_command("rm -r -f /")[0], "deny")
        self.assertEqual(guard_check.inspect_command("rm --recursive --force ~/*")[0], "deny")
        self.assertEqual(guard_check.inspect_command("sudo rm -rf /")[0], "deny")
        self.assertEqual(guard_check.inspect_command("echo y | rm -rf /")[0], "deny")
        self.assertEqual(guard_check.inspect_command("git push --force origin main")[0], "deny")
        self.assertEqual(guard_check.inspect_command("git push origin main --force")[0], "deny")
        self.assertEqual(guard_check.inspect_command("git push origin +main")[0], "deny")
        self.assertEqual(guard_check.inspect_command("Remove-Item -Recurse -Force C:\\Windows")[0], "deny")
        self.assertEqual(guard_check.inspect_command("Remove-Item C:\\Windows -Recurse")[0], "deny")
        self.assertEqual(guard_check.inspect_command("Remove-Item $env:USERPROFILE -Recurse -Force")[0], "deny")

        self.assertEqual(guard_check.inspect_command("DROP TABLE IF EXISTS public.users;")[0], "warn")
        self.assertEqual(guard_check.inspect_command("DELETE FROM public.users;")[0], "warn")
        self.assertEqual(guard_check.inspect_command("git reset --hard HEAD~1")[0], "warn")
        self.assertEqual(guard_check.inspect_command("rm -rf dist && rm -rf src")[0], "warn")

        self.assertEqual(guard_check.inspect_command("rm -rf dist node_modules")[0], "allow")
        self.assertEqual(guard_check.inspect_command("Remove-Item -Recurse -Force dist")[0], "allow")
        self.assertEqual(guard_check.inspect_command("python -m unittest")[0], "allow")

    def test_freeze_boundary_enforcement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            allowed_dir = root / "src" / "billing"
            allowed_dir.mkdir(parents=True)
            other_dir = root / "src" / "auth"
            other_dir.mkdir(parents=True)

            guard_check.set_freeze(root, "src/billing")
            self.assertEqual(guard_check.get_freeze_boundary(root), allowed_dir.resolve())

            inside_level, _ = guard_check.inspect_edit_path(str(allowed_dir / "invoice.py"), root)
            self.assertEqual(inside_level, "allow")

            outside_level, msg = guard_check.inspect_edit_path(str(other_dir / "login.py"), root)
            self.assertEqual(outside_level, "deny")
            self.assertIn("ZAL Guard Freeze", msg)

            self.assertTrue(guard_check.clear_freeze(root))
            self.assertIsNone(guard_check.get_freeze_boundary(root))
            after_level, _ = guard_check.inspect_edit_path(str(other_dir / "login.py"), root)
            self.assertEqual(after_level, "allow")

    def test_codex_apply_patch_multifile_freeze_and_decision_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "billing").mkdir(parents=True)
            (root / "src" / "auth").mkdir(parents=True)
            guard_check.set_freeze(root, "src/billing")

            escape_patch = (
                "*** Begin Patch\n"
                "*** Update File: src/billing/tax.py\n@@\n+a = 1\n"
                "*** Update File: src/auth/token.py\n@@\n+b = 2\n"
                "*** End Patch\n"
            )
            paths = guard_check.extract_edit_paths({"tool_input": {"patch": escape_patch}})
            self.assertEqual(paths, ["src/billing/tax.py", "src/auth/token.py"])
            level, msg = guard_check.inspect_edit_paths(paths, root)
            self.assertEqual(level, "deny")
            self.assertIn("ZAL Guard Freeze", msg)

            decision = guard_check.format_hook_decision("codex", level, msg)
            self.assertEqual(decision["decision"], "block")
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
