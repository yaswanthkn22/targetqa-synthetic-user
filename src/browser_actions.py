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
        page = await context.new_page()
        try:
            console.print(f"[blue][Auth][/blue] Logging into {settings.targetqa_base_url}/login as {settings.targetqa_email}...")
            await page.goto(f"{settings.targetqa_base_url}/login", wait_until="networkidle")
            await page.fill("#email", settings.targetqa_email)
            await page.fill("#password", settings.targetqa_password)
            
            await page.click("button[type='submit']")
            await page.wait_for_url(lambda u: "/login" not in str(u), timeout=15000)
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

            return {
                title,
                instructions,
                test_url: testUrl,
                starter_code: starterCode
            };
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
        """Clicks Submit, monitors the live stream until completion, and extracts results."""
        submit_btn = page.locator("button:has-text('Submit'), button:has-text('Run')").first
        await submit_btn.click()
        console.print(f"[cyan][Runner][/cyan] Clicked Submit. Waiting for execution runner...")

        # 1. Wait up to 5s for the execution to transition to 'running' (Stop button appears)
        try:
            await page.wait_for_selector("button:has-text('Stop')", timeout=5000)
            console.print("[cyan][Runner][/cyan] Runner is active. Streaming live execution...")
        except Exception:
            # If fast run or local mock, it might complete immediately
            pass

        # 2. Monitor execution and take screenshots while Stop button is present
        start_time = asyncio.get_event_loop().time()
        for sec in range(1, 60):
            await asyncio.sleep(1.0)
            
            # Capture stream screenshot periodically
            if sec in (2, 5, 10, 15, 25):
                await page.screenshot(path=str(screenshot_dir / f"attempt{attempt}_stream_t{sec}s.png"))

            # Check if Stop button has disappeared (execution finished)
            is_running = await page.locator("button:has-text('Stop')").count() > 0
            if not is_running:
                console.print(f"[cyan][Runner][/cyan] Execution completed in {sec}s.")
                break

        # Give 1.5s for result tabs/dialogs to fully paint
        await page.wait_for_timeout(1500)
        await page.screenshot(path=str(screenshot_dir / f"attempt{attempt}_result.png"))

        # 3. Read final verdict & checks from Test Results tab and Dialogs
        eval_data = await page.evaluate("""() => {
            const dialog = document.querySelector("[role='dialog'], [class*='Dialog']");
            const dialogText = dialog ? (dialog.innerText || "") : "";

            // Check if Challenge Passed dialog or Accepted/Passed banner is shown
            const isDialogPassed = dialogText.includes("Passed") || dialogText.includes("Congratulations") || dialogText.includes("Solved");
            
            // Extract check items
            const checkElements = Array.from(document.querySelectorAll("[class*='check'], [role='row'], li, tr"));
            const passedChecks = [];
            const failedChecks = [];

            for (const el of checkElements) {
                const txt = (el.innerText || "").trim();
                if (!txt || txt.length > 200) continue;
                if (txt.includes("✓") || txt.toLowerCase().includes("passed")) {
                    passedChecks.push(txt.replace(/[\\r\\n]+/g, " "));
                } else if (txt.includes("✗") || txt.toLowerCase().includes("failed") || txt.toLowerCase().includes("wrong")) {
                    failedChecks.push(txt.replace(/[\\r\\n]+/g, " "));
                }
            }

            // Check test result container
            const testResultContainer = document.querySelector("[aria-label*='Test result'], [class*='test-result'], section") || document.body;
            const resultText = testResultContainer.innerText || "";
            
            const isPassed = isDialogPassed || 
                (passedChecks.length > 0 && failedChecks.length === 0) ||
                resultText.toLowerCase().includes("all checks passed") || 
                resultText.toLowerCase().includes("accepted") ||
                resultText.toLowerCase().includes("solved");

            const consoleEl = document.querySelector("[class*='console'], [class*='terminal'], pre");
            const logs = consoleEl ? (consoleEl.innerText || "") : "";

            return {
                passed: isPassed,
                passedChecks,
                failedChecks,
                logs: logs.slice(-1500)
            };
        }""")

        return {
            "verdict": "PASSED" if eval_data["passed"] else "FAILED",
            "passed": eval_data["passed"],
            "failed_checks": eval_data["failedChecks"] or (["Checks did not pass"] if not eval_data["passed"] else []),
            "passed_checks": eval_data["passedChecks"],
            "logs": eval_data["logs"] or "No console logs captured."
        }
