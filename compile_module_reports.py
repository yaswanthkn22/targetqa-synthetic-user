"""Compile Module / Topic Documents: Aggregates challenge reports, feedback, diagnoses, and code attempts by module."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
REPORTS_DIR = ROOT_DIR / "reports"
OUTPUT_DIR = REPORTS_DIR / "by_module"

def slugify(text: str) -> str:
    """Creates filesystem-safe snake_case or kebab-case slug."""
    text = text.lower()
    text = re.sub(r"[&/\\#,+()$~%.'\":*?<>{}]", " ", text)
    tokens = text.split()
    return "_".join(tokens)

def load_challenge_data(item: dict, reports_dir: Path) -> dict[str, Any]:
    """Loads all attempt code, feedback report, and failure diagnosis for a single challenge."""
    slug = item.get("slug", "")
    challenge_dir = reports_dir / slug

    problem_dict = {
        "problem_number": item.get("problem_number"),
        "title": item.get("title", ""),
        "slug": slug,
        "module": item.get("module", ""),
        "difficulty": item.get("difficulty", ""),
        "points": item.get("points", 0),
        "completed": item.get("completed", False),
        "verdict": "UNAUDITED",
        "attempts_count": 0,
        "code_attempts": {},
        "feedback_report": None,
        "failure_diagnosis": None,
    }

    if not challenge_dir.exists():
        return problem_dict

    # 1. Load feedback_report.json
    fb_file = challenge_dir / "feedback_report.json"
    if fb_file.exists():
        try:
            with open(fb_file, "r", encoding="utf-8") as f:
                problem_dict["feedback_report"] = json.load(f)
        except Exception as e:
            problem_dict["feedback_report"] = {"error": f"Failed to parse feedback_report.json: {e}"}

    # 2. Load failure_diagnosis.json (if failed)
    diag_file = challenge_dir / "failure_diagnosis.json"
    if diag_file.exists():
        try:
            with open(diag_file, "r", encoding="utf-8") as f:
                problem_dict["failure_diagnosis"] = json.load(f)
        except Exception as e:
            problem_dict["failure_diagnosis"] = {"error": f"Failed to parse failure_diagnosis.json: {e}"}

    # 3. Load all code attempts (code_attempt_1.ts, code_attempt_2.py, etc.)
    code_files = list(challenge_dir.glob("code_attempt_*.*"))
    # Extract integer attempt number for proper sorting
    def get_attempt_num(p: Path) -> int:
        match = re.search(r"code_attempt_(\d+)", p.name)
        return int(match.group(1)) if match else 999

    code_files.sort(key=get_attempt_num)
    
    for cf in code_files:
        if cf.suffix in (".png", ".json", ".md"):
            continue
        att_num = get_attempt_num(cf)
        try:
            code_text = cf.read_text(encoding="utf-8")
            problem_dict["code_attempts"][f"attempt_{att_num}"] = {
                "filename": cf.name,
                "language": "python" if cf.suffix == ".py" else ("java" if cf.suffix == ".java" else "typescript"),
                "code": code_text
            }
        except Exception as e:
            problem_dict["code_attempts"][f"attempt_{att_num}"] = {"error": str(e)}

    problem_dict["attempts_count"] = len(problem_dict["code_attempts"])

    # 4. Determine verdict
    rep_file = challenge_dir / "report.md"
    if rep_file.exists():
        rep_text = rep_file.read_text(encoding="utf-8")
        if "**PASSED**" in rep_text:
            problem_dict["verdict"] = "PASSED"
        elif "**FAILED**" in rep_text:
            problem_dict["verdict"] = "FAILED"
        else:
            problem_dict["verdict"] = "AUDITED"
    elif problem_dict["completed"]:
        problem_dict["verdict"] = "PASSED"
    elif problem_dict["failure_diagnosis"]:
        problem_dict["verdict"] = "FAILED"

    return problem_dict

def generate_markdown_summary(module_doc: dict[str, Any]) -> str:
    """Creates a human-readable Markdown summary for the module."""
    m_name = module_doc["module"]
    track = module_doc["track"]
    summary = module_doc["summary"]
    problems = module_doc["problems"]

    md = f"""# TargetQA Module Audit Document: {m_name}

