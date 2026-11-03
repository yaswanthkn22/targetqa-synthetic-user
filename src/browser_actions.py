"""Playwright Browser Actions: Pure Frontend User Interaction."""
from __future__ import annotations
import asyncio
from pathlib import Path
from playwright.async_api import Browser, BrowserContext, Page
from rich.console import Console

from .config import settings

console = Console()

class BrowserActions:
    @staticmethod
    async def ensure_authenticated_context(browser: Browser) -> BrowserContext:
        """Creates an authenticated context, reusing auth.json if present."""
        if settings.auth_state_path.exists():
            try:
                context = await browser.new_context(
                    storage_state=str(settings.auth_state_path),
                    viewport={"width": 1440, "height": 900}
                )
                return context
            except Exception as e:
                console.print(f"[yellow]Auth state load failed ({e}), re-logging in...[/yellow]")

        # Perform login
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.newPage()
        try:
            console.print(f"[blue][Auth][/blue] Logging into {settings.targetqa_base_url}/login as {settings.targetqa_email}...")
            await page.goto(f"{settings.targetqa_base_url}/login", wait_until="networkidle")
            await page.fill("#email", settings.targetqa_email)
            await page.fill("#password", settings.targetqa_password)
            
            await asyncio.gather(
                page.wait_for_url(lambda u: "/login" not in u.pathname, timeout=15000),
                page.click("button[type='submit']")
            )
            await page.wait_for_timeout(1000)
            await context.storage_state(path=str(settings.auth_state_path))
            console.print("[green][Auth] Login successful. Saved auth.json.[/green]")
        finally:
            await page.close()

        return context

    @staticmethod
    async def read_challenge_screen(page: Page, slug: str) -> dict:
        """Navigates to challenge and scrapes only what is visible on the user's screen."""
        url = f"{settings.targetqa_base_url}/challenges/{slug}"
        await page.goto(url, wait_until="networkidle")
        await page.wait_for_timeout(2000)

        # Scrape visible instructions & editor code
        data = await page.evaluate("""() => {
            const titleEl = document.querySelector("h1, h2, [class*='title']");
            const title = titleEl ? titleEl.innerText.trim() : document.title;

            const descPanel = document.querySelector("[role='tabpanel'], [class*='description'], article") || document.body;
            const instructions = descPanel ? descPanel.innerText : "";

            const urlMatch = instructions.match(/TEST URL[\\s\\S]*?(https?:\\/\\/[^\\s]+|\\/lab\\/[^\\s]+)/i);
            const testUrl = urlMatch ? urlMatch[1].trim() : "";

            // Check starter code in editor
            let starterCode = "";
            if (window.monaco && window.monaco.editor) {
                const models = window.monaco.editor.getModels();
                if (models.length > 0) starterCode = models[0].getValue();
            }
            if (!starterCode) {
                const ta = document.querySelector("textarea");
                if (ta) starterCode = ta.value;
            }

            return { title, instructions, testUrl, starterCode };
        }""")
        return data

    @staticmethod
    async def write_code_to_editor(page: Page, code: str):
        """Clicks into editor and injects the candidate's code."""
        # Click the editor area to ensure focus
        editor_area = page.locator("section[aria-label='Code editor'], textarea, .monaco-editor").first
        await editor_area.click()
        await page.wait_for_timeout(600)

        # Inject code into Monaco or Textarea
        await page.evaluate("""(newCode) => {
            if (window.monaco && window.monaco.editor) {
                const models = window.monaco.editor.getModels();
                if (models && models.length > 0) {
                    models[0].setValue(newCode);
                    return;
                }
            }
            const ta = document.querySelector("textarea");
            if (ta) {
                ta.value = newCode;
                ta.dispatchEvent(new Event('input', { bubbles: true }));
                ta.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }""", code)
        await page.wait_for_timeout(400)

    @staticmethod
    async def submit_and_wait_for_results(page: Page, screenshot_dir: Path, attempt: int) -> dict:
        """Clicks Submit, monitors the live stream and test results tab."""
        submit_btn = page.locator("button:has-text('Submit'), button:has-text('Run')").first
        await submit_btn.click()

        verdict = "TIMEOUT"
        passed = False
        failed_checks = []
        passed_checks = []
        logs = ""

        # Poll for completion for up to 60 seconds
        for sec in range(60):
            await asyncio.sleep(1.0)

            # Capture stream screenshot periodically
            if sec in (2, 5, 10, 20):
                await page.screenshot(path=str(screenshot_dir / f"attempt{attempt}_stream_t{sec}s.png"))

            state = await page.evaluate("""() => {
                const dialog = document.querySelector("[role='dialog'], [class*='Dialog']");
                const dialogText = dialog ? dialog.innerText : "";

                const allTexts = Array.from(document.querySelectorAll("*")).map(e => e.innerText?.trim() || "");
                const hasPassed = allTexts.includes("Passed") || allTexts.includes("Accepted") || allTexts.includes("Solved") || dialogText.includes("Passed") || dialogText.includes("Congratulations");
                const hasFailed = allTexts.includes("Wrong Answer") || allTexts.includes("Runtime Error") || allTexts.includes("Failed");

                // Collect check chips
                const checkRows = Array.from(document.querySelectorAll("[class*='check'], tr, [role='row']"));
                const failed = [];
                const passed = [];
                for (const row of checkRows) {
                    const text = row.innerText || "";
                    if (text.includes("✓") || text.includes("Passed")) passed.push(text);
                    if (text.includes("✗") || text.includes("Failed") || text.includes("Wrong")) failed.push(text);
                }

                const consoleEl = document.querySelector("[class*='console'], [class*='terminal'], pre");
                const logs = consoleEl ? (consoleEl.innerText || "") : "";

                return { hasPassed, hasFailed, passed, failed, logs, dialogText };
            }""")

            if state["hasPassed"]:
                verdict = "PASSED"
                passed = True
                failed_checks = state["failed"]
                passed_checks = state["passed"]
                logs = state["logs"]
                break
            elif state["hasFailed"]:
                verdict = "FAILED"
                passed = False
                failed_checks = state["failed"] or ["Assertion or execution failure on screen"]
                passed_checks = state["passed"]
                logs = state["logs"]
                break

        await page.screenshot(path=str(screenshot_dir / f"attempt{attempt}_result.png"))
        return {
            "verdict": verdict,
            "passed": passed,
            "failed_checks": failed_checks,
            "passed_checks": passed_checks,
            "logs": logs or "No console logs captured."
        }
