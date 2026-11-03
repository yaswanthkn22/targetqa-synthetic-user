import re
import json

with open("C:/Users/knyas/OneDrive/Desktop/TargetQA/lib/data.ts", "r", encoding="utf-8") as f:
    content = f.read()

pattern = r"const playwrightOutline: OutlineModule\[\] = \[(.*?)\];\s*const (?:apiOutline|cypressOutline)"
match = re.search(pattern, content, re.DOTALL)

if not match:
    # Try finding up to next outline
    match = re.search(r"const playwrightOutline: OutlineModule\[\] = \[(.*?)\];", content, re.DOTALL)

if match:
    outline_text = match.group(1)
    
    # Extract modules
    module_pattern = r'\{\s*title:\s*"(.*?)",\s*summary:\s*"(.*?)",\s*problems:\s*\[(.*?)\]\s*\}'
    modules = re.findall(module_pattern, outline_text, re.DOTALL)
    print(f"Found {len(modules)} modules in Playwright track.")

    all_challenges = []
    prob_num = 1

    for mod_title, mod_summary, prob_text in modules:
        probs = re.findall(r'\["(.*?)",\s*(\d+)\]', prob_text)
        for title, tier in probs:
            slug_suffix = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            slug = f"playwright-{slug_suffix}"
            
            # Tier mapping
            tier_int = int(tier)
            difficulty = {1: "Easy", 2: "Medium", 3: "Hard", 4: "Expert"}.get(tier_int, "Easy")
            points = {1: 30, 2: 70, 3: 120, 4: 190}.get(tier_int, 30)
            
            all_challenges.append({
                "problem_number": prob_num,
                "title": title,
                "slug": slug,
                "module": mod_title,
                "difficulty": difficulty,
                "points": points,
                "completed": False
            })
            prob_num += 1

    print(f"Total Playwright problems generated: {len(all_challenges)}")
    
    # Check if any have already passed in reports/
    import os
    reports_dir = "reports"
    if os.path.exists(reports_dir):
        for c in all_challenges:
            rep_path = os.path.join(reports_dir, c["slug"], "report.md")
            if os.path.exists(rep_path):
                with open(rep_path, "r", encoding="utf-8") as rf:
                    if "**PASSED**" in rf.read():
                        c["completed"] = True
                        print(f"Marked {c['slug']} as completed!")

    with open("playwright_challenges.json", "w", encoding="utf-8") as out:
        json.dump(all_challenges, out, indent=2)

    print("Saved to playwright_challenges.json successfully.")
else:
    print("Could not match playwrightOutline.")
