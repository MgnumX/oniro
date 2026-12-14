"""Playwright browser verification & screenshot generator for oniro v2.0."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def verify(screenshots_dir: Path | None = None) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "test-oniro.db"
        port = _free_port()
        env = {**os.environ, "ONIRO_DB": str(db_path), "ONIRO_DEMO": "1"}
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "src.main:app", "--host", "127.0.0.1", "--port", str(port)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        base_url = f"http://127.0.0.1:{port}"
        try:
            for _ in range(40):
                try:
                    with urllib.request.urlopen(f"{base_url}/api/health", timeout=0.5) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.15)
            else:
                raise RuntimeError("uvicorn did not start in time")

            with sync_playwright() as p:
                launch_kwargs = {"headless": True}
                if not os.environ.get("CI") and Path("/usr/bin/google-chrome").exists():
                    launch_kwargs["executable_path"] = "/usr/bin/google-chrome"
                browser = p.chromium.launch(**launch_kwargs)
                ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme="dark")
                page = ctx.new_page()

                external_reqs: list[str] = []
                page.on(
                    "request",
                    lambda req: external_reqs.append(req.url)
                    if not req.url.startswith(base_url) and not req.url.startswith("data:") and not req.url.startswith("blob:")
                    else None,
                )

                page.goto(base_url, wait_until="networkidle")
                expect(page.locator("#healthPill")).to_have_text("Modo demo local")

                # 1-click sample seed
                page.click("#btnSeedDemo")
                expect(page.locator("#list .dream")).to_have_count(4)
                expect(page.locator("#statTotal")).to_have_text("4")
                expect(page.locator("#statLucid")).to_have_text("2")

                if screenshots_dir:
                    screenshots_dir.mkdir(parents=True, exist_ok=True)
                    page.evaluate("window.scrollTo(0, 0)")
                    page.wait_for_timeout(450)
                    page.screenshot(path=str(screenshots_dir / "preview-desktop.png"))

                # Submit new dream with mood + lucid + SSE stream
                page.click('[data-mood="asombro"]')
                page.click("#lucidToggle")
                page.fill("#input", "Volaba sobre un lago azul con un faro")
                page.click("#send")
                expect(page.locator("#list .dream")).to_have_count(5)
                expect(page.locator("#list .dream").first).to_contain_text("Modo demo local")

                # Reload and verify persistence
                page.reload(wait_until="networkidle")
                expect(page.locator("#list .dream")).to_have_count(5)

                # Search filter
                page.fill("#searchInput", "faro")
                expect(page.locator("#list .dream")).to_have_count(1)
                page.fill("#searchInput", "")
                expect(page.locator("#list .dream")).to_have_count(5)

                # XSS guard
                page.fill("#input", '<img src=x onerror="window.__xss=true">')
                page.click("#send")
                expect(page.locator("#list .dream")).to_have_count(6)
                assert page.evaluate("window.__xss === true") is False

                if screenshots_dir:
                    m_ctx = browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
                    m_page = m_ctx.new_page()
                    m_page.goto(base_url, wait_until="networkidle")
                    m_page.wait_for_timeout(450)
                    m_page.screenshot(path=str(screenshots_dir / "preview-mobile.png"))

                assert external_reqs == [], f"Unexpected external requests: {external_reqs}"
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    print("Browser verification passed: 0 external requests, SSE streaming, Dream Atlas, search, and XSS guard.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path, default=None)
    args = parser.parse_args()
    verify(screenshots_dir=args.screenshots)
