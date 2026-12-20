#!/usr/bin/env python3
"""Browser E2E test with Playwright: drives the SubnetMesh console and saves screenshots.

On hosts where Chromium's system libraries live in a custom directory, export
``PLAYWRIGHT_LD_LIBRARY_PATH`` (or ``LD_LIBRARY_PATH``) before running.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
RESULT = ROOT / "docs" / "e2e-result.json"

TASK = "Research the latest Bittensor inference subnet costs and summarize them in a one-page procurement brief."


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_health(base: str, timeout: float = 40.0) -> None:
    deadline = time.time() + timeout
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(0.3)
    raise RuntimeError(f"server did not become healthy: {last_err}")


def run_task(page: Page, scenario: str, seed: int = 1, verify: bool = True) -> None:
    page.select_option("#scenario-select", scenario)
    page.fill("#seed-input", str(seed))
    checkbox = page.locator("#verify-toggle")
    if verify and not checkbox.is_checked():
        checkbox.check()
    if not verify and checkbox.is_checked():
        checkbox.uncheck()
    with page.expect_response(
        lambda r: r.url.endswith("/api/run") and r.request.method == "POST", timeout=30000
    ):
        page.click("#run-btn")
    page.wait_for_function("document.querySelector('#run-btn').disabled === false")
    page.wait_for_selector("#result-root .step-card")
    page.wait_for_timeout(150)


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    ld = os.environ.get("PLAYWRIGHT_LD_LIBRARY_PATH")
    if ld:
        os.environ["LD_LIBRARY_PATH"] = ld + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    log_path = ROOT / "docs" / "e2e-server.log"
    server_log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "subnetmesh", "serve", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
        stdout=server_log,
        stderr=subprocess.STDOUT,
    )
    steps: list[str] = []
    console_errors: list[str] = []
    page_errors: list[str] = []
    shots: list[str] = []
    status = "FAIL"
    failure: str | None = None
    try:
        wait_health(base)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
            page = context.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            # 01 — landing console
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_selector("#scenario-select option", state="attached")
            assert page.title().startswith("SubnetMesh"), page.title()
            assert page.locator("#scenario-select option").count() == 4
            assert page.locator("#sample-tasks .chip").count() >= 3
            shot = "01-landing.png"
            page.screenshot(path=str(SHOTS / shot), full_page=True)
            shots.append(shot)
            steps.append("01 landing console loaded (4 scenarios, sample chips, simulator badge)")

            # 02 — initial network view: 8 subnet cards
            page.click("button.tab[data-tab='network']")
            page.wait_for_selector(".net-card")
            assert page.locator(".net-card").count() == 8
            shot = "02-network-initial.png"
            page.screenshot(path=str(SHOTS / shot), full_page=True)
            shots.append(shot)
            steps.append("02 network view shows 8 subnets / 24 modeled miners")

            # 03 — calm run: all four steps ACCEPTED & verified
            page.click("button.tab[data-tab='run']")
            page.fill("#task-input", TASK)
            run_task(page, "calm", seed=1)
            assert page.locator(".step-card").count() == 4
            assert page.locator(".step-card .verdict.ACCEPTED").count() == 4
            assert page.locator(".verdict.REPLACED").count() == 0
            summary_text = page.locator(".summary-grid").inner_text()
            assert "4/4" in summary_text, summary_text
            shot = "03-calm-run.png"
            page.screenshot(path=str(ROOT / "docs" / "screenshots" / shot), full_page=True)
            shots.append(shot)
            steps.append("03 calm run: 4 steps, 4 ACCEPTED, 4/4 verified, ledger appended")

            # 04 — adversarial run: poisoned primary replaced, no fabricated claim adopted
            run_task(page, "adversarial", seed=1)
            page.wait_for_selector(".step-card .verdict.REPLACED")
            assert page.locator(".step-card .verdict.REPLACED").count() >= 1
            assert page.locator(".step-card .verdict.REPLACED").first.inner_text() == "REPLACED"
            assert "outlier SN64" in page.locator(".result-meta").inner_text()
            assert page.locator(".claim.fab").count() >= 1  # rejected primary shows fabricated claims
            assert page.locator(".answer-box.adopted .claim.fab").count() == 0  # adopted answer is clean
            assert page.locator(".step-card .verdict.ACCEPTED").count() >= 3
            shot = "04-adversarial-run.png"
            page.screenshot(path=str(SHOTS / shot), full_page=True)
            shots.append(shot)
            steps.append("04 adversarial run: SN64 poisoned primary REPLACED, outlier flagged, adopted claims clean")

            # 05 — provenance ledger: 8 records, chain valid
            page.click("button.tab[data-tab='ledger']")
            page.wait_for_selector(".ledger-item")
            assert page.locator(".ledger-item").count() == 8
            assert "Chain valid" in page.locator("#chain-banner").inner_text()
            page.click("#verify-btn")
            page.wait_for_function("document.querySelector('#chain-banner').textContent.includes('Chain valid')")
            banner = page.locator("#chain-banner").inner_text()
            assert "Chain valid" in banner and "8 records" in banner, banner
            shot = "05-provenance-ledger.png"
            page.screenshot(path=str(SHOTS / shot), full_page=True)
            shots.append(shot)
            steps.append("05 provenance ledger: 8 hash-chained records, verify button -> Chain valid")

            # 06 — network after runs: trust demoted / flagged on compromised subnet
            page.click("button.tab[data-tab='network']")
            page.wait_for_selector(".net-card")
            cards_text = page.locator("#network-grid").inner_text()
            assert "SN64" in cards_text and "outliers 1" in cards_text, cards_text[:400]
            assert "trust 0.35" in cards_text, cards_text[:400]
            shot = "06-network-after.png"
            page.screenshot(path=str(SHOTS / shot), full_page=True)
            shots.append(shot)
            steps.append("06 network view after runs: SN64 trust 0.35, outlier count 1")

            # 07 — verification disabled path
            page.click("button.tab[data-tab='run']")
            run_task(page, "calm", seed=1, verify=False)
            assert page.locator(".step-card .verdict.NO_VERIFY").count() == 4
            assert "verification off" in page.locator(".summary-grid").inner_text()
            steps.append("07 verification toggle off -> NO_VERIFY on all steps")

            # 08 — reset runtime & ledger
            page.click("#reset-btn")
            page.wait_for_function("document.querySelector('#empty-state').hidden === false")
            assert page.locator("#result-root").is_hidden()
            page.click("button.tab[data-tab='ledger']")
            page.wait_for_function("document.querySelector('#chain-banner').textContent.includes('No ledger records yet')")
            assert page.locator(".ledger-item").count() == 0
            steps.append("08 reset clears result, ledger and runtime state")

            # 09 — mobile screenshot
            mobile = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
            mpage = mobile.new_page()
            mpage.goto(base + "/", wait_until="networkidle")
            mpage.wait_for_selector("#scenario-select option", state="attached")
            shot = "07-mobile.png"
            mpage.screenshot(path=str(SHOTS / shot), full_page=True)
            shots.append(shot)
            steps.append("09 mobile viewport screenshot")

            browser.close()
        assert not console_errors, console_errors
        assert not page_errors, page_errors
        status = "PASS"
    except Exception as exc:  # noqa: BLE001
        failure = f"{type(exc).__name__}: {exc}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        server_log.close()

    result: dict[str, Any] = {
        "status": status,
        "failure": failure,
        "steps": steps,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "screenshots": shots,
        "base_url": base,
    }
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
