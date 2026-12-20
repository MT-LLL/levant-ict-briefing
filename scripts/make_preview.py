#!/usr/bin/env python3
"""截取原版简报的综述首页首屏，不做任何内容展开或修改。"""

import argparse
import re
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent



def main():
    cli=argparse.ArgumentParser();cli.add_argument("--issue",required=True);args=cli.parse_args()
    if not re.fullmatch(r"\d{4}-W\d{2}",args.issue):raise SystemExit("Expected year-aware weekly issue")
    source = ROOT / "legacy" / "weekly" / (args.issue+".html")
    target = ROOT / "data" / "briefing-preview.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1280, "height": 1000}, device_scale_factor=1)
        page.goto(source.resolve().as_uri(), wait_until="load")
        page.screenshot(path=str(target), full_page=False, animations="disabled")
        browser.close()
    print(f"综述首页首屏截图：{target}（{target.stat().st_size} 字节）")


if __name__ == "__main__":
    main()
