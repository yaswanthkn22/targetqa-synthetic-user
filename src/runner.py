"""Orchestrator and CLI Runner: Executes synthetic user audits concurrently."""
from __future__ import annotations
import sys

# Ensure UTF-8 output on Windows consoles
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

import argparse
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright
from rich.console import Console
from rich.table import Table

from .config import settings
from .ai_brain import AIBrain
from .browser_actions import BrowserActions
from .simulator import ChallengeSimulator

console = Console()

DEFAULT_PLAYWRIGHT_CHALLENGES = [
    "playwright-write-your-first-end-to-end-test",
    "playwright-install-playwright-and-run-the-example",
    "playwright-understand-the-test-and-expect-api",
    "playwright-use-the-test-generator-codegen",
    "playwright-run-tests-headed-and-in-ui-mode"
]

async def run_batch(slugs: list[str], concurrency: int):
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    brain = AIBrain()
    simulator = ChallengeSimulator(brain)
    semaphore = asyncio.Semaphore(concurrency)

    console.print(f"[bold green]Starting TargetQA Synthetic User Suite[/bold green]")
    console.print(f"Challenges ({len(slugs)}): {', '.join(slugs)}")
    console.print(f"Concurrency: {concurrency} | Model: {settings.gemini_model}\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=settings.headless,
            channel=settings.browser_channel
        )

        # Authenticate once to generate auth.json
        context = await BrowserActions.ensure_authenticated_context(browser)

        async def worker(slug: str):
            async with semaphore:
                # Create isolated browser context for each challenge
                challenge_context = await browser.new_context(
                    storage_state=str(settings.auth_state_path) if settings.auth_state_path.exists() else None,
                    viewport={"width": 1440, "height": 900}
                )
                try:
                    return await simulator.run(challenge_context, slug)
                finally:
                    await challenge_context.close()

        tasks = [worker(slug) for slug in slugs]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        await context.close()
        await browser.close()

    # Format summary table
    table = Table(title="TargetQA Synthetic User Audit Summary", show_header=True, header_style="bold magenta")
    table.add_column("Challenge Slug", style="cyan")
    table.add_column("Verdict", style="bold")
    table.add_column("Attempts", justify="right")
    table.add_column("Depth (1-5)", justify="right")
    table.add_column("Clarity (1-5)", justify="right")
    table.add_column("Sufficient?", justify="center")

    summary_records = []
    for r in results:
        if isinstance(r, Exception):
            table.add_row("ERROR", f"[red]{r}[/red]", "-", "-", "-", "-")
            summary_records.append({"error": str(r)})
        else:
            status_style = "[green]PASSED[/green]" if r["passed"] else "[red]FAILED[/red]"
            fb = r["feedback"]
            table.add_row(
                r["slug"],
                status_style,
                str(r["attempts"]),
                str(fb.get("question_depth_score", "-")),
                str(fb.get("task_clarity_score", "-")),
                "✓" if fb.get("instructions_sufficient") else "✗"
            )
            summary_records.append(r)

    console.print("\n")
    console.print(table)

    summary_file = settings.reports_dir / "summary.json"
    summary_file.write_text(json.dumps(summary_records, indent=2), encoding="utf-8")
    console.print(f"\n[green]Executive summary saved to: {summary_file}[/green]")

def main():
    parser = argparse.ArgumentParser(description="TargetQA Synthetic User Runner")
    parser.add_argument("--slug", type=str, help="Single challenge slug to audit")
    parser.add_argument("--slugs", type=str, help="Comma-separated list of challenge slugs")
    parser.add_argument("--concurrency", type=int, default=settings.concurrency, help="Parallel worker count (default: 5)")
    args = parser.parse_args()

    if args.slug:
        slugs = [args.slug.strip()]
    elif args.slugs:
        slugs = [s.strip() for s in args.slugs.split(",") if s.strip()]
    else:
        slugs = DEFAULT_PLAYWRIGHT_CHALLENGES

    asyncio.run(run_batch(slugs, args.concurrency))

if __name__ == "__main__":
    main()
