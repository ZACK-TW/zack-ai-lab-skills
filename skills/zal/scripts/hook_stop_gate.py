#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

SKIP_PREFIXES = (
    ".agents/hooks/",
    ".cursor/hooks/",
    ".claude/hooks/",
    ".codex/hooks/",
    ".github/hooks/",
    ".windsurf/hooks/",
    ".agents/skills/",
    ".codex/skills/",
    ".cursor/skills/",
    ".claude/skills/",
    "zack-ai-lab-skills/",
)

SOURCE_EXT = {
    ".c",
    ".cc",
    ".cjs",
    ".cpp",
    ".cs",
    ".go",
    ".h",
    ".hpp",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".kts",
    ".mjs",
    ".php",
    ".py",
    ".rb",
    ".rs",
    ".sh",
    ".swift",
    ".ts",
    ".tsx",
}

MAX_UNTRACKED_BYTES = 262_144

CHEAT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "test-skip",
        re.compile(r"\b(?:it|test|describe)\.skip\s*\(|\bx(?:it|describe|test)\s*\(|@pytest\.mark\.skip\b|@unittest\.skip\b"),
    ),
    ("test-only", re.compile(r"\b(?:it|test|describe)\.only\s*\(")),
    ("ts-suppress", re.compile(r"@ts-ignore\b|@ts-nocheck\b")),
    ("type-ignore-blanket", re.compile(r"#\s*type:\s*ignore\s*(?:$|[#)])")),
    ("noqa-blanket", re.compile(r"#\s*noqa\s*(?:$|[#)])", re.IGNORECASE)),
    ("eslint-disable-blanket", re.compile(r"eslint-disable(?:-next-line|-line)?\s*(?:\*/|$)")),
)


def should_circuit_break(payload: dict[str, object]) -> bool:
    if payload.get("continuationActive") is True:
        return True
    if payload.get("stop_hook_active") is True:
        return True
    for key in ("executionNum", "loop_count"):
        val = payload.get(key)
        if isinstance(val, int) and val > 0:
            return True
    term = str(payload.get("terminationReason", "")).upper()
    if term in {"USER_CANCELED", "ERROR", "ABORTED"}:
        return True
    if str(payload.get("status", "")).lower() in {"aborted", "error", "canceled"}:
        return True
    return False


def is_skipped_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("/")
    return not norm or any(norm.startswith(prefix) for prefix in SKIP_PREFIXES)


def parse_added_lines(diff_text: str) -> list[tuple[str, int, str]]:
    results: list[tuple[str, int, str]] = []
    current_file = ""
    current_line = 0
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            continue
        if line.startswith("+++ "):
            current_file = ""
            continue
        if line.startswith("@@ "):
            match = re.search(r"\+(\d+)", line)
            current_line = int(match.group(1)) if match else 0
            continue
        if line.startswith("+") and not line.startswith("+++"):
            if current_file and not is_skipped_path(current_file):
                results.append((current_file, current_line, line[1:]))
            current_line += 1
    return results


def collect_untracked_lines(root: Path) -> list[tuple[str, int, str]]:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(root), "ls-files", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []

    rows: list[tuple[str, int, str]] = []
    for rel in proc.stdout.splitlines():
        norm = rel.strip().replace("\\", "/").lstrip("/")
        if is_skipped_path(norm) or Path(norm).suffix.lower() not in SOURCE_EXT:
            continue
        full = root / norm
        try:
            if not full.is_file() or full.stat().st_size > MAX_UNTRACKED_BYTES:
                continue
            text = full.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            rows.append((norm, idx, line))
    return rows


def scan_diff_cheats(added_lines: list[tuple[str, int, str]]) -> list[str]:
    findings: list[str] = []
    seen: set[tuple[str, int, str]] = set()
    for path, line_no, text in added_lines:
        for label, pattern in CHEAT_PATTERNS:
            if pattern.search(text):
                key = (path, line_no, label)
                if key not in seen:
                    seen.add(key)
                    findings.append(f"{path}:{line_no} [{label}] {text.strip()[:120]}")
    return findings


