"""DEV ONLY: screenshot frontend pages with headless Microsoft Edge (Playwright, system browser, no download).

    python -m scripts.dev_screenshots OUT_DIR / /runs/1 /history [--w 390]

Needs `pip install playwright` (in requirements-dev, not the deployed app) and the frontend on :3000.
On Git Bash prefix with MSYS_NO_PATHCONV=1 so "/" is not turned into a Windows path.
"""

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    args = sys.argv[2:]
    width = 1440
    if "--w" in args:
        i = args.index("--w")
        width = int(args[i + 1])
        args = args[:i] + args[i + 2:]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": width, "height": 1000})
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        for path in args:
            page.goto(f"http://localhost:3000{path}", wait_until="networkidle", timeout=120000)
            time.sleep(3)
            name = (path.strip("/").replace("/", "_") or "home") + f"_{width}.png"
            page.screenshot(path=str(out / name), full_page=True)
            print("saved", out / name)
        browser.close()
        for e in errors[:10]:
            print("console error:", e.splitlines()[0][:200])


if __name__ == "__main__":
    main()
