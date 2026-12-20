#!/usr/bin/env python3
"""Create a self-contained release bundle and run production checks.

The web console is intentionally zero-build (plain HTML/CSS/JS served by FastAPI),
so the "production build" step is a reproducible release assembly:

1. copy the Python package, static web assets, docs and metadata into ``dist/``
2. byte-compile every Python module in the bundle (syntax check)
3. verify static assets: local-only references, required files, size budgets
4. write ``dist/MANIFEST.sha256`` and ``dist/build-manifest.json``
5. smoke-run the bundled package from ``dist/`` (import + offline task)
"""

from __future__ import annotations

import compileall
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

MAX_ASSET_BYTES = 250_000
MAX_BUNDLE_BYTES = 3_000_000
REQUIRED_WEB = ["index.html", "app.js", "styles.css"]
EXTERNAL_REF = re.compile(r"""(?:src|href)\s*=\s*["'](https?:)?//""", re.IGNORECASE)

COPY_ITEMS = [
    "subnetmesh",
    "web",
    "docs",
    "README.md",
    "LICENSE",
    "pyproject.toml",
    "requirements.txt",
    ".env.example",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_bundle() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    for name in COPY_ITEMS:
        src = ROOT / name
        dst = DIST / name
        if not src.exists():
            raise FileNotFoundError(f"missing release input: {name}")
        if src.is_dir():
            shutil.copytree(
                src,
                dst,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".mypy_cache", ".ruff_cache", "screenshots"),
            )
        else:
            shutil.copy2(src, dst)


def check_web_assets() -> dict[str, object]:
    web = DIST / "web"
    sizes: dict[str, int] = {}
    for name in REQUIRED_WEB:
        path = web / name
        if not path.exists():
            raise FileNotFoundError(f"missing web asset: {name}")
        size = path.stat().st_size
        sizes[name] = size
        if size > MAX_ASSET_BYTES:
            raise ValueError(f"web asset {name} exceeds budget: {size} bytes")
    for path in web.rglob("*"):
        if path.is_file() and path.suffix in {".html", ".js", ".css"}:
            text = path.read_text(encoding="utf-8")
            if EXTERNAL_REF.search(text):
                raise ValueError(f"external resource reference found in {path.relative_to(DIST)}")
            if "http://" in text or "https://" in text:
                raise ValueError(f"remote URL found in offline web asset {path.relative_to(DIST)}")
    return {"web_assets": sizes}


def write_manifest() -> tuple[int, int]:
    entries: list[dict[str, object]] = []
    total = 0
    for path in sorted(DIST.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(DIST).as_posix()
        if rel in {"MANIFEST.sha256", "build-manifest.json"}:
            continue
        size = path.stat().st_size
        total += size
        entries.append({"path": rel, "bytes": size, "sha256": sha256_file(path)})
    if total > MAX_BUNDLE_BYTES:
        raise ValueError(f"bundle exceeds budget: {total} bytes")
    manifest_lines = [f"{e['sha256']}  {e['path']}" for e in entries]
    (DIST / "MANIFEST.sha256").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    meta = {
        "version": "1.0.0",
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": len(entries),
        "bytes": total,
        "entries": entries,
    }
    (DIST / "build-manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return len(entries), total


def smoke_test_bundle() -> str:
    code = (
        "import sys; sys.path.insert(0, 'dist'); "
        "from subnetmesh.orchestrator import Orchestrator; "
        "o = Orchestrator(); r = o.run_task('Explain fallback routing', scenario_name='calm', seed=1); "
        "assert r.summary['completed_steps'] == r.summary['steps'] == 3, r.summary; "
        "assert o.ledger.verify().valid; "
        "print('bundle smoke ok: steps=%d verified=%d head=%s' % (r.summary['steps'], r.summary['verified_steps'], r.ledger_head[:12]))"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"bundle smoke test failed:\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout.strip()


def main() -> int:
    copy_bundle()
    if not compileall.compile_dir(str(DIST / "subnetmesh"), quiet=1, force=True):
        raise RuntimeError("byte-compilation failed")
    # remove pycache produced by compileall so the manifest stays source-only
    for cache in (DIST / "subnetmesh").rglob("__pycache__"):
        shutil.rmtree(cache)
    web_info = check_web_assets()
    files, total = write_manifest()
    smoke = smoke_test_bundle()
    print(json.dumps({
        "status": "OK",
        "dist": str(DIST.relative_to(ROOT)),
        "files": files,
        "bytes": total,
        "web_assets": web_info["web_assets"],
        "smoke": smoke,
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
