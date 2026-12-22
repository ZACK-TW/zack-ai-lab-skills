#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".gradle",
    ".idea",
    ".next",
    ".nuxt",
    ".turbo",
    ".vscode",
    ".venv",
    "__pycache__",
    "DerivedData",
    "Pods",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "out",
    "target",
    "vendor",
    "venv",
}

SKIP_REL_DIR_PREFIXES = (
    ".agents/skills",
    ".cursor/skills",
    ".claude/skills",
    ".codex/skills",
    "zack-ai-lab-skills",
)

JUNK_FILES = {".ds_store", "thumbs.db", "desktop.ini"}

EMPTY_ROOT_FILES = {
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    "copying",
    "license",
    "license.md",
    "readme",
    "readme.md",
    "readme.rst",
}

CODE_EXT = {
    ".c": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cs": "C#",
    ".dart": "Dart",
    ".go": "Go",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".mjs": "JavaScript",
    ".php": "PHP",
    ".py": "Python",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".swift": "Swift",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
}

TEST_CODE_EXT = set(CODE_EXT.keys()) | {".cjs", ".sh", ".ps1"}

MANIFEST_LANG = {
    "cargo.toml": "Rust",
    "cmakelists.txt": "C++",
    "composer.json": "PHP",
    "gemfile": "Ruby",
    "go.mod": "Go",
    "mix.exs": "Elixir",
    "package.swift": "Swift",
    "pipfile": "Python",
    "pom.xml": "Java",
    "pyproject.toml": "Python",
    "requirements.txt": "Python",
    "setup.py": "Python",
}

NODE_FRAMEWORKS = {
    "@angular/core": "Angular",
    "astro": "Astro",
    "electron": "Electron",
    "expo": "Expo",
    "express": "Express",
    "fastify": "Fastify",
    "hono": "Hono",
    "next": "Next.js",
    "nuxt": "Nuxt",
    "react": "React",
    "react-native": "React Native",
    "svelte": "Svelte",
    "vite": "Vite",
    "vue": "Vue",
}

PYTHON_FRAMEWORKS = {
    "django": "Django",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "starlette": "Starlette",
    "streamlit": "Streamlit",
}

WEB_FRONTEND_FRAMEWORKS = {
    "Angular",
    "Astro",
    "Electron",
    "Expo",
    "Flutter",
    "Next.js",
    "Nuxt",
    "React",
    "React Native",
    "Svelte",
    "Vite",
    "Vue",
}

SUITE_SKILL_NAMES = (
    "zal",
    "zal-clarify",
    "zal-architect",
    "zal-deepen",
    "zal-hygiene",
    "zal-guard",
    "zal-tdd",
    "zal-redteam",
    "zal-verify-init",
    "zal-verify-sync",
    "zal-craft",
)

AI_RULE_EXACT = {
    "agents.md",
    "claude.md",
    "gemini.md",
    ".cursorrules",
    ".windsurfrules",
    ".clinerules",
    ".github/copilot-instructions.md",
}

AI_RULE_PREFIXES = (
    ".cursor/rules/",
    ".claude/rules/",
    ".codex/rules/",
    ".windsurf/rules/",
    ".github/instructions/",
    ".agent/rules/",
    ".agents/rules/",
)

LINT_FILES = {
    ".eslintrc",
    ".eslintrc.js",
    ".eslintrc.cjs",
    ".eslintrc.json",
    ".eslintrc.yml",
    ".eslintrc.yaml",
    "eslint.config.js",
    "eslint.config.mjs",
    "eslint.config.cjs",
    "eslint.config.ts",
    "biome.json",
    "biome.jsonc",
    "ruff.toml",
    ".ruff.toml",
    ".golangci.yml",
    ".golangci.yaml",
    ".flake8",
    ".pylintrc",
}


def load_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def read_head(path: Path, limit: int = 8192) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def gitignore_ignores_env(text: str) -> bool:
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        cleaned = line.lstrip("/")
        if cleaned in {".env", ".env*", ".env.*", "*.env"}:
            return True
    return False


