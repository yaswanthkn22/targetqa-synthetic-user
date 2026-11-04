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
    async def read_challenge_screen(page: Page, slug: str, language: str | None = None) -> dict:
        """Navigates to challenge and scrapes only what is visible on the user's screen."""
        query_param = f"?lang={language}" if language else ""
        url = f"{settings.targetqa_base_url}/challenges/{slug}{query_param}"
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
        """Clicks into editor, activates Monaco/textarea, and reliably injects candidate code."""
        # Click editor area to ensure focus and activate Monaco if lazy-mounted
        editor_area = page.locator("section[aria-label='Code editor'], textarea, .monaco-editor").first
        if await editor_area.count() > 0:
            await editor_area.click()

        # Poll up to 3s for Monaco editor or textarea to mount and accept the code
        for _ in range(15):
            injected = await page.evaluate("""(newCode) => {
                if (window.monaco && window.monaco.editor) {
                    const editors = window.monaco.editor.getEditors();
                    if (editors && editors.length > 0) {
                        editors[0].setValue(newCode);
                        return true;
                    }
                    const models = window.monaco.editor.getModels();
                    if (models && models.length > 0) {
                        models[0].setValue(newCode);
                        return true;
                    }
                }
                const ta = document.querySelector("textarea");
                if (ta) {
                    const proto = window.HTMLTextAreaElement.prototype;
                    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                    if (setter) {
                        setter.call(ta, newCode);
                    } else {
                        ta.value = newCode;
                    }
                    ta.dispatchEvent(new Event('input', { bubbles: true }));
                    ta.dispatchEvent(new Event('change', { bubbles: true }));
                    return true;
                }
                return false;
            }""", code)
            if injected:
                break
            await asyncio.sleep(0.2)

        # Allow 400ms for React state / editor model events to settle
        await asyncio.sleep(0.4)

    @staticmethod
    async def submit_and_wait_for_results(page: Page, screenshot_dir: Path, attempt: int) -> dict:
        """Clicks Submit, monitors the live stream until completion, handles locks, and extracts results."""
        max_run_retries = 3

        for run_try in range(1, max_run_retries + 1):
            submit_btn = page.locator("button:has-text('Submit'), button:has-text('Run')").first
            await submit_btn.click()
            console.print(f"[cyan][Runner][/cyan] Clicked Submit (run attempt {run_try}). Waiting for runner...")

            # 1. Wait up to 5s for the execution to transition to 'running' (Stop button appears)
            try:
                await page.wait_for_selector("button:has-text('Stop')", timeout=5000)
                console.print("[cyan][Runner][/cyan] Runner is active. Streaming live execution...")
            except Exception:
                # If fast run or immediate completion/error, continue to evaluate
                pass

            # 2. Monitor execution and take screenshots while Stop button is present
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
            await asyncio.sleep(1.5)
            await page.screenshot(path=str(screenshot_dir / f"attempt{attempt}_result.png"))

            # 3. Read final verdict & checks from Test Results tab and Dialogs
            eval_data = await page.evaluate("""() => {
                // 1. Dialog check
                const dialog = document.querySelector("[role='dialog'], [class*='Dialog']");
                const dialogText = dialog ? (dialog.innerText || "") : "";
                const isDialogPassed = dialogText.includes("Passed") || dialogText.includes("Congratulations") || dialogText.includes("Solved");

                // 2. Status banner
                const statusBanner = document.querySelector("[role='status']");
                const statusText = statusBanner ? statusBanner.innerText.toLowerCase() : "";

                // 3. Error box
                const errorPre = document.querySelector("details pre, [class*='text-rose-100']");
                const errorText = errorPre ? errorPre.innerText.trim() : "";
                const isConcurrencyLock = errorText.toLowerCase().includes("another run is still in progress");

                // 4. Validation results list
                const validationSection = document.querySelector("section[aria-label='Validation results'], section");
                const validationItems = validationSection ? Array.from(validationSection.querySelectorAll("li")) : [];
                
                const passedChecks = [];
                const failedChecks = [];

                for (const li of validationItems) {
                    const titleEl = li.querySelector("span[class*='font-medium'], h4, span");
                    const title = titleEl ? titleEl.innerText.trim() : "";
                    const statusEl = li.querySelector("span[class*='uppercase']");
                    const status = statusEl ? statusEl.innerText.trim().toUpperCase() : "";
                    const detailEl = li.querySelector("div[class*='font-mono']");
                    const detail = detailEl ? detailEl.innerText.trim() : "";
                    
                    const summary = `${title} [${status}]${detail ? ': ' + detail : ''}`;
                    if (status === "PASSED" || li.innerText.includes("PASSED")) {
                        passedChecks.push(summary);
                    } else if (status === "FAILED" || li.innerText.includes("FAILED")) {
                        failedChecks.push(summary);
                    }
                }

                // 5. Fallback chips if list wasn't populated
                if (passedChecks.length === 0 && failedChecks.length === 0) {
                    const checkElements = Array.from(document.querySelectorAll("[class*='check'], [role='row'], li, tr"));
                    for (const el of checkElements) {
                        const txt = (el.innerText || "").trim();
                        if (!txt || txt.length > 200) continue;
                        if (txt.includes("✓") || txt.toLowerCase().includes("passed")) {
                            passedChecks.push(txt.replace(/[\\r\\n]+/g, " "));
                        } else if (txt.includes("✗") || txt.toLowerCase().includes("failed") || txt.toLowerCase().includes("wrong")) {
                            failedChecks.push(txt.replace(/[\\r\\n]+/g, " "));
                        }
                    }
                }

                // 6. Overall verdict
                const hasFailedMarks = failedChecks.length > 0 || statusText.includes("wrong answer") || (errorText.length > 0 && !isConcurrencyLock);
                const isPassed = isDialogPassed ||
                    (!hasFailedMarks && (statusText.includes("passed") || statusText.includes("accepted") || statusText.includes("solved") || passedChecks.length > 0));

                // 7. Extract logs
                const consoleEl = document.querySelector("[class*='console'], [class*='terminal'], pre:not([class*='text-rose-100'])");
                let logs = consoleEl ? (consoleEl.innerText || "").trim() : "";
                if (errorText) {
                    logs = `Execution Error:\\n${errorText}\\n\\n${logs}`.trim();
                }
                if (failedChecks.length > 0) {
                    logs = `Failed Validations:\\n${failedChecks.join('\\n')}\\n\\n${logs}`.trim();
                }

                return {
                    passed: isPassed,
                    isConcurrencyLock,
                    statusText,
                    errorText,
                    passedChecks,
                    failedChecks,
                    logs: logs.slice(-2000)
                };
            }""")

            # If concurrency lock collided ("Another run is still in progress"), wait and retry
            if eval_data["isConcurrencyLock"] and run_try < max_run_retries:
                console.print(f"[yellow][Runner] Server lock active ('Another run is still in progress'). Waiting 3.5s before retry {run_try+1}...[/yellow]")
                await asyncio.sleep(3.5)
                continue

            return {
                "verdict": "PASSED" if eval_data["passed"] else "FAILED",
                "passed": eval_data["passed"],
                "failed_checks": eval_data["failedChecks"] or (["Checks did not pass"] if not eval_data["passed"] else []),
                "passed_checks": eval_data["passedChecks"],
                "logs": eval_data["logs"] or "No console logs captured."
            }
