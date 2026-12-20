#!/usr/bin/env bash
# Full offline verification pipeline for SubnetMesh.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== 1/8 pytest =="
python3 -m pytest

echo "== 2/8 mypy =="
python3 -m mypy subnetmesh tests

echo "== 3/8 ruff =="
python3 -m ruff check .

echo "== 4/8 release bundle =="
python3 scripts/build_release.py

echo "== 5/8 benchmark (15 seeds) =="
python3 -m subnetmesh bench --seeds 15 --out-dir reports

echo "== 6/8 demo CLI =="
python3 -m subnetmesh demo

echo "== 7/8 secret scan =="
python3 scripts/scan_secrets.py

echo "== 8/8 playwright e2e =="
if [ -n "${PLAYWRIGHT_LD_LIBRARY_PATH:-}" ]; then
  LD_LIBRARY_PATH="$PLAYWRIGHT_LD_LIBRARY_PATH" python3 scripts/e2e_playwright.py
else
  python3 scripts/e2e_playwright.py
fi

echo "ALL VERIFICATION STEPS PASSED"
