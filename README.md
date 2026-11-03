# TargetQA Synthetic AI User Simulator & Curriculum Auditor

A production-grade, black-box automated testing agent that simulates a real QA engineer / candidate attempting practice challenges on [TargetQA](https://targetqa.com).

The agent uses **Playwright** for browser automation and **Google Gemini** (`gemini-3.1-flash-lite`) for zero-knowledge reasoning, human-like iterative debugging, and candid pedagogical auditing.

---

## Current Curriculum Audit Progress

- **Track:** Playwright E2E Testing (`https://targetqa.com/playwright`)
- **Total Track Questions:** 85 challenges mapped in [`playwright_challenges.json`](playwright_challenges.json)
- **Current Audited Range:** Questions 1–20
- **Current Pass Rate:** **17 / 20 (85%)**
  - **Passed (17):** #1, #2, #3, #4, #5, #6, #8, #10, #11, #12, #13, #14, #15, #16, #17, #18, #19
  - **Failed Curriculum Issues (3):**
    - **#7 (`playwright-configure-the-base-url`):** The challenge requires `page.goto('/')`, but the single-file web editor does not allow configuring `playwright.config.ts`, making base URL relative routing fail.
    - **#9 (`playwright-target-elements-by-role`):** The instructions ask for `getByRole('button', { name: /checkout/i })`, but multiple DOM buttons share this name, triggering strict mode violations without selector disambiguation instructions.
    - **#20 (`playwright-assert-element-text-content`):** The task description instructs asserting `#page-title` and `#hero-banner`, but the backend validator requires `expect(page).toHaveTitle()` on the `#document` title, which was never mentioned in the task instructions.

---

## Important: Concurrency & The TargetQA Runner Lock

> [!WARNING]
> **Why `--concurrency 1` is strongly recommended for single accounts:**
> 1. **TargetQA Server-Side Single-Runner Lock:** TargetQA provisions an isolated AWS Lambda container for test execution and strictly enforces **only ONE active test execution per user account** at any given moment. If multiple concurrent workers click "Submit" simultaneously using the same credentials, TargetQA immediately rejects the secondary runs with:
>    ```text
>    Runtime Error: Another run is still in progress. Wait for it to finish.
>    ```
>    While our runner implements automatic backoff-and-retry logic on lock detection, running concurrent workers against a single account causes unnecessary runner contention and queue delays.
> 2. **Gemini Free-Tier Rate Limits (15 RPM Ceiling):** Each challenge triggers 2 to 5 Gemini API requests (Attempt 1 solve, debugging retries, failure diagnosis, and the comprehensive feedback report). With 3 parallel workers, the suite can fire 6 to 12 requests in under a minute, saturating the Gemini free tier (15 RPM cap) and inducing HTTP 429 rate limit delays.
>
> Running with **`--concurrency 1`** guarantees zero runner collisions, eliminates lock wait times, and stays safely within our 12 RPM sliding-window rate limiter. Concurrency > 1 is only recommended when pooling multiple distinct TargetQA user accounts.

---

## CLI Usage Guide

The runner CLI (`src.runner`) supports flexible targeting via ranges, problem numbers, slugs, or catalog listing.

### 1. View All 85 Curriculum Questions & Live Status
Display the full catalog with problem numbers, titles, module names, difficulties, and completed status:
```bash
python -m src.runner --list
```

### 2. Run a Range of Questions (Recommended)
Audit a contiguous block of questions one-by-one:
```bash
# Audit questions 21 through 30 sequentially:
python -m src.runner --range 21-30 --concurrency 1

# Audit questions 1 through 10:
python -m src.runner --range 1-10 --concurrency 1
```

### 3. Run Specific Problem Numbers
Audit specific questions by comma-separated numbers:
```bash
python -m src.runner --numbers 11,17,20 --concurrency 1
```

### 4. Run a Single Challenge by Slug
Audit an individual challenge by its URL slug:
```bash
python -m src.runner --slug playwright-assert-element-text-content
```

### 5. Run from Start to End
Specify start and end problem numbers:
```bash
python -m src.runner --start 21 --end 35 --concurrency 1
```

---

## CLI Arguments Reference

| Argument | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `--range` | `str` | `None` | Contiguous range of problem numbers (e.g., `--range 21-30`). |
| `--numbers` | `str` | `None` | Comma-separated list of problem numbers (e.g., `--numbers 1,3,7`). |
| `--slug` | `str` | `None` | Exact challenge slug to audit a single challenge. |
| `--start` | `int` | `None` | Start problem number (used with `--end`). |
| `--end` | `int` | `None` | End problem number (used with `--start`). |
| `--concurrency` | `int` | `1` | Number of simultaneous browser workers (recommended: `1`). |
| `--list` | `flag` | `False` | Display the 85-question curriculum catalog table and exit. |

---

## Architecture & How It Works

```
                                      ┌────────────────────────────────┐
                                      │   playwright_challenges.json   │
                                      │  (85 questions catalog state)  │
                                      └──────────────┬─────────────────┘
                                                     │
                                             [src/runner.py]
                                                     │
                                            [src/simulator.py]
                                                     │
                   ┌─────────────────────────────────┴─────────────────────────────────┐
                   ▼                                                                   ▼
       [src/browser_actions.py]                                                 [src/ai_brain.py]
  - Persistent login (auth.json)                                         - gemini-3.1-flash-lite
  - Pure screen DOM extraction                                           - Zero-knowledge solver (Att. 1)
  - Monaco editor lazy-mount injection                                    - Human debugging loop (Att. 2 & 3)
  - Run/Submit live-stream monitoring                                     - Deep failure post-mortem
  - Status banner & validation parsing                                    - Principal QA feedback audit
                   │                                                                   │
                   └─────────────────────────────────┬─────────────────────────────────┘
                                                     ▼
                                        [reports/<challenge_slug>/]
                                        ├── report.md
                                        ├── feedback_report.json
                                        ├── failure_diagnosis.json (if failed)
                                        ├── code_attempt_*.ts
                                        └── *.png (screenshots)
```

### 1. Monaco Editor Lazy-Mount Handling
TargetQA initially renders a lightweight `<textarea>` for fast loading. When clicked or focused, it lazily mounts `@monaco-editor/react`. `BrowserActions.write_code_to_editor()` focuses the editor area, waits for Monaco to mount, updates code via `window.monaco.editor.getEditors()[0].setValue(newCode)` (which triggers React state handlers), and verifies code synchronization.

### 2. Live Stream & Validation Engine
The simulator clicks **Submit**, streams the execution live, captures screenshots at timed intervals, and checks for completion when the `Stop` button disappears. It parses:
- Status banner: `[role='status']` (`Run passed`, `Wrong Answer`, `Runtime Error`).
- Validation rules list: parses individual check chips with detailed pass/fail messages and targets.
- Concurrency locks: detects `"Another run is still in progress"` and executes automated retry backoff.

### 3. Pedagogy Feedback Report
Every completed challenge generates a candid report graded by an AI acting as a **Principal QA Architect**:
- **Question Depth (1-5):** Is it a trivial syntax drill or a production-realistic E2E scenario?
- **Task Clarity (1-5):** Are steps and selectors unambiguous?
- **Alignment:** Identifies contradictions between "Your task" and "Acceptance criteria".
- **Actionable Improvements:** Concrete Markdown snippets to add to the challenge description.

---

## Configuration (`.env`)

```env
# Gemini API Key (https://aistudio.google.com)
GEMINI_API_KEY=AIzaSy...
GEMINI_MODEL=gemini-3.1-flash-lite

# TargetQA Credentials
TARGETQA_BASE_URL=https://targetqa.com
TARGETQA_EMAIL=vinepab463@hopefunder.com
TARGETQA_PASSWORD=Demo-CZg44aaUF4W2!7

# Runner Tuning
CONCURRENCY=1
MAX_USER_ATTEMPTS=3
REQUESTS_PER_MINUTE_LIMIT=12
HEADLESS=true
BROWSER_CHANNEL=chrome
```

---

## Generated Report Structure

Audit results are saved in `reports/<challenge_slug>/`:

```text
reports/
├── summary.json                                    # Aggregated batch results
└── playwright-assert-element-text-content/
    ├── report.md                                   # Comprehensive human-readable audit report
    ├── feedback_report.json                        # Structured rubric scores & critique
    ├── failure_diagnosis.json                      # In-depth post-mortem (generated on 3/3 failure)
    ├── code_attempt_1.ts                           # Code written on Attempt 1
    ├── code_attempt_2.ts                           # Code written on Attempt 2
    ├── code_attempt_3.ts                           # Code written on Attempt 3
    ├── 00_initial_workspace.png                    # Screen state before execution
    ├── attempt1_result.png                         # Result state after Attempt 1
    ├── attempt2_result.png                         # Result state after Attempt 2
    └── attempt3_result.png                         # Result state after Attempt 3
```
