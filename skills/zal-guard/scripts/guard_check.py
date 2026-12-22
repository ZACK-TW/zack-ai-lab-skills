#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SAFE_CLEAN_TARGETS = {
    "node_modules",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
    "out",
    "target",
    ".turbo",
}

CATASTROPHIC_TARGET_PATTERNS = (
    re.compile(r"^(?:/+|~(?:/\*?)?|\$HOME(?:/\*?)?|\.\.(?:/.*)?|\*|\./\*)$", re.IGNORECASE),
    re.compile(r"^[A-Za-z]:[\\/]*(?:Windows|Users|Program\s+Files(?:\s*\(x86\))?|System32)?[\\/]*$", re.IGNORECASE),
    re.compile(r"^\$env:(?:USERPROFILE|SystemRoot|WINDIR|HOMEDRIVE|HOMEPATH)(?:[\\/]\*?)?$", re.IGNORECASE),
)

DISK_WIPE_RE = re.compile(
    r"\b(?:mkfs(?:\.[a-z0-9]+)?|Format-Volume|Clear-Disk|diskpart)\b|\bdd\b[^\n]*\bof=/dev/",
    re.IGNORECASE,
)

GIT_RESET_CLEAN_RE = re.compile(r"\bgit\s+reset\s+--hard\b|\bgit\s+clean\s+-[^\s]*f", re.IGNORECASE)
SQL_DESTRUCTIVE_RE = re.compile(
    r"\b(?:DROP\s+(?:TABLE|DATABASE|SCHEMA)(?:\s+IF\s+EXISTS)?|TRUNCATE\s+TABLE)\b",
    re.IGNORECASE,
)
SQL_DELETE_NO_WHERE_RE = re.compile(
    r"\bDELETE\s+FROM\s+[`\"'\[]?[\w.]+[`\"'\]]?\s*(?:;|$)",
    re.IGNORECASE,
)
INFRA_DESTRUCTIVE_RE = re.compile(
    r"\b(?:kubectl\s+delete|terraform\s+destroy|docker\s+system\s+prune\s+-a)\b",
    re.IGNORECASE,
)


def state_file(root: Path) -> Path:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(root), "rev-parse", "--git-dir"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            git_dir = Path(proc.stdout.strip())
            if not git_dir.is_absolute():
                git_dir = (root / git_dir).resolve()
            return git_dir / "zal-guard-freeze.json"
    except (OSError, subprocess.SubprocessError):
        pass
    return root / ".zal-guard-freeze.json"


def set_freeze(root: Path, target_dir: str) -> dict[str, object]:
    candidate = Path(target_dir)
    if not candidate.is_absolute():
        candidate = (root / candidate).resolve()
    else:
        candidate = candidate.resolve()
    if not candidate.exists():
        raise FileNotFoundError(f"目錄不存在：{candidate}")
    if not candidate.is_dir():
        raise NotADirectoryError(f"路徑不是目錄：{candidate}")
    s_file = state_file(root)
    payload = {"boundary": str(candidate)}
    s_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def clear_freeze(root: Path) -> bool:
    s_file = state_file(root)
    if s_file.is_file():
        s_file.unlink()
        return True
    return False