def git_diff_text(root: Path) -> str:
    chunks: list[str] = []
    for extra in (["diff", "--unified=0", "--no-color"], ["diff", "--cached", "--unified=0", "--no-color"]):
        try:
            proc = subprocess.run(
                ["git", "-c", "core.quotepath=false", "-C", str(root), *extra],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                chunks.append(proc.stdout)
        except (OSError, subprocess.SubprocessError):
            pass
    return "\n".join(chunks)


def matches_any(rel_path: str, patterns: list[str]) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("/")
    for pattern in patterns:
        pat = pattern.replace("\\", "/").lstrip("/")
        if pat.endswith("/") and (norm.startswith(pat) or norm == pat.rstrip("/")):
            return True
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(Path(norm).name, pat):
            return True
    return False


def load_config(config_path: Path | None, root: Path) -> dict[str, object]:
    candidates = []
    if config_path:
        candidates.append(config_path)
    candidates.extend(
        [
            Path(__file__).resolve().parent / "guardrails.json",
            root / ".agents" / "hooks" / "guardrails.json",
            root / ".codex" / "hooks" / "guardrails.json",
            root / ".cursor" / "hooks" / "guardrails.json",
            root / ".claude" / "hooks" / "guardrails.json",
        ]
    )
    for path in candidates:
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                pass
    return {}


def format_followup(agent: str, reason: str) -> dict[str, object]:
    if agent == "antigravity":
        return {"decision": "continue", "reason": reason}
    if agent == "cursor":
        return {"followup_message": reason}
    if agent == "gemini":
        return {"decision": "deny", "reason": reason}
    return {"decision": "block", "reason": reason}


def evaluate_stop_gate(
    payload: dict[str, object],
    agent: str,
    root: Path,
    config: dict[str, object],
    diff_override: str | None = None,
) -> dict[str, object]:
    if should_circuit_break(payload):
        return {}

    if diff_override is not None:
        added = parse_added_lines(diff_override)
    else:
        added = parse_added_lines(git_diff_text(root)) + collect_untracked_lines(root)

    issues: list[str] = []

    cheats = scan_diff_cheats(added)
    if cheats:
        preview = "\n".join(f"- {item}" for item in cheats[:8])
        issues.append(f"偵測到疑似跳過測試或無條件繞過型別/Lint 的新增寫法，請移除並修復根因：\n{preview}")

    foundation_patterns = [str(p) for p in config.get("foundation_paths", [])]
    foundation_cmd = config.get("foundation_test_command")
    touched_files = sorted({path for path, _, _ in added})
    touched_foundation = [p for p in touched_files if matches_any(p, foundation_patterns)] if foundation_patterns else []

    if touched_foundation and isinstance(foundation_cmd, list) and foundation_cmd:
        timeout = int(config.get("foundation_timeout_seconds", 30))
        try:
            proc = subprocess.run(
                [str(part) for part in foundation_cmd],
                cwd=str(root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            if proc.returncode != 0:
                out = "\n".join(p for p in (proc.stdout.strip(), proc.stderr.strip()) if p)[-1200:]
                issues.append(f"地基快速驗證失敗（退出碼 {proc.returncode}）：\n{out}")
        except (OSError, subprocess.SubprocessError):
            pass

    if not issues:
        return {}
    return format_followup(agent, "\n\n".join(issues))


def _configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="完工防作弊與地基門禁 Stop Hook")
    parser.add_argument(
        "--hook",
        default="antigravity",
        choices=("antigravity", "cursor", "claude", "codex", "copilot", "gemini"),
    )
    parser.add_argument("--config", default="", help="guardrails.json 路徑")
    parser.add_argument("--root", default=".", help="專案根目錄")
    args = parser.parse_args(argv)

    raw_stdin = sys.stdin.read() if not sys.stdin.isatty() else ""
    try:
        payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    root = Path(args.root).resolve()
    config = load_config(Path(args.config) if args.config else None, root)
    result = evaluate_stop_gate(payload, args.hook, root, config)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
