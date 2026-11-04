# TargetQA Synthetic AI User Simulator & Curriculum Auditor

A production-grade, black-box automated testing agent that simulates a real QA engineer / candidate attempting practice challenges on [TargetQA](https://targetqa.com).

Supports full automated auditing for both **Playwright** and **Selenium** tracks using **Playwright** for browser automation and **Google Gemini** (`gemini-3.5-flash-lite`) for zero-knowledge reasoning, human-like iterative debugging, and candid pedagogical auditing.

---

## 🎯 Current Focus & Next Milestone: Selenium Track Audit (Action Required)

> [!IMPORTANT]
> **ATTENTION FOR COLLABORATORS & AI AGENTS:**
> - **Playwright Track Status:** Fully audited (85/85 challenges complete). See historical results and module breakdown below.
> - **CURRENT ACTIVE TASK:** The **Selenium Track** (`https://targetqa.com/selenium`) now **needs to be tested and audited end-to-end**.
> - **Catalog File:** [`selenium_challenges.json`](selenium_challenges.json) contains all **126 questions across 12 modules**.
> - **Execution Mode:** Default language is **Python** (`Selenium 4 + pytest`), with optional support for **Java** (`Selenium 4 + JUnit 5`) via `--lang java`.
> - **Concurrency Rule:** ALWAYS use **`--concurrency 1`** to avoid TargetQA's single-runner cloud container lock.
>
> ### 🚀 Quickstart Commands to Test Selenium:
> ```bash
> # 1. View the full 126-question Selenium curriculum and completion state:
> python -m src.runner --track selenium --list
> # Or using shorthand:
> python -m src.runner -s -l
>
> # 2. Audit the first batch of Selenium questions (1 to 10):
> python -m src.runner --track selenium --range 1-10 --concurrency 1
>
> # 3. Audit subsequent batches:
> python -m src.runner --track selenium --range 11-20 --concurrency 1
> python -m src.runner --track selenium --range 21-30 --concurrency 1
>
> # 4. Audit a specific question number (e.g. #13 "Find an element by ID"):
> python -m src.runner --track selenium --numbers 13 --concurrency 1
>
> # 5. Run with Java instead of Python:
> python -m src.runner --track selenium --lang java --numbers 1 --concurrency 1
> ```

---

## Supported Tracks & Catalogs

| Track | URL | Catalog File | Total Challenges | Default Language | Supported Languages |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Playwright** | `https://targetqa.com/playwright` | [`playwright_challenges.json`](playwright_challenges.json) | **85** | TypeScript | TypeScript, JavaScript, Python, Java, C# |
| **Selenium** | `https://targetqa.com/selenium` | [`selenium_challenges.json`](selenium_challenges.json) | **126** | Python | Python, Java, JavaScript, C# |

---

## Full Curriculum Audit Results (Playwright Track 1–85)

- **Track:** Playwright E2E Testing (`https://targetqa.com/playwright`)
- **Total Track Questions Audited:** **85 / 85 challenges (100% complete)**
- **Overall Track Pass Rate:** **46 / 85 passed (54.1%)**
- **Catalog State:** Live completion state tracked in [`playwright_challenges.json`](playwright_challenges.json)

### Module-by-Module Breakdown

| Module | Challenges Audited | Passed | Pass Rate | Key Pedagogical / Platform Takeaways |
| :--- | :---: | :---: | :---: | :--- |
| **Locators & auto-waiting** | 10 | 9 | **90.0%** | Exceptional. Teaches `getByRole`, `getByLabel`, `getByPlaceholder`, `getByTestId`, chaining, filtering, and `.nth()`. Minor strict mode issue on #9. |
| **Setup & first test** | 8 | 7 | **87.5%** | Strong foundational module. Only #7 failed due to missing `playwright.config.ts` editor for relative `baseURL`. |
| **Fixtures** | 6 | 5 | **83.3%** | Excellent. Custom fixtures (`test.extend`), worker state, and fixture overrides executed flawlessly. |
| **Assertions** | 9 | 7 | **77.8%** | Solid web-first assertions. #20 failed because the validator checks `document.title` while instructions ask for `#page-title`. |
| **Projects & configuration** | 6 | 4 | **66.7%** | Single-file editor makes multi-project and `process.env` configuration difficult in a sandboxed runner (#45, #48). |
| **Authentication & storage state** | 5 | 3 | **60.0%** | Authentication flows pass well. #58 failed due to Node.js `fs` file I/O restrictions in the Lambda sandbox. |
| **Debugging & traces** | 6 | 3 | **50.0%** | Reading traces (#62) and failure screenshots (#63) pass. Inspector (#65) cannot run in headless cloud runners. |
| **Visual & accessibility** | 6 | 3 | **50.0%** | Accessibility audits (ARIA, keyboard navigation) pass (100%). Visual snapshot tests (#68–#70) fail because single-file sandboxes lack baseline golden image storage. |
| **Components, parallel & CI** | 6 | 2 | **33.3%** | Component testing (#80, #81) passes. CI workflows (#82–#85) fail because there is no GitHub Actions YAML editor in the lab. |
| **Actions & inputs** | 10 | 3 | **30.0%** | Dropdowns, dialogs, and uploads suffer from DOM element ID mismatches (#27, #30, #34) and instant hover dismissals in headless environments (#31). |
| **Network & mocking** | 7 | 0 | **0.0%** | Critical platform barrier: Grader checks unannounced UI checkpoints (#50), and mock payload schemas crashed the client-side React app (#51). |
| **API testing with Playwright** | 6 | 0 | **0.0%** | Critical pedagogical mismatch: Prompts ask for backend HTTP API requests, but the automated grader strictly checks for the presence of TargetQA UI console elements (#base-url, #method-select). |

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

The runner CLI (`src.runner`) supports flexible targeting by track, ranges, problem numbers, slugs, or catalog listing.

### 1. View Curriculum Questions & Status
Display the catalog table with problem numbers, titles, modules, difficulties, and status:
```bash
# View Playwright track (85 questions)
python -m src.runner --list

# View Selenium track (126 questions)
python -m src.runner --track selenium --list
# Or using shortcut flag:
python -m src.runner -s -l
```

### 2. Run a Range of Questions
Audit a contiguous block of questions one-by-one:
```bash
# Playwright: Audit questions 1 through 10:
python -m src.runner --range 1-10 --concurrency 1

# Selenium: Audit questions 1 through 10:
python -m src.runner --track selenium --range 1-10 --concurrency 1

# Selenium: Audit questions 11 through 20:
python -m src.runner -s --range 11-20 --concurrency 1
```

### 3. Run Specific Problem Numbers
Audit specific questions by comma-separated numbers:
```bash
# Playwright questions #1 and #3:
python -m src.runner --numbers 1,3 --concurrency 1

# Selenium question #13 ("Find an element by ID"):
python -m src.runner --track selenium --numbers 13 --concurrency 1
```

### 4. Language Selection (Python, Java, TypeScript)
```bash
# Selenium in Python (default):
python -m src.runner --track selenium --numbers 1

# Selenium in Java:
python -m src.runner --track selenium --lang java --numbers 1
```

### 5. Run a Single Challenge by Slug
Audit an individual challenge by its URL slug:
```bash
# Playwright slug:
python -m src.runner --slug playwright-assert-element-text-content

# Selenium slug:
python -m src.runner --slug selenium-launch-chrome-and-open-a-url
```

---

## CLI Arguments Reference

| Argument | Flag | Type | Default | Description |
| :--- | :---: | :---: | :---: | :--- |
| `--track` | `-t` | `str` | `playwright` | Curriculum track to audit: `playwright` or `selenium`. |
| `--selenium` | `-s` | `flag` | `False` | Shortcut flag to audit the Selenium track. |
| `--playwright` | `-p` | `flag` | `True` | Shortcut flag to audit the Playwright track. |
| `--lang` | | `str` | *auto* | Language override (e.g. `python`, `java`, `typescript`). |
| `--range` | `-r` | `str` | `None` | Contiguous range of problem numbers (e.g., `--range 1-10`). |
| `--numbers` | `-n` | `str` | `None` | Comma-separated problem numbers (e.g., `--numbers 1,3,13`). |
| `--slug` | | `str` | `None` | Exact challenge slug to audit a single challenge. |
| `--start` | | `int` | `None` | Start problem number (used with `--end`). |
| `--end` | | `int` | `None` | End problem number (used with `--start`). |
| `--concurrency` | `-c` | `int` | `1` | Number of simultaneous browser workers (recommended: `1`). |
| `--list` | `-l` | `flag` | `False` | Display the curriculum catalog table and exit. |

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
  - Persistent login (auth.json)                                         - gemini-3.5-flash-lite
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
                                        ├── code_attempt_* (.py / .ts / .java)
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
GEMINI_MODEL=gemini-3.5-flash-lite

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
├── summary.json                                    # Aggregated batch results (latest run)
├── summary_playwright.json                         # Playwright track aggregate summary
├── summary_selenium.json                           # Selenium track aggregate summary
│
├── selenium-launch-chrome-and-open-a-url/          # Example PASSED challenge (resolved in 2 attempts)
│   ├── report.md                                   # Comprehensive audit report with ratings & review
│   ├── feedback_report.json                        # Structured rubric scores (depth, clarity, sufficiency)
│   ├── code_attempt_1.py                           # Python test code attempted on Attempt 1
│   ├── code_attempt_2.py                           # Python test code revised on Attempt 2
│   ├── 00_initial_workspace.png                    # Screen state before execution
│   ├── attempt1_result.png                         # Result state after Attempt 1
│   └── attempt2_result.png                         # Result state after Attempt 2
│
└── <failing-challenge-slug>/                       # Example FAILED challenge (failed after 3 attempts)
    ├── report.md                                   # Full audit report with Section 4 Deep Post-Mortem
    ├── feedback_report.json                        # Rubric ratings & critique
    ├── failure_diagnosis.json                      # In-depth post-mortem (user intent, root cause, platform bugs)
    ├── code_attempt_1.py                           # Attempt 1 code (.py / .ts / .java)
    ├── code_attempt_2.py                           # Attempt 2 code (.py / .ts / .java)
    ├── code_attempt_3.py                           # Attempt 3 code (.py / .ts / .java)
    ├── 00_initial_workspace.png                    # Initial screen
    ├── attempt1_result.png                         # Attempt 1 validation results
    ├── attempt2_result.png                         # Attempt 2 validation results
    └── attempt3_result.png                         # Attempt 3 validation results
```

> [!NOTE]
> `failure_diagnosis.json` is automatically generated for **both Selenium and Playwright** whenever a challenge fails across all 3 attempts. It captures:
> 1. `user_intent`: What the user understood from the instructions.
> 2. `attempt_analysis`: Chronological breakdown of what was tried in each attempt.
> 3. `root_cause`: The precise technical reason why validation failed.
> 4. `critique_of_problem`: Analysis of whether failure was due to ambiguous instructions, missing selector hints, or platform/grader bugs.

---

## Module / Topic Document Compiler (`compile_module_reports.py`)

To aggregate individual challenge JSONs, code attempts, feedback reports, and failure diagnoses into a **single consolidated document per module / topic**, run:

```bash
# Compile all modules for Playwright track (default):
python compile_module_reports.py

# Compile all modules for Selenium track:
python compile_module_reports.py --track selenium

# Compile all modules across both tracks:
python compile_module_reports.py --track all

# Compile a specific topic only:
python compile_module_reports.py --module "Setup & first test"
```

Outputs are saved in `reports/by_module/`:
- `<track>_<module_slug>.json`: Single document containing the module summary and list of problem dictionaries with embedded `feedback_report`, `failure_diagnosis`, and `code_attempts`.
- `<track>_<module_slug>.md`: Accompanying formatted Markdown document for rapid review.
