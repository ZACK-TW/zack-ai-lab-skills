#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import subprocess
import sys
import tokenize
from collections import Counter
from pathlib import Path

STRICT_MESSAGE = "禁止用註解解釋臨時補丁或提醒下一個 Agent，請透過命名、型別或測試表達意圖並直接修復根因。"
PRAGMATIC_MESSAGE = "偵測到 AI 冗餘／補丁型註解；請改以清楚命名、型別或測試表達意圖（保留公開文件註解與 WHY: 設計理由）。"

HASH_EXT = {".php", ".py", ".rb", ".sh"}
JS_TS_EXT = {".cjs", ".js", ".jsx", ".mjs", ".ts", ".tsx"}
SLASH_EXT = JS_TS_EXT | {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".go",
    ".h",
    ".hpp",
    ".java",
    ".kt",
    ".kts",
    ".rs",
    ".swift",
}
SOURCE_EXT = HASH_EXT | SLASH_EXT

SKIP_PARTS = {"node_modules", "__pycache__", "dist", "build", "vendor", ".git"}
SKIP_PREFIXES = (
    ".agents/skills/",
    ".codex/skills/",
    ".cursor/skills/",
    ".claude/skills/",
    ".agents/hooks/",
    ".cursor/hooks/",
    ".claude/hooks/",
    ".codex/hooks/",
    ".github/hooks/",
    ".windsurf/hooks/",
    "zack-ai-lab-skills/",
)

DIRECTIVE_PATTERNS = (
    re.compile(r"^#!"),
    re.compile(r"^#\s*-\*-\s*coding[:=]"),
    re.compile(r"^#\s*coding[:=]"),
    re.compile(r"^//go:"),
    re.compile(r"^//\+build\b"),
    re.compile(r"^//export\b"),
    re.compile(r"^//line\b"),
    re.compile(r"^///\s*<reference\b"),
)

PRAGMATIC_ALLOW_PATTERNS = (
    re.compile(r"^(?:#|//|/\*+)\s*(?:WHY|RATIONALE|INVARIANT|CONTRACT|SECURITY)\s*:", re.IGNORECASE),
    re.compile(r"^/\*\*"),
)

PRAGMATIC_SLOP_PATTERNS = (
    re.compile(r"\b(?:TODO|FIXME|HACK|XXX|WORKAROUND|TEMP|TEMPORARY)\b", re.IGNORECASE),
    re.compile(r"(?:next\s+agent|for\s+the\s+agent|temporary\s+fix|quick\s+hack|patch\s+for)", re.IGNORECASE),
    re.compile(r"(?:臨時補丁|临时补丁|暫時|暂时|先這樣|先这样|提醒下一個|提醒下一个|待修|之後再改|之后再改)"),
    re.compile(r"(?:fix\s+later|remove\s+later|do\s+not\s+touch|don't\s+touch|leave\s+this\s+alone)", re.IGNORECASE),
)

REGEX_PREV_KEYWORDS = {"return", "case", "throw", "typeof", "void", "delete", "in", "of", "new", "yield", "await", "else"}


def is_directive(comment_text: str) -> bool:
    stripped = comment_text.strip()
    return any(pat.match(stripped) for pat in DIRECTIVE_PATTERNS)


def is_pragmatic_violation(comment_text: str) -> bool:
    stripped = comment_text.strip()
    if is_directive(stripped):
        return False
    if any(pat.match(stripped) for pat in PRAGMATIC_ALLOW_PATTERNS):
        return False
    return any(pat.search(stripped) for pat in PRAGMATIC_SLOP_PATTERNS)


def is_strict_violation(comment_text: str) -> bool:
    return not is_directive(comment_text.strip())


def scan_python_source(source: str, mode: str) -> list[tuple[int, int, str]]:
    hits: list[tuple[int, int, str]] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        tokens = []

    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            line_no = tok.start[0]
            text = tok.string.strip()
            if line_no <= 2 and is_directive(text):
                continue
            violated = is_strict_violation(text) if mode == "strict" else is_pragmatic_violation(text)
            if violated:
                hits.append((line_no, line_no, text))

    if mode == "strict":
        try:
            tree = ast.parse(source)
        except SyntaxError:
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    snippet = node.value.value.strip().splitlines()[0][:80] if node.value.value.strip() else '""'
                    end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
                    hits.append((node.lineno, end_line, f'"""{snippet}"""'))
    return hits


