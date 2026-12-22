#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_COSMETIC_PATTERNS = [
    "docs/*",
    "*.md",
    "*.css",
    "*.scss",
    "*.svg",
    "*.png",
    "*.jpg",
    ".agents/hooks/*",
    ".cursor/hooks/*",
    ".claude/hooks/*",
]


def resolve_rel_inside_root(raw_path: str, root: Path) -> str | None:
    if not raw_path:
        return None
    root_resolved = root.resolve()
    candidate = Path(raw_path)
    try:
        if candidate.is_absolute():
            rel = candidate.resolve().relative_to(root_resolved).as_posix()
        else:
            resolved = (root_resolved / candidate).resolve()
            rel = resolved.relative_to(root_resolved).as_posix()
    except ValueError:
        return None
    return rel.lstrip("/")


def matches_any(rel_path: str, patterns: list[str]) -> bool:
    if not rel_path:
        return False
    norm = rel_path.replace("\\", "/").lstrip("/")
    for pattern in patterns:
        pat = pattern.replace("\\", "/").lstrip("/")
        if pat.endswith("/") and (norm.startswith(pat) or norm == pat.rstrip("/")):
            return True
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(Path(norm).name, pat):
            return True
    return False


def extract_target_path(payload: dict[str, object]) -> str:
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict):
        args = tool_call.get("args")
        if isinstance(args, dict):
            for key in ("Path", "TargetFile", "path", "file_path"):
                val = args.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        for key in ("file_path", "path", "Path", "target_file"):
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    for key in ("file_path", "path", "Path"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def load_config(config_path: Path | None, root: Path) -> dict[str, object]:
    candidates = []
    if config_path:
        candidates.append(config_path)
    candidates.extend(
        [
            Path(__file__).resolve().parent / "guardrails.json",
            root / ".agents" / "hooks" / "guardrails.json",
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


def format_failure(agent: str, message: str) -> dict[str, object]:
    trimmed = message.strip()[-1800:]
    if agent == "antigravity":
        return {"overwriteResult": f"[Foundation Fast-Check Failed]\n{trimmed}"}
    if agent == "cursor":
        return {"followup_message": f"地基快檢失敗，請修正：\n{trimmed}"}
    if agent == "gemini":
        return {"decision": "deny", "reason": trimmed}
    return {"decision": "block", "reason": trimmed}


def evaluate_post_edit(
    payload: dict[str, object],
    agent: str,
    root: Path,
    config: dict[str, object],
) -> dict[str, object]:
    raw_target = extract_target_path(payload)
    if not raw_target:
        return {}
    rel_path = resolve_rel_inside_root(raw_target, root)
    if rel_path is None:
        return {}
    cosmetic_patterns = [str(p) for p in config.get("cosmetic_paths", DEFAULT_COSMETIC_PATTERNS)]
    foundation_patterns = [str(p) for p in config.get("foundation_paths", [])]
    if matches_any(rel_path, cosmetic_patterns):
        return {}
    if foundation_patterns and not matches_any(rel_path, foundation_patterns):
        return {}

    command_tpl = config.get("fast_check_command")
    if not isinstance(command_tpl, list) or not command_tpl:
        return {}
    timeout = int(config.get("timeout_seconds", 15))
    cmd = [str(part).replace("{file}", raw_target).replace("{rel}", rel_path) for part in command_tpl]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode == 0:
        return {}
    output = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part)
    return format_failure(agent, output or f"Command exited with code {proc.returncode}")


def _configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="外觀／地基改後分流快檢 Hook")
    parser.add_argument("--hook", default="antigravity", choices=("antigravity", "cursor", "claude", "codex", "gemini"))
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
    result = evaluate_post_edit(payload, args.hook, root, config)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
