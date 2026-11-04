"""Single Challenge Simulation Worker (Attempt 1-3 Loop + Feedback & Diagnosis)."""
from __future__ import annotations
import json
from pathlib import Path
from playwright.async_api import BrowserContext
from rich.console import Console

from .config import settings
from .ai_brain import AIBrain
from .browser_actions import BrowserActions

console = Console()

class ChallengeSimulator:
    def __init__(self, brain: AIBrain):
        self.brain = brain

    async def run(self, context: BrowserContext, slug: str, language: str | None = None) -> dict:
        """Executes full synthetic user journey for a challenge with up to 3 retries."""
        challenge_dir = settings.reports_dir / slug
        challenge_dir.mkdir(parents=True, exist_ok=True)

        page = await context.new_page()
        attempts_history = []
        is_solved = False

        try:
            console.print(f"[bold cyan][Worker][/bold cyan] Starting challenge: [underline]{slug}[/underline]")
            
            # Step 1: Read challenge from screen
            screen_data = await BrowserActions.read_challenge_screen(page, slug, language=language)
            title = screen_data.get("title", slug)
            instructions = screen_data.get("instructions", "")
            starter_code = screen_data.get("starter_code", "")
            test_url = screen_data.get("test_url", "")

            await page.screenshot(path=str(challenge_dir / "00_initial_workspace.png"))
            console.print(f"[cyan][Worker][/cyan] '{title}' loaded. Visible instructions extracted.")

            # Step 2: Attempt loop (1 to MAX_USER_ATTEMPTS)
            for attempt in range(1, settings.max_user_attempts + 1):
                console.print(f"\n[magenta][Attempt {attempt}/{settings.max_user_attempts}][/magenta] Solving from user perspective...")

                thought_process = ""
                if attempt == 1:
                    code = await self.brain.solve_from_screen(title, instructions, starter_code, test_url)
                else:
                    last_attempt = attempts_history[-1]
                    retry_data = await self.brain.debug_and_retry(
                        instructions=instructions,
                        attempt_number=attempt,
                        previous_code=last_attempt["code"],
                        failed_checks=last_attempt["failed_checks"],
                        error_logs=last_attempt["logs"]
                    )
                    code = retry_data.code
                    thought_process = retry_data.user_thought_process
                    console.print(f"[yellow][User Thought][/yellow] {thought_process}")

                # Save code file for this attempt
                ext = ".py" if ("def " in code or "import pytest" in code) else (".java" if ("class " in code and ("@Test" in code or "public void" in code)) else ".ts")
                (challenge_dir / f"code_attempt_{attempt}{ext}").write_text(code, encoding="utf-8")

                # Inject code and submit
                await BrowserActions.write_code_to_editor(page, code)
                result = await BrowserActions.submit_and_wait_for_results(page, challenge_dir, attempt)

                attempt_record = {
                    "attempt": attempt,
                    "code": code,
                    "thought_process": thought_process,
                    "verdict": result["verdict"],
                    "passed": result["passed"],
                    "failed_checks": result["failed_checks"],
                    "passed_checks": result["passed_checks"],
                    "logs": result["logs"]
                }
                attempts_history.append(attempt_record)

                if result["passed"]:
                    console.print(f"[bold green][PASS] PASSED on Attempt {attempt}![/bold green]")
                    is_solved = True
                    break
                else:
                    sanitized_failed = [c.encode('ascii', 'replace').decode('ascii') for c in result.get('failed_checks', [])]
                    console.print(f"[red][FAIL] Attempt {attempt} FAILED.[/red] Failed checks: {sanitized_failed}")

            # Step 3: Diagnosis if still failing after max attempts
            diagnosis = None
            if not is_solved:
                console.print("\n[bold red][Diagnosis][/bold red] Challenge failed after 3 attempts. Formulating deep user post-mortem...")
                diagnosis = await self.brain.diagnose_final_failure(instructions, attempts_history)
                (challenge_dir / "failure_diagnosis.json").write_text(diagnosis.model_dump_json(indent=2), encoding="utf-8")

            # Step 4: Generate honest user-perspective feedback report
            console.print("\n[blue][Report][/blue] Generating honest user-perspective feedback report...")
            feedback = await self.brain.generate_user_feedback_report(
                title=title,
                instructions=instructions,
                passed=is_solved,
                attempts_count=len(attempts_history),
                history=attempts_history
            )
            (challenge_dir / "feedback_report.json").write_text(feedback.model_dump_json(indent=2), encoding="utf-8")

            # Format comprehensive Markdown report
            md_content = self._render_markdown_report(
                slug=slug,
                title=title,
                is_solved=is_solved,
                attempts_history=attempts_history,
                feedback=feedback,
                diagnosis=diagnosis
            )
            (challenge_dir / "report.md").write_text(md_content, encoding="utf-8")

            console.print(f"[bold green][COMPLETE] Audit finished for {slug}. Report saved to: {challenge_dir / 'report.md'}[/bold green]")
            return {
                "slug": slug,
                "title": title,
                "passed": is_solved,
                "attempts": len(attempts_history),
                "feedback": feedback.model_dump(),
                "diagnosis": diagnosis.model_dump() if diagnosis else None
            }

        finally:
            await page.close()

    def _render_markdown_report(self, slug: str, title: str, is_solved: bool, attempts_history: list[dict], feedback, diagnosis) -> str:
        md = f"""# TargetQA Challenge Audit Report: {title}

- **Challenge Slug:** `{slug}`
- **Overall Verdict:** **{'PASSED' if is_solved else 'FAILED'}** (Resolved in {len(attempts_history)} attempts)
- **User Perspective Mode:** Synthetic QA User with Iterative Debugging (Max 3 attempts)

---

## 1. User Experience & Curriculum Ratings

| Rubric Metric | Score (1-5) | Assessment |
| :--- | :---: | :--- |
| **Question Depth** | {feedback.question_depth_score} / 5 | Technical depth and realism of the problem. |
| **Task Clarity** | {feedback.task_clarity_score} / 5 | Clarity of requirements, steps, and target elements. |
| **Instructions Sufficiency** | {'YES' if feedback.instructions_sufficient else 'NO (Insufficient)'} | Could a candidate solve it without guessing? |
| **Acceptance Criteria Clarity** | {'YES' if feedback.acceptance_criteria_understandable else 'NO (Ambiguous)'} | Transparency of validation checks. |

---

## 2. Candid User Feedback

### General Review
{feedback.honest_overall_review}

### Missing Information in Instructions
{chr(10).join([f"- {m}" for m in feedback.missing_information]) if feedback.missing_information else "None. Instructions were complete."}

### Recommended Additions to Instructions
{chr(10).join([f"- {r}" for r in feedback.recommended_additions]) if feedback.recommended_additions else "Instructions are sufficient as is."}

### Acceptance Criteria Critique
{feedback.acceptance_criteria_critique}

---

## 3. Attempts Timeline
"""
        for att in attempts_history:
            code_text = att['code']
            code_lang = "python" if ("def " in code_text or "import pytest" in code_text) else ("java" if ("class " in code_text and ("@Test" in code_text or "public void" in code_text)) else "typescript")
            md += f"""
### Attempt {att['attempt']} - Verdict: **{att['verdict']}**
{f"**Learner's Thought Process:** {att['thought_process']}" if att['thought_process'] else ""}

- **Failed Checks:** {att['failed_checks']}
- **Passed Checks:** {att['passed_checks']}

```{code_lang}
{code_text}
```
"""

        if diagnosis:
            md += f"""
---

## 4. Deep Post-Mortem (3/3 Attempts Failed)

- **What the user thought based on instructions:**  
  {diagnosis.user_intent}

- **Summary of 3 attempts:**  
  {chr(10).join([f"  - {a}" for a in diagnosis.attempt_analysis])}

- **Root Cause of Failure:**  
  {diagnosis.root_cause}

- **Critique of Problem / Platform:**  
  {diagnosis.critique_of_problem}
"""

        return md
