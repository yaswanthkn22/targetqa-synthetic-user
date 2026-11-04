"""Gemini AI Brain: Solves challenges, retries on failure, and writes honest audits."""
from __future__ import annotations
import re
from typing import List, Optional
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type

from .config import settings
from .rate_limiter import gemini_rate_limiter

class FeedbackReport(BaseModel):
    question_depth_score: int = Field(description="1-5 rating of technical depth and realism")
    task_clarity_score: int = Field(description="1-5 rating of how clear the description and steps are")
    instructions_sufficient: bool = Field(description="Are instructions sufficient to write code without external guessing?")
    missing_information: List[str] = Field(description="Specific missing selectors, URLs, edge cases, or details that should have been in the instructions")
    recommended_additions: List[str] = Field(description="Actionable additions to make instructions bulletproof for a learner")
    acceptance_criteria_understandable: bool = Field(description="Are acceptance criteria clear and verifiable?")
    acceptance_criteria_critique: str = Field(description="Honest review of the acceptance criteria")
    honest_overall_review: str = Field(description="2-3 paragraphs of candid, constructive feedback from the user perspective")

class RetrySolution(BaseModel):
    user_thought_process: str = Field(description="What the user thinks went wrong based on screen error output and instructions")
    code: str = Field(description="Revised, complete runnable test code matching the framework and language")

class FailureDiagnosis(BaseModel):
    user_intent: str = Field(description="What the user originally understood from the question instructions")
    attempt_analysis: List[str] = Field(description="Summary of what was tried in each of the attempts")
    root_cause: str = Field(description="Why the validation failed despite attempts")
    critique_of_problem: str = Field(description="Is this caused by ambiguous instructions, missing selector hints, or platform mismatch?")

