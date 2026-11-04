import re
import json

with open("C:/Users/knyas/OneDrive/Desktop/TargetQA/lib/data.ts", "r", encoding="utf-8") as f:
    content = f.read()

pattern = r"const seleniumOutline:\s*OutlineModule\[\]\s*=\s*\[(.*?)\];\s*const playwrightOutline"
match = re.search(pattern, content, re.DOTALL)

if not match:
    print("Could not match seleniumOutline")
else:
    outline_text = match.group(1)
    module_pattern = r'\{\s*title:\s*"(.*?)",\s*summary:\s*"(.*?)",\s*problems:\s*\[(.*?)\]\s*\}'
    modules = re.findall(module_pattern, outline_text, re.DOTALL)
    print(f"Found {len(modules)} modules in Selenium track.")

    all_challenges = []
    prob_num = 1

    tier_difficulty = {1: "Easy", 2: "Medium", 3: "Hard", 4: "Expert"}
    tier_points = {1: 30, 2: 70, 3: 120, 4: 190}

    for mod_title, mod_summary, prob_text in modules:
        probs = re.findall(r'\["(.*?)",\s*(\d+)\]', prob_text)
        print(f"Module {len(all_challenges)}: {mod_title} -> {len(probs)} problems")
        for title, tier in probs:
            slug_suffix = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            slug = f"selenium-{slug_suffix}"
            
            tier_int = int(tier)
            difficulty = tier_difficulty.get(tier_int, "Easy")
            points = tier_points.get(tier_int, 30)
            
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

    print(f"Total Selenium problems generated: {len(all_challenges)}")
    
    with open("selenium_challenges.json", "w", encoding="utf-8") as out:
        json.dump(all_challenges, out, indent=2)

    print("Saved to selenium_challenges.json successfully.")