- **Track:** {track.capitalize()}
- **Total Problems:** {summary['total_problems']}
- **Audited:** {summary['audited']} ({summary['passed']} Passed, {summary['failed']} Failed)
- **Pass Rate:** {summary['pass_rate']}
- **Average Depth Rating:** {summary.get('avg_depth_score', 'N/A')} / 5
- **Average Clarity Rating:** {summary.get('avg_clarity_score', 'N/A')} / 5

---

## Module Problems Table

| # | Title | Difficulty | Verdict | Attempts | Depth | Clarity | Sufficient? |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: |
"""
    for p in problems:
        fb = p.get("feedback_report") or {}
        depth = fb.get("question_depth_score", "-")
        clarity = fb.get("task_clarity_score", "-")
        suff = "YES" if fb.get("instructions_sufficient") else ("NO" if fb.get("instructions_sufficient") is False else "-")
        verdict = p["verdict"]
        v_badge = f"**{verdict}**" if verdict in ("PASSED", "FAILED") else verdict
        md += f"| {p['problem_number']} | [{p['title']}](#problem-{p['problem_number']}-{p['slug']}) | {p['difficulty']} | {v_badge} | {p['attempts_count']} | {depth} | {clarity} | {suff} |\n"

    md += "\n---\n\n## Detailed Problem Breakdowns\n\n"

    for p in problems:
        md += f"<a id=\"problem-{p['problem_number']}-{p['slug']}\"></a>\n\n"
        md += f"### Question #{p['problem_number']}: {p['title']}\n\n"
        md += f"- **Slug:** `{p['slug']}`\n"
        md += f"- **Difficulty:** {p['difficulty']} ({p['points']} pts)\n"
        md += f"- **Verdict:** **{p['verdict']}** ({p['attempts_count']} attempts)\n\n"

        # Feedback
        fb = p.get("feedback_report")
        if fb:
            md += "#### Feedback & Critique\n\n"
            md += f"- **Question Depth:** {fb.get('question_depth_score')} / 5\n"
            md += f"- **Task Clarity:** {fb.get('task_clarity_score')} / 5\n"
            md += f"- **Instructions Sufficient:** {'YES' if fb.get('instructions_sufficient') else 'NO'}\n"
            md += f"- **Review:** {fb.get('honest_overall_review', '')}\n\n"
            if fb.get("missing_information"):
                md += "- **Missing Information:**\n" + "\n".join([f"  - {m}" for m in fb["missing_information"]]) + "\n\n"
            if fb.get("recommended_additions"):
                md += "- **Recommended Additions:**\n" + "\n".join([f"  - {r}" for r in fb["recommended_additions"]]) + "\n\n"

        # Failure diagnosis if present
        diag = p.get("failure_diagnosis")
        if diag:
            md += "#### Failure Diagnosis (Post-Mortem)\n\n"
            md += f"- **User Intent:** {diag.get('user_intent', '')}\n"
            md += f"- **Root Cause:** {diag.get('root_cause', '')}\n"
            md += f"- **Critique of Problem / Platform:** {diag.get('critique_of_problem', '')}\n"
            if diag.get("attempt_analysis"):
                md += "- **Attempt Analysis:**\n" + "\n".join([f"  - {a}" for a in diag["attempt_analysis"]]) + "\n\n"

        # Code attempts
        code_atts = p.get("code_attempts", {})
        if code_atts:
            md += "#### Code Written by Attempts\n\n"
            for att_key, att_val in code_atts.items():
                lang = att_val.get("language", "typescript")
                code_str = att_val.get("code", "")
                md += f"**{att_key.replace('_', ' ').title()} ({att_val.get('filename')}):**\n"
                md += f"```{lang}\n{code_str}\n```\n\n"

        md += "---\n\n"

    return md

def compile_track_modules(track: str, specific_module: str | None = None, out_dir: Path = OUTPUT_DIR) -> list[Path]:
    """Compiles all modules for a given track into self-contained single topic documents."""
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog_path = ROOT_DIR / f"{track}_challenges.json"

    if not catalog_path.exists():
        print(f"[WARN] Catalog file not found: {catalog_path}")
        return []

    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog: list[dict] = json.load(f)

    # Group by module
    modules_map: dict[str, list[dict]] = {}
    for item in catalog:
        m_name = item.get("module", "General")
        if specific_module and m_name.lower() != specific_module.lower():
            continue
        modules_map.setdefault(m_name, []).append(item)

    generated_files = []

    for mod_name, items in modules_map.items():
        problems_data = []
        depth_scores = []
        clarity_scores = []
        passed_count = 0
        failed_count = 0
        audited_count = 0

        for item in items:
            p_data = load_challenge_data(item, REPORTS_DIR)
            problems_data.append(p_data)

            if p_data["verdict"] == "PASSED":
                passed_count += 1
                audited_count += 1
            elif p_data["verdict"] == "FAILED":
                failed_count += 1
                audited_count += 1

            fb = p_data.get("feedback_report")
            if fb and isinstance(fb, dict):
                if fb.get("question_depth_score"):
                    depth_scores.append(fb["question_depth_score"])
                if fb.get("task_clarity_score"):
                    clarity_scores.append(fb["task_clarity_score"])

        pass_rate = f"{(passed_count / audited_count * 100):.1f}%" if audited_count > 0 else "0.0%"
        avg_depth = round(sum(depth_scores) / len(depth_scores), 2) if depth_scores else None
        avg_clarity = round(sum(clarity_scores) / len(clarity_scores), 2) if clarity_scores else None

        module_doc = {
            "track": track,
            "module": mod_name,
            "module_slug": slugify(mod_name),
            "summary": {
                "total_problems": len(items),
                "audited": audited_count,
                "passed": passed_count,
                "failed": failed_count,
                "unaudited": len(items) - audited_count,
                "pass_rate": pass_rate,
                "avg_depth_score": avg_depth,
                "avg_clarity_score": avg_clarity
            },
            "problems": problems_data
        }

        # Save single JSON document for the topic
        filename_base = f"{track}_{slugify(mod_name)}"
        json_file = out_dir / f"{filename_base}.json"
        with open(json_file, "w", encoding="utf-8") as jf:
            json.dump(module_doc, jf, indent=2)

        # Save Markdown document for human review
        md_file = out_dir / f"{filename_base}.md"
        md_content = generate_markdown_summary(module_doc)
        with open(md_file, "w", encoding="utf-8") as mf:
            mf.write(md_content)

        print(f"[OK] Generated: {json_file.name} ({len(problems_data)} problems, {pass_rate} pass rate) & {md_file.name}")
        generated_files.extend([json_file, md_file])

    return generated_files

def main():
    parser = argparse.ArgumentParser(description="Compile challenge reports into single documents per module / topic.")
    parser.add_argument("--track", "-t", type=str, choices=["playwright", "selenium", "all"], default="playwright",
                        help="Track to compile: 'playwright', 'selenium', or 'all' (default: playwright)")
    parser.add_argument("--module", "-m", type=str, default=None,
                        help="Optional specific module to compile (e.g. 'Setup & first test')")
    parser.add_argument("--out-dir", "-o", type=str, default=str(OUTPUT_DIR),
                        help="Output directory (default: reports/by_module)")

    args = parser.parse_args()
    out_path = Path(args.out_dir)

    tracks = ["playwright", "selenium"] if args.track == "all" else [args.track]
    total_files = []
    for t in tracks:
        print(f"\n--- Compiling Topic Documents for Track: {t.upper()} ---")
        files = compile_track_modules(t, specific_module=args.module, out_dir=out_path)
        total_files.extend(files)

    print(f"\n[DONE] Successfully compiled {len(total_files)} files into: {out_path.resolve()}")

if __name__ == "__main__":
    main()
