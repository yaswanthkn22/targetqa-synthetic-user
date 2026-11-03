"""Orchestrator and CLI Runner: Executes synthetic user audits by range, problem numbers, or slugs."""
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

from .config import settings, ROOT_DIR
from .ai_brain import AIBrain
from .browser_actions import BrowserActions
from .simulator import ChallengeSimulator

console = Console()
CHALLENGES_FILE = ROOT_DIR / "playwright_challenges.json"

def load_catalog() -> list[dict]:
    """Loads challenges catalog with problem numbers and completion status."""
    if not CHALLENGES_FILE.exists():
        return []
    with open(CHALLENGES_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_catalog(catalog: list[dict]):
    """Persists updated completion status."""
    with open(CHALLENGES_FILE, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2)

def mark_completed(slug: str, passed: bool):
    """Marks challenge as completed if passed."""
    catalog = load_catalog()
    updated = False
    for item in catalog:
        if item.get("slug") == slug:
            if passed:
                item["completed"] = True
                updated = True
            break
    if updated:
        save_catalog(catalog)

def print_catalog_list(catalog: list[dict]):
    """Displays formatted table of all 85 challenges."""
    table = Table(title="TargetQA Playwright Curriculum (85 Questions)", show_header=True, header_style="bold magenta")
    table.add_column("#", justify="right", style="cyan")
    table.add_column("Title", style="white")
    table.add_column("Slug", style="dim")
    table.add_column("Module", style="green")
    table.add_column("Difficulty", justify="center")
    table.add_column("Status", justify="center")

    for item in catalog:
        status = "[bold green]COMPLETED[/bold green]" if item.get("completed") else "[yellow]TODO[/yellow]"
        table.add_row(
            str(item.get("problem_number")),
            item.get("title", ""),
            item.get("slug", ""),
            item.get("module", ""),
            item.get("difficulty", ""),
            status
        )
    console.print(table)

async def run_batch(challenges_to_run: list[dict], concurrency: int):
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    brain = AIBrain()
    simulator = ChallengeSimulator(brain)
    semaphore = asyncio.Semaphore(concurrency)

    console.print(f"[bold green]TargetQA Synthetic AI User Suite[/bold green]")
    console.print(f"Total Challenges Selected: [bold cyan]{len(challenges_to_run)}[/bold cyan]")
    console.print(f"Concurrency: [bold yellow]{concurrency}[/bold yellow] (Worker limit)")
    console.print(f"AI Model: [bold magenta]{settings.gemini_model}[/bold magenta]\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=settings.headless,
            channel=settings.browser_channel
        )

        # Authenticate once to generate auth.json
        context = await BrowserActions.ensure_authenticated_context(browser)

        async def worker(item: dict):
            slug = item["slug"]
            prob_num = item.get("problem_number", "?")
            title = item.get("title", slug)

            async with semaphore:
                console.print(f"\n[bold blue]━━━ Question #{prob_num}: {title} ━━━[/bold blue]")
                challenge_context = await browser.new_context(
                    storage_state=str(settings.auth_state_path) if settings.auth_state_path.exists() else None,
                    viewport={"width": 1440, "height": 900}
                )
                try:
                    result = await simulator.run(challenge_context, slug)
                    if result and result.get("passed"):
                        mark_completed(slug, True)
                    return result
                except Exception as err:
                    console.print(f"[red][ERROR][/red] Failed challenge #{prob_num} ({slug}): {err}")
                    return {"slug": slug, "problem_number": prob_num, "error": str(err), "passed": False}
                finally:
                    await challenge_context.close()

        tasks = [worker(item) for item in challenges_to_run]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        await context.close()
        await browser.close()

    # Format summary table
    table = Table(title="TargetQA Synthetic User Audit Summary", show_header=True, header_style="bold magenta")
    table.add_column("#", justify="right", style="cyan")
    table.add_column("Challenge Slug", style="white")
    table.add_column("Verdict", style="bold")
    table.add_column("Attempts", justify="right")
    table.add_column("Depth (1-5)", justify="right")
    table.add_column("Clarity (1-5)", justify="right")
    table.add_column("Sufficient?", justify="center")

    summary_records = []
    for r in results:
        if isinstance(r, Exception):
            table.add_row("-", "SYSTEM ERROR", f"[red]{r}[/red]", "-", "-", "-", "-")
            summary_records.append({"error": str(r)})
        elif r.get("error"):
            table.add_row(str(r.get("problem_number", "-")), r.get("slug", "-"), f"[red]ERROR[/red]", "-", "-", "-", "-")
            summary_records.append(r)
        else:
            status_style = "[green]PASSED[/green]" if r["passed"] else "[red]FAILED[/red]"
            fb = r.get("feedback") or {}
            table.add_row(
                str(r.get("problem_number", "-")),
                r["slug"],
                status_style,
                str(r.get("attempts", "-")),
                str(fb.get("question_depth_score", "-")),
                str(fb.get("task_clarity_score", "-")),
                "[green]YES[/green]" if fb.get("instructions_sufficient") else "[red]NO[/red]"
            )
            summary_records.append(r)

    console.print("\n")
    console.print(table)

    summary_file = settings.reports_dir / "summary.json"
    summary_file.write_text(json.dumps(summary_records, indent=2), encoding="utf-8")
    console.print(f"\n[green]Executive summary saved to: {summary_file}[/green]")

def resolve_challenges_to_run(args, catalog: list[dict]) -> list[dict]:
    """Filters catalog by range, numbers, or slugs."""
    if args.list:
        print_catalog_list(catalog)
        sys.exit(0)

    # 1. By exact numbers: --numbers 1,2,5 or -n 1,2,5
    if args.numbers:
        nums = set()
        for part in args.numbers.split(","):
            part = part.strip()
            if part.isdigit():
                nums.add(int(part))
        selected = [c for c in catalog if c.get("problem_number") in nums]
        return selected

    # 2. By range: --range 1-10 or -r 1-10
    if args.range:
        parts = args.range.split("-")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            start, end = int(parts[0]), int(parts[1])
            selected = [c for c in catalog if start <= c.get("problem_number", 0) <= end]
            return selected
        else:
            console.print("[red]Invalid range format. Use e.g. --range 1-10[/red]")
            sys.exit(1)

    # 3. By start and end: --start 1 --end 10
    if args.start is not None or args.end is not None:
        start = args.start if args.start is not None else 1
        end = args.end if args.end is not None else len(catalog)
        selected = [c for c in catalog if start <= c.get("problem_number", 0) <= end]
        return selected

    # 4. By single slug: --slug ...
    if args.slug:
        slug = args.slug.strip()
        matched = [c for c in catalog if c.get("slug") == slug]
        return matched if matched else [{"problem_number": "-", "title": slug, "slug": slug}]

    # 5. By multiple slugs: --slugs ...
    if args.slugs:
        slug_list = [s.strip() for s in args.slugs.split(",") if s.strip()]
        matched = []
        for s in slug_list:
            found = [c for c in catalog if c.get("slug") == s]
            if found:
                matched.extend(found)
            else:
                matched.append({"problem_number": "-", "title": s, "slug": s})
        return matched

    # 6. Default: run uncompleted questions or first 5
    if args.all:
        return catalog

    uncompleted = [c for c in catalog if not c.get("completed")]
    return uncompleted[:5]

def main():
    parser = argparse.ArgumentParser(description="TargetQA Synthetic User Runner")
    parser.add_argument("--list", "-l", action="store_true", help="List all 85 Playwright challenges and completion status")
    parser.add_argument("--range", "-r", type=str, help="Run questions by range, e.g. --range 1-10")
    parser.add_argument("--numbers", "-n", type=str, help="Run specific question numbers, e.g. --numbers 1,2,5")
    parser.add_argument("--start", type=int, help="Start problem number (e.g. 1)")
    parser.add_argument("--end", type=int, help="End problem number (e.g. 10)")
    parser.add_argument("--slug", type=str, help="Single challenge slug to audit")
    parser.add_argument("--slugs", type=str, help="Comma-separated challenge slugs")
    parser.add_argument("--all", "-a", action="store_true", help="Run all 85 challenges")
    parser.add_argument("--concurrency", "-c", type=int, default=1, help="Parallel worker count (default: 1 for one-by-one; pass 3 for 3 at once)")
    
    args = parser.parse_args()
    catalog = load_catalog()

    if not catalog:
        console.print("[red]No challenges found in playwright_challenges.json![/red]")
        sys.exit(1)

    challenges = resolve_challenges_to_run(args, catalog)

    if not challenges:
        console.print("[yellow]No matching challenges selected to run.[/yellow]")
        sys.exit(0)

    asyncio.run(run_batch(challenges, args.concurrency))

if __name__ == "__main__":
    main()