def get_freeze_boundary(root: Path) -> Path | None:
    s_file = state_file(root)
    if not s_file.is_file():
        return None
    try:
        data = json.loads(s_file.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None
    boundary = data.get("boundary") if isinstance(data, dict) else None
    if isinstance(boundary, str) and boundary.strip():
        return Path(boundary).resolve()
    return None


def split_command_segments(command: str) -> list[str]:
    normalized = re.sub(r"(?:\\|`)\r?\n", " ", command)
    segments: list[str] = []
    buf: list[str] = []
    in_quote: str | None = None
    i = 0
    n = len(normalized)
    while i < n:
        ch = normalized[i]
        nxt = normalized[i + 1] if i + 1 < n else ""
        if in_quote:
            buf.append(ch)
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in (";", "\n"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 1
            continue
        if (ch == "&" and nxt == "&") or (ch == "|" and nxt == "|"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 2
            continue
        if ch == "|":
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def tokenize_segment(segment: str) -> list[str]:
    raw_tokens = re.findall(r'"[^"]*"|\'[^\']*\'|\S+', segment)
    return [tok.strip("\"'") for tok in raw_tokens if tok.strip("\"'")]


def is_catastrophic_target(target: str) -> bool:
    cleaned = target.strip()
    return any(pat.match(cleaned) for pat in CATASTROPHIC_TARGET_PATTERNS)


def is_safe_clean_targets(targets: list[str]) -> bool:
    if not targets:
        return False
    for target in targets:
        cleaned = target.replace("\\", "/").rstrip("/")
        if cleaned.startswith("/") or ".." in cleaned.split("/") or re.match(r"^[A-Za-z]:", cleaned):
            return False
        if Path(cleaned).name not in SAFE_CLEAN_TARGETS:
            return False
    return True


def inspect_delete_segment(tokens: list[str]) -> tuple[str, str] | None:
    if not tokens:
        return None
    cmd = tokens[0].lower()
    args = tokens[1:]

    if cmd == "rm":
        has_r = False
        has_f = False
        targets: list[str] = []
        end_opts = False
        for arg in args:
            if arg == "--":
                end_opts = True
                continue
            if not end_opts and arg.startswith("--"):
                low = arg.lower()
                if low == "--recursive":
                    has_r = True
                elif low == "--force":
                    has_f = True
                continue
            if not end_opts and arg.startswith("-") and len(arg) > 1:
                flags = arg[1:].lower()
                if "r" in flags:
                    has_r = True
                if "f" in flags:
                    has_f = True
                continue
            targets.append(arg)
        if has_r and any(is_catastrophic_target(t) for t in targets):
            return "deny", "catastrophic-rm"
        if has_r and has_f:
            if is_safe_clean_targets(targets):
                return None
            return "warn", "recursive-delete"
        return None

    if cmd in {"remove-item", "ri", "del", "rd", "rmdir"}:
        low_args = [a.lower() for a in args]
        has_recurse = any(a in {"-recurse", "-r", "/s"} for a in low_args)
        has_force = any(a in {"-force", "-fo", "/q", "/f"} for a in low_args)
        targets = [
            a for a in args if not a.startswith("-") and not (a.startswith("/") and len(a) == 2 and a[1].isalpha())
        ]
        if has_recurse and any(is_catastrophic_target(t) for t in targets):
            return "deny", "catastrophic-win-rm"
        if has_recurse and has_force:
            if is_safe_clean_targets(targets):
                return None
            return "warn", "recursive-delete"
        return None

    return None


def inspect_git_push_segment(tokens: list[str]) -> tuple[str, str] | None:
    if len(tokens) < 2 or tokens[0].lower() != "git" or tokens[1].lower() != "push":
        return None
    rest = tokens[2:]
    low_rest = [t.lower() for t in rest]
    has_force_flag = any(
        t in {"-f", "--force", "--force-with-lease"} or t.startswith("--force-with-lease=") for t in low_rest
    )
    has_plus_default = any(re.match(r"^\+(?:.*:)?(?:main|master)$", t) for t in low_rest)
    targets_default = any(t in {"main", "master"} or t.endswith((":main", ":master")) for t in low_rest)
    if has_plus_default or (has_force_flag and targets_default):
        return "deny", "force-push-default"
    if has_force_flag or any(t.startswith("+") and len(t) > 1 for t in low_rest):
        return "warn", "git-force-push"
    return None


def unwrap_prefix_tokens(tokens: list[str]) -> list[str]:
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        low = tok.lower()
        if low in {"sudo", "command", "nohup", "time", "env"}:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 1
            continue
        if "=" in tok and not tok.startswith("-") and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            i += 1
            continue
        break
    return tokens[i:]


def inspect_segment(segment: str) -> tuple[str, str]:
    if DISK_WIPE_RE.search(segment):
        return "deny", f"[ZAL Guard Hard-Deny:disk-wipe] 偵測到極高風險不可逆指令，已強制攔截：{segment[:160]}"

    tokens = unwrap_prefix_tokens(tokenize_segment(segment))
    del_hit = inspect_delete_segment(tokens)
    if del_hit is not None:
        level, label = del_hit
        if level == "deny":
            return "deny", f"[ZAL Guard Hard-Deny:{label}] 偵測到極高風險不可逆指令，已強制攔截：{segment[:160]}"
        return "warn", f"[ZAL Guard Warning:{label}] 偵測到破壞性指令，執行前必須取得使用者明確確認：{segment[:160]}"

    push_hit = inspect_git_push_segment(tokens)
    if push_hit is not None:
        level, label = push_hit
        if level == "deny":
            return "deny", f"[ZAL Guard Hard-Deny:{label}] 偵測到向主分支強制推送，已強制攔截：{segment[:160]}"
        return "warn", f"[ZAL Guard Warning:{label}] 偵測到 git force-push，執行前必須取得使用者明確確認：{segment[:160]}"

    for label, pattern in (
        ("git-reset-hard", GIT_RESET_CLEAN_RE),
        ("sql-destructive", SQL_DESTRUCTIVE_RE),
        ("sql-delete-no-where", SQL_DELETE_NO_WHERE_RE),
        ("infra-destructive", INFRA_DESTRUCTIVE_RE),
    ):
        if pattern.search(segment):
            return "warn", f"[ZAL Guard Warning:{label}] 偵測到破壞性指令，執行前必須取得使用者明確確認：{segment[:160]}"

    return "allow", ""


def inspect_command(command: str) -> tuple[str, str]:
    cmd = command.strip()
    if not cmd:
        return "allow", ""
    warn_hit: tuple[str, str] | None = None
    for segment in split_command_segments(cmd):
        level, msg = inspect_segment(segment)
        if level == "deny":
            return level, msg
        if level == "warn" and warn_hit is None:
            warn_hit = (level, msg)
    return warn_hit if warn_hit is not None else ("allow", "")


def inspect_edit_path(raw_path: str, root: Path) -> tuple[str, str]:
    boundary = get_freeze_boundary(root)
    if boundary is None or not raw_path.strip():
        return "allow", ""
    candidate = Path(raw_path.strip())
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    try:
        resolved.relative_to(boundary)
        return "allow", ""
    except ValueError:
        return "deny", f"[ZAL Guard Freeze] 目標路徑超出已鎖定的編輯邊界（僅允許修改 {boundary} 內檔案）：{resolved}"


def extract_command(payload: dict[str, object]) -> str:
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict):
        args = tool_call.get("args")
        if isinstance(args, dict):
            for key in ("CommandLine", "command", "cmd"):
                val = args.get(key)
                if isinstance(val, str) and val.strip():
                    return val
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        for key in ("command", "CommandLine", "cmd"):
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                return val
    val = payload.get("command")
    return val if isinstance(val, str) else ""


APPLY_PATCH_PATH_RE = re.compile(r"^\*\*\*\s+(?:Update File|Add File|Delete File|Move to):\s*(.+?)\s*$", re.MULTILINE)


def extract_patch_paths(patch_text: str) -> list[str]:
    return [m.strip() for m in APPLY_PATCH_PATH_RE.findall(patch_text) if m.strip()]


def extract_edit_paths(payload: dict[str, object]) -> list[str]:
    paths: list[str] = []
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict):
        args = tool_call.get("args")
        if isinstance(args, dict):
            for key in ("Path", "TargetFile", "path", "file_path"):
                val = args.get(key)
                if isinstance(val, str) and val.strip():
                    paths.append(val.strip())
            for key in ("patch", "input"):
                val = args.get(key)
                if isinstance(val, str) and "*** " in val:
                    paths.extend(extract_patch_paths(val))
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        for key in ("file_path", "path", "Path", "target_file"):
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                paths.append(val.strip())
        for key in ("patch", "input"):
            val = tool_input.get(key)
            if isinstance(val, str) and "*** " in val:
                paths.extend(extract_patch_paths(val))
    elif isinstance(tool_input, str) and "*** " in tool_input:
        paths.extend(extract_patch_paths(tool_input))
    for key in ("file_path", "path", "Path"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            paths.append(val.strip())
    for key in ("patch", "input"):
        val = payload.get(key)
        if isinstance(val, str) and "*** " in val:
            paths.extend(extract_patch_paths(val))
    deduped: list[str] = []
    for p in paths:
        if p not in deduped:
            deduped.append(p)
    return deduped


def extract_edit_path(payload: dict[str, object]) -> str:
    paths = extract_edit_paths(payload)
    return paths[0] if paths else ""


def inspect_edit_paths(raw_paths: list[str], root: Path) -> tuple[str, str]:
    for raw_path in raw_paths:
        level, msg = inspect_edit_path(raw_path, root)
        if level != "allow":
            return level, msg
    return "allow", ""


def format_hook_decision(agent: str, level: str, message: str) -> dict[str, object]:
    if level == "allow":
        return {}
    if agent == "antigravity":
        return {"decision": "deny", "reason": message}
    if agent == "cursor":
        return {"permission": "deny" if level == "deny" else "ask", "userMessage": message, "agentMessage": message}
    if agent == "claude":
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny" if level == "deny" else "ask",
                "permissionDecisionReason": message,
            }
        }
    if agent == "codex":
        return {
            "decision": "block",
            "reason": message,
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny" if level == "deny" else "ask",
                "permissionDecisionReason": message,
            },
        }
    return {"decision": "deny", "reason": message}