class AIBrain:
    def __init__(self):
        self.client = genai.Client(api_key=settings.gemini_api_key) if settings.gemini_api_key else None
        self.model = settings.gemini_model

    def _strip_markdown_code(self, raw: str) -> str:
        raw = raw.strip()
        match = re.search(r"```(?:typescript|javascript|python|java|csharp|cs|ts|js|py)?\s*([\s\S]*?)```", raw)
        return match.group(1).strip() if match else raw

    @retry(wait=wait_exponential(multiplier=2, min=4, max=30), stop=stop_after_attempt(5))
    async def solve_from_screen(self, title: str, instructions: str, starter_code: str, test_url: str) -> str:
        """Solves challenge strictly using instructions and starter code visible on screen."""
        await gemini_rate_limiter.acquire()
        
        prompt = f"""
You are a QA automation engineer solving a practice challenge on TargetQA.
RULES:
1. You have ZERO external knowledge of this challenge beyond what is written below.
2. Read the instructions, objective, and acceptance criteria carefully.
3. Write clean, complete, executable test code matching the exact framework and language of the starter code rendered on screen:
   - If starter code is Python (e.g. pytest + Selenium / Playwright), write complete Python test code.
   - If starter code is Java (e.g. JUnit 5 + Selenium / Playwright), write complete Java test code.
   - If starter code is TypeScript / JavaScript (e.g. @playwright/test), write complete TypeScript / JavaScript test code.
4. CRITICAL: You do NOT run bash/terminal/CLI commands (e.g. never output 'npx playwright test ...' or 'pytest ...'). You only edit the online code editor in the browser. Output the complete test code specification ready to run.
5. Output ONLY the code block without markdown chatter.

Challenge Title: {title}
Detected Target URL: {test_url}

Instructions & Acceptance Criteria:
{instructions}

Starter Code rendered on screen:
{starter_code}
"""
        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1)
        )
        return self._strip_markdown_code(response.text)

    @retry(wait=wait_exponential(multiplier=2, min=4, max=30), stop=stop_after_attempt(5))
    async def debug_and_retry(
        self,
        instructions: str,
        attempt_number: int,
        previous_code: str,
        failed_checks: list[str],
        error_logs: str
    ) -> RetrySolution:
        """Simulates human user inspecting failure output on screen and attempting a fix."""
        await gemini_rate_limiter.acquire()

        prompt = f"""
You are a QA automation learner attempting a problem on TargetQA.
Your previous submission (Attempt {attempt_number - 1}) FAILED.

Instructions on screen:
{instructions}

Previous Code Attempted:
{previous_code}

Errors & Failed Checks on screen:
Failed Checks: {failed_checks}
Console / Runner Logs:
{error_logs}

As a human user who only has the instructions and this error message on screen:
1. Explain what you think went wrong and how you plan to fix it.
2. Provide the complete revised test code to paste into the editor (matching the starter code's language and framework; do NOT output CLI commands, only runnable test code).
"""
        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=RetrySolution,
                temperature=0.2
            )
        )
        data = RetrySolution.model_validate_json(response.text)
        data.code = self._strip_markdown_code(data.code)
        return data

    @retry(wait=wait_exponential(multiplier=2, min=4, max=30), stop=stop_after_attempt(5))
    async def diagnose_final_failure(self, instructions: str, history: list[dict]) -> FailureDiagnosis:
        """Deep post-mortem when all 3 attempts fail."""
        await gemini_rate_limiter.acquire()

        history_text = "\n\n".join([
            f"--- Attempt {h['attempt']} ---\nCode:\n{h['code']}\nVerdict: {h['verdict']}\nFailed Checks: {h['failed_checks']}\nLogs: {h['logs']}"
            for h in history
        ])

        prompt = f"""
A learner attempted this challenge 3 times and still could not pass.
Perform a critical diagnosis from the user perspective:

Question Instructions:
{instructions}

History of 3 Attempts:
{history_text}

Analyze honestly:
1. What did the user understand from the question?
2. What did the user attempt across all 3 tries?
3. What is the fundamental root cause of the failure?
4. Is this due to insufficient instructions, misleading selectors, unclear acceptance criteria, or an app bug?
"""
        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=FailureDiagnosis,
                temperature=0.2
            )
        )
        return FailureDiagnosis.model_validate_json(response.text)

    @retry(wait=wait_exponential(multiplier=2, min=4, max=30), stop=stop_after_attempt(5))
    async def generate_user_feedback_report(
        self,
        title: str,
        instructions: str,
        passed: bool,
        attempts_count: int,
        history: list[dict]
    ) -> FeedbackReport:
        """Generates an honest, extensive curriculum & UX review from the user perspective."""
        await gemini_rate_limiter.acquire()

        prompt = f"""
You are a Principal QA Architect and Lead Curriculum Reviewer auditing this automated challenge strictly from the perspective of a real candidate attempting it for the first time.

Challenge Title: {title}
Final Status: {'PASSED' if passed else 'FAILED'} (Completed in {attempts_count} attempt(s))

Instructions & Requirements visible to candidate on screen:
{instructions}

Candidate Attempt History & Outcome:
Final Code Submitted:
{history[-1]['code'] if history else 'None'}

Failed Checks (if any):
{history[-1].get('failed_checks', []) if history else []}

Passed Checks:
{history[-1].get('passed_checks', []) if history else []}

Runner Logs & Diagnostics:
{history[-1].get('logs', '') if history else ''}

Conduct a rigorous, highly specific, and deeply critical audit across the following dimensions:

1. QUESTION DEPTH & REAL-WORLD REALISM (1-5):
   - Is this a trivial "hello world" toy exercise (1-2) or a realistic, production-relevant E2E QA scenario (3-5)?
   - Does it teach proper automation principles (resilience, web-first assertions, auto-waiting, accessibility locators) or does it encourage fragile anti-patterns (e.g., hardcoded sleeps, arbitrary CSS classes, over-reliance on CSS IDs)?

2. TASK INSTRUCTIONS VS ACCEPTANCE CRITERIA ALIGNMENT:
   - Perform an exact line-by-line cross-check between the numbered "Your task" steps and the "Acceptance criteria".
   - Are there hidden expectations (e.g., the acceptance criteria or hidden validator expecting a secondary assertion, specific URL transition, or click that was omitted from the task steps)?
   - Identify any contradictory instructions (e.g., task says use getByPlaceholder, but criteria specifies #search-input).

3. INSTRUCTION SUFFICIENCY & ZERO-SHOT CLARITY:
   - Could a candidate write working, passing automation code strictly by reading the description tab without inspecting the HTML source in DevTools or guessing?
   - What exact information was missing? (e.g., exact text casing, whitespace, whether regex or exact matching is expected, child vs parent selector scope).

4. ACTIONABLE IMPROVEMENTS FOR CURRICULUM AUTHORS:
   - Provide concrete, copy-pasteable Markdown snippets that the platform authors should add directly into the challenge description.
   - Quote the exact ambiguous phrases in the problem and provide the improved wording.

5. ERROR FEEDBACK & DIAGNOSTIC QUALITY:
   - Evaluate the feedback given by the runner upon failure. Did it point to the exact failed line or condition, or was it an opaque "Checks did not pass" / "Wrong Answer"?
   - How would a junior engineer react to this feedback?

Be candid, unvarnished, specific, and pedagogical.
"""
        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=FeedbackReport,
                temperature=0.2
            )
        )
        return FeedbackReport.model_validate_json(response.text)
