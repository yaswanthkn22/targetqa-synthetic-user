# TargetQA Synthetic AI User Simulator & Curriculum Auditor

A production-grade, black-box automated testing agent that simulates a real QA engineer / candidate attempting practice challenges on [TargetQA](https://targetqa.com).

The agent uses **Playwright** for browser automation and **Google Gemini** (`gemini-2.5-flash`) for realistic zero-knowledge reasoning, human-like iterative debugging, and candid UX auditing.

---

## Key Features

1. **Strict Black-Box User POV**:
   - Zero access to backend databases, seed files, or internal code.
   - Reads only what is rendered on screen (problem title, description, visible starter code, test URL).
2. **Human-like Retry Loop (Up to 3 Attempts)**:
   - **Attempt 1**: Solves the challenge strictly from the instructions and starter code visible on screen.
   - **Attempts 2 & 3 (On failure)**: Reads the failed checks and console error logs on screen. Simulates a human user asking *"What went wrong and how do I fix it given the instructions?"*, modifies the code, and re-submits.
3. **Deep Post-Mortem Diagnosis (If 3/3 Attempts Fail)**:
   - Evaluates:
     - What the user understood from the question.
     - What the user attempted across each try.
     - The root cause of the failure.
     - Whether the instructions are misleading, missing selector hints, or if there's a platform bug.
4. **Gemini Free-Tier Rate Limiting (15 RPM Safe)**:
   - Built-in async sliding-window rate limiter capped at **12 RPM**.
   - Automatic exponential backoff + jitter on HTTP 429 (`RESOURCE_EXHAUSTED`).
5. **Parallel Execution**:
   - Run up to 5 challenges concurrently using isolated Playwright browser contexts.
6. **Detailed Artifacts & Honest Feedback Reports**:
   - Saves `report.md`, `feedback_report.json`, `code_attempt_<N>.ts`, and screenshots for every step.

---

## Quickstart

### 1. Configure Credentials

Add your Gemini API Key in `.env`:

```env
GEMINI_API_KEY=AIzaSy...
GEMINI_MODEL=gemini-2.5-flash

TARGETQA_BASE_URL=https://targetqa.com
TARGETQA_EMAIL=vinepab463@hopefunder.com
TARGETQA_PASSWORD=Demo-CZg44aaUF4W2!7

CONCURRENCY=5
MAX_USER_ATTEMPTS=3
REQUESTS_PER_MINUTE_LIMIT=12
HEADLESS=true
BROWSER_CHANNEL=chrome
```

### 2. Activate Virtual Environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Run a Single Challenge

```powershell
python -m src.runner --slug playwright-write-your-first-end-to-end-test
```

### 4. Run Batch of 5 Challenges in Parallel

```powershell
python -m src.runner --concurrency 5
```

---

## Report Structure

Audit results are generated in `./reports/<challenge_slug>/`:

```text
reports/
└── playwright-write-your-first-end-to-end-test/
    ├── report.md                  # Comprehensive human-readable audit report
    ├── feedback_report.json       # Structured rubric scores (depth, clarity, missing info)
    ├── failure_diagnosis.json     # In-depth post-mortem (if failed after 3 tries)
    ├── code_attempt_1.ts          # Code written in Attempt 1
    ├── code_attempt_2.ts          # Code written in Attempt 2 (if needed)
    ├── code_attempt_3.ts          # Code written in Attempt 3 (if needed)
    ├── 00_initial_workspace.png   # Workspace as rendered before run
    ├── attempt1_stream_t5s.png    # Live stream snapshot during run
    └── attempt1_result.png        # Test results tab state on completion
```
