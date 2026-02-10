#!/usr/bin/env python3
"""Test the scraper on first 3 locations"""

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
from scraper import get_unique_beach_locations, download_csv_for_location

async def main():
    output_dir = Path("data")
    output_dir.mkdir(exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        )
        page = await context.new_page()

        try:
            # Get locations
            locations = await get_unique_beach_locations(page)
            print(f"\nTesting with first 3 of {len(locations)} locations\n")

            # Test first 3
            for i, location in enumerate(locations[:3], 1):
                beach_name = location['title']

                print(f"\n[{i}/3] {beach_name}")

                result, failed = await download_csv_for_location(
                    page, location, output_dir
                )

                if result:
                    print(f"  ✓✓✓ Success! {result['data_points']} data points")
                else:
                    print(f"  ✗✗✗ Failed")

                await asyncio.sleep(1)

            print("\n✓ Test complete!")

        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
