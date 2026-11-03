import asyncio
import json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, channel="chrome")
        page = await browser.new_page()
        print("Navigating to https://targetqa.com/playwright ...")
        await page.goto("https://targetqa.com/playwright", wait_until="networkidle")
        
        # Extract all challenge items in order
        data = await page.evaluate("""() => {
            const anchors = Array.from(document.querySelectorAll("a[href*='/challenges/']"));
            const items = [];
            const seen = new Set();
            
            for (const a of anchors) {
                const href = a.getAttribute('href') || '';
                const match = href.match(/\\/challenges\\/([^\\/?#]+)/);
                if (!match) continue;
                const slug = match[1];
                
                // Avoid top nav links or duplicates
                if (slug === 'challenges' || seen.has(slug)) continue;
                seen.add(slug);
                
                // Get inner text
                const text = a.innerText.trim();
                // Usually has format "01\\nInstall Playwright...\\nEasy\\n12m..."
                const lines = text.split('\\n').map(l => l.trim()).filter(Boolean);
                let title = slug;
                let num = null;
                
                for (let i = 0; i < lines.length; i++) {
                    if (/^\\d{1,3}$/.test(lines[i])) {
                        num = parseInt(lines[i], 10);
                        if (i + 1 < lines.length) {
                            title = lines[i + 1];
                        }
                        break;
                    }
                }
                
                if (!num && lines.length > 0) {
                    title = lines[0];
                }

                items.push({
                    slug,
                    title,
                    num,
                    rawLines: lines
                });
            }
            return items;
        }""")
        
        print(f"Extracted {len(data)} items from page.")
        with open("raw_playwright_items.json", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