def can_start_js_regex(source: str, index: int) -> bool:
    j = index - 1
    while j >= 0 and source[j] in " \t\r":
        j -= 1
    if j < 0 or source[j] == "\n":
        return True
    prev = source[j]
    if prev in "([{:;,=!?&|+-*%^~<>":
        return True
    if prev.isalnum() or prev in "_$":
        k = j
        while k >= 0 and (source[k].isalnum() or source[k] in "_$"):
            k -= 1
        word = source[k + 1 : j + 1]
        return word in REGEX_PREV_KEYWORDS
    return False


def consume_js_regex(source: str, start: int) -> int | None:
    n = len(source)
    i = start + 1
    in_class = False
    while i < n:
        ch = source[i]
        if ch == "\n":
            return None
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            in_class = True
        elif ch == "]" and in_class:
            in_class = False
        elif ch == "/" and not in_class:
            i += 1
            while i < n and source[i].isalpha():
                i += 1
            return i
        i += 1
    return None


def is_rust_char_literal(source: str, i: int) -> bool:
    n = len(source)
    if i + 2 >= n:
        return False
    if source[i + 1] == "\\":
        j = i + 2
        while j < n and j < i + 10 and source[j] != "\n":
            if source[j] == "'":
                return True
            j += 1
        return False
    return source[i + 2] == "'" and source[i + 1] != "\n"


def scan_slash_source(source: str, mode: str, ext: str = ".ts") -> list[tuple[int, int, str]]:
    hits: list[tuple[int, int, str]] = []
    n = len(source)
    i = 0
    line_no = 1
    in_quote: str | None = None
    in_block = False
    block_start_line = 1
    block_chars: list[str] = []
    is_js_ts = ext in JS_TS_EXT
    is_go = ext == ".go"
    is_rust = ext == ".rs"

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if in_block:
            block_chars.append(ch)
            if ch == "\n":
                line_no += 1
            if ch == "*" and nxt == "/":
                block_chars.append("/")
                comment_text = "".join(block_chars).strip()
                violated = is_strict_violation(comment_text) if mode == "strict" else is_pragmatic_violation(comment_text)
                if violated:
                    preview = " ".join(part.strip() for part in comment_text.splitlines())[:100]
                    hits.append((block_start_line, line_no, preview))
                block_chars = []
                in_block = False
                i += 2
                continue
            i += 1
            continue

        if in_quote is not None:
            if ch == "\\" and not (is_go and in_quote == "`") and i + 1 < n:
                if nxt == "\n":
                    line_no += 1
                i += 2
                continue
            if ch == "\n":
                line_no += 1
                if in_quote != "`":
                    in_quote = None
            elif ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ('"', "`"):
            in_quote = ch
            i += 1
            continue

        if ch == "'":
            if not is_rust or is_rust_char_literal(source, i):
                in_quote = "'"
            i += 1
            continue

        if ch == "/" and nxt == "/":
            end = source.find("\n", i)
            if end == -1:
                end = n
            comment_text = source[i:end].strip()
            violated = is_strict_violation(comment_text) if mode == "strict" else is_pragmatic_violation(comment_text)
            if violated:
                hits.append((line_no, line_no, comment_text[:100]))
            i = end
            continue

        if ch == "/" and nxt == "*":
            in_block = True
            block_start_line = line_no
            block_chars = ["/", "*"]
            i += 2
            continue

        if ch == "/" and is_js_ts and can_start_js_regex(source, i):
            regex_end = consume_js_regex(source, i)
            if regex_end is not None:
                i = regex_end
                continue

        if ch == "\n":
            line_no += 1
        i += 1

    return hits


def scan_hash_source(source: str, mode: str) -> list[tuple[int, int, str]]:
    hits: list[tuple[int, int, str]] = []
    for line_no, raw in enumerate(source.splitlines(), start=1):
        in_quote: str | None = None
        i = 0
        while i < len(raw):
            ch = raw[i]
            if in_quote:
                if ch == "\\" and i + 1 < len(raw):
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                i += 1
                continue
            if ch in ('"', "'"):
                in_quote = ch
                i += 1
                continue
            if ch == "#":
                comment_text = raw[i:].strip()
                if line_no <= 2 and is_directive(comment_text):
                    break
                violated = is_strict_violation(comment_text) if mode == "strict" else is_pragmatic_violation(comment_text)
                if violated:
                    hits.append((line_no, line_no, comment_text[:100]))
                break
            i += 1
    return hits