def _configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="跨平台高風險指令守衛與目錄冷凍邊界工具")
    sub = parser.add_subparsers(dest="action")

    p_freeze = sub.add_parser("freeze", help="設定允許編輯的目錄邊界")
    p_freeze.add_argument("path")
    p_freeze.add_argument("--root", default=".")

    p_unfreeze = sub.add_parser("unfreeze", help="解除編輯邊界")
    p_unfreeze.add_argument("--root", default=".")

    p_status = sub.add_parser("status", help="查看目前防護狀態")
    p_status.add_argument("--root", default=".")

    p_check = sub.add_parser("check", help="作為 PreToolUse Hook 或 CLI 檢查")
    p_check.add_argument("--mode", required=True, choices=("command", "edit"))
    p_check.add_argument("--hook", default="antigravity", choices=("antigravity", "claude", "codex", "cursor", "generic"))
    p_check.add_argument("--root", default=".")
    p_check.add_argument("--input", default="", help="直接測試用的指令或路徑（未傳時讀取 stdin JSON）")

    args = parser.parse_args(argv)
    if args.action == "freeze":
        try:
            res = set_freeze(Path(args.root).resolve(), args.path)
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"設定失敗：{exc}\n")
            return 1
        sys.stdout.write(json.dumps({"status": "active", **res}, ensure_ascii=False) + "\n")
        return 0

    if args.action == "unfreeze":
        removed = clear_freeze(Path(args.root).resolve())
        sys.stdout.write(json.dumps({"status": "unfrozen", "removed": removed}, ensure_ascii=False) + "\n")
        return 0

    if args.action == "status":
        boundary = get_freeze_boundary(Path(args.root).resolve())
        sys.stdout.write(
            json.dumps(
                {
                    "destructive_command_guard": "active",
                    "freeze_boundary": str(boundary) if boundary else None,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        return 0

    if args.action == "check":
        root = Path(args.root).resolve()
        if args.input:
            if args.mode == "command":
                level, msg = inspect_command(args.input)
            else:
                level, msg = inspect_edit_path(args.input, root)
        else:
            raw_stdin = sys.stdin.read() if not sys.stdin.isatty() else ""
            try:
                payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
            except ValueError:
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            if args.mode == "command":
                level, msg = inspect_command(extract_command(payload))
            else:
                level, msg = inspect_edit_paths(extract_edit_paths(payload), root)

        out = format_hook_decision(args.hook, level, msg)
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
