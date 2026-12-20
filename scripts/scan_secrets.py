#!/usr/bin/env python3
"""Secret / personal-data scan for the SubnetMesh repository (expects 0 findings)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "screenshots"}
TEXT_EXT = {".py", ".md", ".js", ".mjs", ".css", ".html", ".json", ".toml", ".yml", ".yaml", ".txt", ".sh", ".cfg", ".ini", ""}

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("github_token", re.compile(r"\b(?:ghp_|gho_|ghu_|ghs_|ghr_|github_pat_)[A-Za-z0-9_]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("bearer_literal", re.compile(r"Bearer\s+[A-Za-z0-9._-]{24,}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("kr_phone", re.compile(r"\b01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}\b")),
    ("kr_rrn", re.compile(r"\b\d{6}-[1-4]\d{6}\b")),
    ("bittensor_mnemonic_phrase", re.compile(r"(?i)\b(?:mnemonic|seed phrase|wallet phrase)\b\s*[:=]\s*[\"'][a-z ]{30,}[\"']")),
    ("unix_home_path", re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+")),
    ("windows_home_path", re.compile(r"C:\\\\Users\\\\[A-Za-z0-9._-]+")),
    ("workspace_abs_path", re.compile(r"/workspace/")),
    ("hardcoded_secret_assign", re.compile(r"(?i)\b(?:private_key|secret_key|mnemonic|seed_phrase|api_key|apikey|jwt)\b\s*[:=]\s*[\"'][A-Za-z0-9+/=_-]{16,}[\"']")),
]
ALLOWLIST_SUBSTRINGS = [
    "Bearer placeholder",  # test-only fake header value in tests/test_adapters.py
    "placeholder-not-a-secret",
]


def iter_files() -> list[Path]:
    out: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_EXT and path.name not in {".gitignore", ".env.example", "LICENSE"}:
            continue
        out.append(path)
    return sorted(out)


def main() -> int:
    findings: list[dict[str, object]] = []
    files = iter_files()
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = str(path.relative_to(ROOT))
        if rel == "scripts/scan_secrets.py":
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if any(allowed in line for allowed in ALLOWLIST_SUBSTRINGS):
                continue
            for name, pattern in PATTERNS:
                for m in pattern.finditer(line):
                    findings.append({"file": rel, "line": lineno, "pattern": name, "match": m.group(0)[:60]})
    print(f"scanned {len(files)} files, {len(PATTERNS)} patterns — findings: {len(findings)}")
    for f in findings:
        print(f"  [{f['pattern']}] {f['file']}:{f['line']} → {f['match']}")
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