def scan_file_content(path_str: str, source: str, mode: str) -> list[tuple[int, int, str]]:
    ext = Path(path_str).suffix.lower()
    if ext == ".py":
        return scan_python_source(source, mode)
    if ext in SLASH_EXT:
        return scan_slash_source(source, mode, ext=ext)
    if ext in HASH_EXT:
        return scan_hash_source(source, mode)
    return []


def skipped_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("/")
    if not norm:
        return True
    if any(norm.startswith(prefix) for prefix in SKIP_PREFIXES):
        return True
    parts = Path(norm).parts
    if any(part in SKIP_PARTS for part in parts):
        return True
    return Path(norm).suffix.lower() not in SOURCE_EXT


def git_run(root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def inside_repo(root: Path) -> bool:
    proc = git_run(root, "rev-parse", "--is-inside-work-tree")
    return proc is not None and proc.returncode == 0 and proc.stdout.strip() == "true"


def parse_diff_added_line_numbers(diff_text: str) -> dict[str, set[int]]:
    added: dict[str, set[int]] = {}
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
            if current_file and not skipped_path(current_file):
                added.setdefault(current_file, set()).add(current_line)
            current_line += 1
    return added


def ignored_paths(root: Path, paths: list[str]) -> set[str]:
    if not paths:
        return set()
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(root), "check-ignore", "--stdin"],
            input="\n".join(paths) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if proc.returncode not in (0, 1):
        return set()
    return {line.strip().replace("\\", "/") for line in proc.stdout.splitlines() if line.strip()}


def collect_hits(
    root: Path,
    mode: str,
    staged_only: bool = False,
    only_files: list[str] | None = None,
) -> list[tuple[str, int, str]]:
    if not inside_repo(root):
        return []
    added_map: dict[str, set[int]] = {}
    diff_cmds = [("diff", "--cached", "--unified=0", "--no-color")]
    if not staged_only:
        diff_cmds.insert(0, ("diff", "--unified=0", "--no-color"))

    for cmd in diff_cmds:
        proc = git_run(root, *cmd)
        if proc and proc.returncode == 0 and proc.stdout:
            parsed = parse_diff_added_line_numbers(proc.stdout)
            for rel, lines in parsed.items():
                added_map.setdefault(rel, set()).update(lines)

    untracked_files: set[str] = set()
    if not staged_only:
        proc = git_run(root, "ls-files", "--others", "--exclude-standard")
        if proc and proc.returncode == 0:
            for rel in proc.stdout.splitlines():
                rel = rel.strip().replace("\\", "/")
                if rel and not skipped_path(rel):
                    untracked_files.add(rel)

    all_paths = sorted(set(added_map.keys()) | untracked_files)
    ignored = ignored_paths(root, all_paths)
    allowed_filter = {p.replace("\\", "/").lstrip("/") for p in only_files} if only_files else None

    hits: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int, str]] = set()
    for rel in all_paths:
        norm = rel.replace("\\", "/").lstrip("/")
        if norm in ignored:
            continue
        if allowed_filter is not None and norm not in allowed_filter:
            continue
        full = root / norm
        if not full.is_file():
            continue
        try:
            source = full.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        line_hits = scan_file_content(norm, source, mode)
        restrict_lines = added_map.get(norm)
        for start_line, end_line, text in line_hits:
            if restrict_lines is not None and norm not in untracked_files:
                if not any(ln in restrict_lines for ln in range(start_line, end_line + 1)):
                    continue
            item = (norm, start_line, text)
            if item not in seen:
                seen.add(item)
                hits.append(item)
    return hits


def format_hits(hits: list[tuple[str, int, str]], mode: str) -> str:
    header = STRICT_MESSAGE if mode == "strict" else PRAGMATIC_MESSAGE
    lines = [header]
    for path, line_no, text in hits[:12]:
        lines.append(f"- {path}:{line_no}: {text}")
    if len(hits) > 12:
        lines.append(f"... 以及另外 {len(hits) - 12} 處命中")
    return "\n".join(lines)