def is_ai_rule(rel: str, name: str) -> bool:
    low = rel.lower()
    if low in AI_RULE_EXACT or name in {"agents.md", "claude.md", "gemini.md"}:
        return True
    return any(low.startswith(prefix) for prefix in AI_RULE_PREFIXES) and low.endswith((".md", ".mdc"))


def command_text(node: object) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        parts = [str(node.get("command", "")), str(node.get("bash", ""))]
        for val in node.values():
            if isinstance(val, (dict, list)):
                parts.append(command_text(val))
        return " ".join(p for p in parts if p)
    if isinstance(node, list):
        return " ".join(command_text(item) for item in node)
    return ""


def flat_event(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    return all(isinstance(item, dict) and "hooks" not in item and "command" in item for item in value)


def antigravity_hook_status(root: Path) -> str:
    path = root / ".agents" / "hooks.json"
    if not path.is_file():
        return "missing"
    data = load_json(path)
    if not isinstance(data, dict):
        return "stale"
    hooks_obj = data.get("hooks") if isinstance(data.get("hooks"), dict) else data
    stop_entries = hooks_obj.get("Stop")
    post_entries = hooks_obj.get("PostToolUse")
    stop_text = command_text(stop_entries)
    post_text = command_text(post_entries)

    if "dune_comments.py" in stop_text or "--hook cursor" in stop_text:
        return "stale"

    for flat_key in ("SessionStart", "PreInvocation"):
        ev = hooks_obj.get(flat_key)
        if ev is not None and not flat_event(ev):
            return "stale"

    has_flat_stop = flat_event(stop_entries)
    has_antigravity_comment = "check_comments.py" in stop_text and "--hook antigravity" in stop_text
    has_stop_gate = "hook_stop_gate.py" in stop_text and "--hook antigravity" in stop_text
    has_post_edit = "hook_post_edit.py" in post_text or bool(post_text.strip())
    if has_flat_stop and (has_antigravity_comment or has_stop_gate) and has_post_edit:
        return "ready"
    if stop_text.strip() or post_text.strip():
        return "partial"
    return "missing"


def codex_hook_status(root: Path) -> str:
    path = root / ".codex" / "hooks.json"
    if not path.is_file():
        return "missing"
    data = load_json(path)
    if not isinstance(data, dict):
        return "stale"
    hooks_obj = data.get("hooks")
    if not isinstance(hooks_obj, dict):
        return "stale"
    stop_text = command_text(hooks_obj.get("Stop"))
    post_text = command_text(hooks_obj.get("PostToolUse"))
    if "--hook cursor" in stop_text or "--hook antigravity" in stop_text:
        return "stale"
    has_codex_stop = ("check_comments.py" in stop_text or "hook_stop_gate.py" in stop_text) and "--hook codex" in stop_text
    has_post_edit = "hook_post_edit.py" in post_text or bool(post_text.strip())
    if has_codex_stop and has_post_edit:
        return "ready"
    if stop_text.strip() or post_text.strip():
        return "partial"
    return "missing"


def guard_hook_status(root: Path) -> str:
    for rel in (".agents/hooks.json", ".codex/hooks.json", ".cursor/hooks.json", ".claude/settings.json"):
        path = root / rel
        if not path.is_file():
            continue
        data = load_json(path)
        if isinstance(data, dict) and "guard_check.py" in command_text(data):
            return "active"
    return "missing"


def detect_hooks(root: Path) -> list[str]:
    candidates = [
        ".agents/hooks.json",
        ".cursor/hooks.json",
        ".codex/hooks.json",
        ".windsurf/hooks.json",
    ]
    found: list[str] = []
    for rel in candidates:
        if (root / rel).is_file():
            found.append(rel)
    claude_settings = root / ".claude" / "settings.json"
    if claude_settings.is_file():
        parsed = load_json(claude_settings)
        if isinstance(parsed, dict) and parsed.get("hooks"):
            found.append(".claude/settings.json")
    gh_hooks = root / ".github" / "hooks"
    if gh_hooks.is_dir():
        for item in sorted(gh_hooks.glob("*.json")):
            found.append(item.relative_to(root).as_posix())
    return found


def detect_git_status(root: Path) -> dict[str, object]:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(root), "status", "--porcelain"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return {"is_repo": False, "dirty": False}
    if proc.returncode != 0:
        return {"is_repo": False, "dirty": False}
    return {"is_repo": True, "dirty": bool(proc.stdout.strip())}


def discover_skills(root: Path, home: Path | None = None, env: dict[str, str] | None = None) -> dict[str, str]:
    home_dir = home or Path.home()
    env_map = env if env is not None else os.environ
    claude_base = (
        Path(env_map["CLAUDE_CONFIG_DIR"].strip())
        if env_map.get("CLAUDE_CONFIG_DIR", "").strip()
        else home_dir / ".claude"
    )
    codex_base = (
        Path(env_map["CODEX_HOME"].strip())
        if env_map.get("CODEX_HOME", "").strip()
        else home_dir / ".codex"
    )
    suite_root = Path(__file__).resolve().parents[2]
    search_dirs = [
        suite_root,
        root / ".agents" / "skills",
        root / ".codex" / "skills",
        root / ".cursor" / "skills",
        root / ".claude" / "skills",
        home_dir / ".gemini" / "config" / "skills",
        home_dir / ".agents" / "skills",
        codex_base / "skills",
        home_dir / ".cursor" / "skills",
        claude_base / "skills",
    ]
    found: dict[str, str] = {}
    for base in search_dirs:
        if not base.is_dir():
            continue
        for name in SUITE_SKILL_NAMES:
            if name in found:
                continue
            skill_md = base / name / "SKILL.md"
            if skill_md.is_file():
                found[name] = str((base / name).resolve())
    return found


def module_status(strong: bool, weak: bool) -> str:
    if strong:
        return "已有"
    if weak:
        return "已有（待核對）"
    return "缺失"


def should_skip_rel_dir(rel_dir: str) -> bool:
    low = rel_dir.lower().strip("/")
    if not low:
        return False
    return any(low == prefix or low.startswith(prefix + "/") for prefix in SKIP_REL_DIR_PREFIXES)


def scan(root: Path, home: Path | None = None, env: dict[str, str] | None = None) -> dict[str, object]:
    root = root.resolve()
    languages: set[str] = set()
    frameworks: set[str] = set()
    ai_rules: list[str] = []
    has_non_empty_file = False
    has_web_entry = False
    has_specs_strong = False
    has_specs_weak = False
    has_arch_strong = False
    has_arch_weak = False
    has_sec_strong = False
    has_sec_weak = False
    has_test_strong = False
    has_test_weak = False
    has_deploy_strong = False
    has_deploy_weak = False
    has_index_strong = False
    has_env_example = False
    has_env_ignored = False

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        rel_dir = "" if current == root else current.relative_to(root).as_posix()
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                continue
            child_rel = d if not rel_dir else f"{rel_dir}/{d}"
            if should_skip_rel_dir(child_rel):
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            low_name = fname.lower()
            if low_name in JUNK_FILES:
                continue
            full_path = current / fname
            rel = fname if not rel_dir else f"{rel_dir}/{fname}"
            low_rel = rel.lower()

            if not (rel_dir == "" and low_name in EMPTY_ROOT_FILES):
                has_non_empty_file = True

            ext = full_path.suffix.lower()
            if ext in CODE_EXT:
                languages.add(CODE_EXT[ext])
            if low_name in MANIFEST_LANG:
                languages.add(MANIFEST_LANG[low_name])
            if low_name == "index.html":
                has_web_entry = True
            if low_name == "pubspec.yaml":
                languages.add("Dart")
                if re.search(r"\bflutter\b", read_head(full_path), re.IGNORECASE):
                    frameworks.add("Flutter")

            if low_name == "package.json":
                pkg = load_json(full_path)
                if isinstance(pkg, dict):
                    deps: dict[str, object] = {}
                    for key in ("dependencies", "devDependencies", "peerDependencies"):
                        section = pkg.get(key)
                        if isinstance(section, dict):
                            deps.update(section)
                    if "typescript" in deps:
                        languages.add("TypeScript")
                    else:
                        languages.add("JavaScript")
                    for dep, fw in NODE_FRAMEWORKS.items():
                        if dep in deps:
                            frameworks.add(fw)
                    scripts = pkg.get("scripts")
                    if isinstance(scripts, dict):
                        if any(k in scripts for k in ("test", "test:unit", "test:e2e", "verify")):
                            has_test_weak = True
                        if any(k in scripts for k in ("lint", "typecheck", "check")):
                            has_arch_weak = True

            if low_name in {"pyproject.toml", "requirements.txt", "pipfile"}:
                text = read_head(full_path)
                for dep, fw in PYTHON_FRAMEWORKS.items():
                    if re.search(rf"\b{re.escape(dep)}\b", text, re.IGNORECASE):
                        frameworks.add(fw)
                if re.search(r"\[tool\.ruff\]|\bruff\b", text, re.IGNORECASE):
                    has_arch_weak = True
                if re.search(r"\bpytest\b", text, re.IGNORECASE):
                    has_test_weak = True

            if low_rel.startswith("docs/specs/") and low_rel.endswith(".md"):
                has_specs_strong = True
            elif low_name in {"prd.md", "spec.md", "requirements.md"} or (
                low_rel.startswith("docs/") and "spec" in low_name
            ):
                has_specs_weak = True

            if low_rel.startswith("docs/adr/") and low_rel.endswith(".md"):
                has_arch_strong = True
            if low_name in LINT_FILES:
                has_arch_weak = True

            if low_name == ".gitignore":
                if gitignore_ignores_env(read_head(full_path, 32768)):
                    has_env_ignored = True
            if low_name in {".env.example", ".env.sample", ".env.template"}:
                has_env_example = True
            if low_rel in {"security.md", ".github/security.md"} or low_rel.startswith("docs/security"):
                has_sec_weak = True

            if ext in TEST_CODE_EXT and (
                low_rel.startswith(("test/", "tests/", "__tests__/", "e2e/"))
                or low_name.startswith("test_")
                or ".test." in low_name
                or ".spec." in low_name
                or low_name.endswith("_test.py")
                or low_name.endswith("_test.go")
            ):
                has_test_strong = True

            if low_rel == "docs/deployment-guide.md" or (low_rel.startswith("docs/deploy") and low_rel.endswith(".md")):
                has_deploy_strong = True
            elif low_name in {
                "dockerfile",
                "docker-compose.yml",
                "docker-compose.yaml",
                "compose.yml",
                "compose.yaml",
                "vercel.json",
                "fly.toml",
                "render.yaml",
            }:
                has_deploy_weak = True

            if rel_dir == "" and low_name in {"agents.md", "claude.md"}:
                has_index_strong = True

            if is_ai_rule(rel, low_name):
                ai_rules.append(rel)

    if has_env_ignored and has_env_example:
        has_sec_strong = True
    elif has_env_ignored or has_env_example:
        has_sec_weak = True

    is_web_frontend = bool(frameworks & WEB_FRONTEND_FRAMEWORKS) or has_web_entry

    return {
        "root": str(root),
        "project": "existing" if has_non_empty_file else "empty",
        "languages": sorted(languages),
        "frameworks": sorted(frameworks),
        "is_web_frontend": is_web_frontend,
        "git": detect_git_status(root),
        "modules": {
            "需求文件": module_status(has_specs_strong, has_specs_weak),
            "架構/Lint": module_status(has_arch_strong, has_arch_weak),
            "安全設定": module_status(has_sec_strong, has_sec_weak),
            "測試/驗證": module_status(has_test_strong, has_test_weak),
            "部署維運": module_status(has_deploy_strong, has_deploy_weak),
            "根索引檔": module_status(has_index_strong, False),
        },
        "ai_rules": sorted(set(ai_rules)),
        "hooks": detect_hooks(root),
        "antigravity_hook": antigravity_hook_status(root),
        "codex_hook": codex_hook_status(root),
        "guard_hook": guard_hook_status(root),
        "skills": discover_skills(root, home=home, env=env),
    }


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="掃描目標專案結構、模組狀態、AI 規則與護欄設定。")
    parser.add_argument("--root", default=".", help="目標專案根目錄（預設為目前目錄）")
    args = parser.parse_args(argv)
    payload = scan(Path(args.root))
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