def state_file(root: Path) -> Path | None:
    proc = git_run(root, "rev-parse", "--git-dir")
    if not proc or proc.returncode != 0:
        return None
    git_dir = Path(proc.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = (root / git_dir).resolve()
    return git_dir / "zal-hygiene-comments-state.json"


def conversation_key(payload: dict[str, object]) -> str:
    for key in ("rootConversationId", "conversationId", "conversation_id", "session_id", "sessionId"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return "default"


def is_record_event(payload: dict[str, object]) -> bool:
    ev = str(payload.get("hook_event_name") or payload.get("event") or payload.get("hookEvent") or "").lower()
    return ev in {"sessionstart", "beforesubmitprompt", "userpromptsubmit", "preinvocation"}


def should_allow_stop(payload: dict[str, object]) -> bool:
    if payload.get("continuationActive") is True or payload.get("stop_hook_active") is True:
        return True
    for key in ("executionNum", "loop_count"):
        val = payload.get(key)
        if isinstance(val, int) and val > 0:
            return True
    term = str(payload.get("terminationReason", "")).upper()
    if term in {"USER_CANCELED", "ERROR", "ABORTED"}:
        return True
    return False


def block_payload(agent: str, message: str) -> dict[str, object]:
    if agent == "antigravity":
        return {"decision": "continue", "reason": message}
    if agent == "cursor":
        return {"followup_message": message}
    if agent == "gemini":
        return {"decision": "deny", "reason": message}
    return {"decision": "block", "reason": message}


def load_state(path: Path | None) -> dict[str, object] | None:
    if path is None or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save_state(path: Path | None, conv_key: str, hits: list[tuple[str, int, str]]) -> None:
    if path is None:
        return
    try:
        path.write_text(
            json.dumps(
                {"conversation": conv_key, "hits": [[p, t] for p, _, t in hits]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def handle_hook(agent: str, mode: str, root: Path, payload: dict[str, object]) -> tuple[int, str, str]:
    if agent == "windsurf":
        content = str(payload.get("content") or payload.get("new_content") or "")
        file_path = str(payload.get("file_path") or payload.get("path") or "file.py")
        found = scan_file_content(file_path, content, mode)
        if found:
            formatted = format_hits([(file_path, start, tx) for start, _, tx in found], mode)
            return 2, "", formatted + "\n"
        return 0, "{}\n", ""

    s_path = state_file(root)
    conv_key = conversation_key(payload)
    modified = payload.get("modified_files")
    only_files = [str(p) for p in modified] if isinstance(modified, list) and modified else None

    if is_record_event(payload):
        hits = collect_hits(root, mode=mode, staged_only=False)
        save_state(s_path, conv_key, hits)
        return 0, "{}\n", ""

    if should_allow_stop(payload):
        return 0, "{}\n", ""

    state = load_state(s_path)
    hits = collect_hits(root, mode=mode, staged_only=False, only_files=only_files)
    if state is None or state.get("conversation") != conv_key:
        save_state(s_path, conv_key, hits)
        return 0, "{}\n", ""

    baseline = Counter(tuple(row) for row in state.get("hits", []) if isinstance(row, list) and len(row) == 2)
    new_hits: list[tuple[str, int, str]] = []
    remaining = Counter(baseline)
    for hit in hits:
        key = (hit[0], hit[2])
        if remaining[key] > 0:
            remaining[key] -= 1
        else:
            new_hits.append(hit)

    save_state(s_path, conv_key, hits)
    if not new_hits:
        return 0, "{}\n", ""
    return 0, json.dumps(block_payload(agent, format_hits(new_hits, mode)), ensure_ascii=False) + "\n", ""


def _configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="雙模式註解檢查與跨宿主 Hook 腳本")
    parser.add_argument("--mode", default="pragmatic", choices=("pragmatic", "strict"))
    parser.add_argument(
        "--hook",
        default="",
        choices=("", "antigravity", "cursor", "claude", "codex", "copilot", "gemini", "windsurf"),
    )
    parser.add_argument("--pre-commit", action="store_true")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    if args.hook:
        raw_stdin = sys.stdin.read() if not sys.stdin.isatty() else ""
        try:
            payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        code, out, err = handle_hook(args.hook, args.mode, root, payload)
        if out:
            sys.stdout.write(out)
        if err:
            sys.stderr.write(err)
        return code

    hits = collect_hits(root, mode=args.mode, staged_only=args.pre_commit)
    if not hits:
        return 0
    sys.stdout.write(format_hits(hits, args.mode) + "\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
