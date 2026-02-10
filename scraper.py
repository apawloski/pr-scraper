#!/usr/bin/env python3
"""
CARICOOS Enterococcus Data Scraper - PARALLEL VERSION

Uses multiple browser instances to download data in parallel.
"""

import argparse
import asyncio
import json
import re
import time
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright


def sanitize_filename(name):
    """Convert beach name to valid filename"""
    name = re.sub(r'[^\w\s-]', '', name)
    name = re.sub(r'[-\s]+', '_', name)
    return name.strip('_')


async def get_unique_beach_locations(page):
    """Extract all unique beach locations from the map."""
    print("Loading map and extracting beach locations...")

    await page.goto("https://www.caricoos.org/map/beach-water-quality", wait_until="networkidle")
    await page.wait_for_selector("#map-canvas", timeout=15000)
    await asyncio.sleep(3)

    markers = await page.evaluate("""
        () => {
            if (!window.gmarkers) return [];
            return window.gmarkers.map((m, idx) => {
                try {
                    return {
                        index: idx,
                        title: m.title || m.getTitle() || null,
                        position: m.getPosition() ? {
                            lat: m.getPosition().lat(),
                            lng: m.getPosition().lng()
                        } : null
                    };
                } catch (e) {
                    return null;
                }
            }).filter(m => m !== null);
        }
    """)

    if not markers:
        raise Exception("No markers found on the map")

    unique_locations = [m for i, m in enumerate(markers) if i % 2 == 0]
    print(f"Found {len(unique_locations)} unique beach locations")
    return unique_locations


async def download_csv_for_location(page, location, output_dir):
    """Download CSV data for a specific beach location."""
    beach_name = location['title'] or f"Location_{location['index']}"
    marker_index = location['index']

    try:
        # Load the map page in this worker's context
        await page.goto("https://www.caricoos.org/map/beach-water-quality", wait_until="networkidle")
        await page.wait_for_selector("#map-canvas", timeout=15000)
        await asyncio.sleep(2)

        # Click marker
        await page.evaluate(f"""
            () => {{
                if (window.gmarkers && window.gmarkers[{marker_index}]) {{
                    google.maps.event.trigger(window.gmarkers[{marker_index}], 'click');
                }}
            }}
        """)

        await asyncio.sleep(1)

        # Click Historic Data Graph
        historic_link = page.locator("text=Historic Data Graph").first

        if not await historic_link.is_visible(timeout=5000):
            return None, beach_name

        await historic_link.click()

        # Wait for Highcharts with polling
        for attempt in range(30):  # Max 3 seconds
            chart_loaded = await page.evaluate("""
                () => {
                    return typeof Highcharts !== 'undefined' &&
                           Highcharts.charts &&
                           Highcharts.charts.some(c => c !== null && c !== undefined);
                }
            """)
            if chart_loaded:
                break
            await asyncio.sleep(0.1)

        if not chart_loaded:
            await page.keyboard.press("Escape")
            return None, beach_name

        # Export CSV
        csv_data = await page.evaluate("""
            () => {
                for (let chart of Highcharts.charts) {
                    if (chart && typeof chart.getCSV === 'function') {
                        return chart.getCSV();
                    }
                }
                return null;
            }
        """)

        if not csv_data:
            await page.keyboard.press("Escape")
            return None, beach_name

        # Save file
        safe_name = sanitize_filename(beach_name)
        timestamp = datetime.now().strftime("%Y%m%d")
        filename = f"{safe_name}_{timestamp}.csv"
        filepath = output_dir / filename

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(csv_data)

        lines = csv_data.strip().split('\n')
        data_points = len(lines) - 1

        await page.keyboard.press("Escape")

        return {
            'beach': beach_name,
            'file': str(filepath),
            'marker_index': marker_index,
            'data_points': data_points
        }, None

    except Exception as e:
        try:
            await page.keyboard.press("Escape")
        except:
            pass
        return None, beach_name


async def worker(worker_id, queue, output_dir, results, failed):
    """Worker that processes locations from the queue."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        )
        page = await context.new_page()

        try:
            while True:
                try:
                    location = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

                beach_name = location['title'][:40]
                print(f"[Worker {worker_id}] {beach_name:40s} ", end='', flush=True)

                result, failed_beach = await download_csv_for_location(page, location, output_dir)

                if result:
                    results.append(result)
                    print(f"OK {result['data_points']} points")
                else:
                    failed.append(failed_beach)
                    print("X FAILED")

        finally:
            await browser.close()


async def scrape_all_beaches(output_dir="data", num_workers=5, max_retries=2):
    """Main scraping function with parallel workers and retry logic."""
    output_path = Path(output_dir)
    output_path.mkdir(exist_ok=True)

    print("=" * 80)
    print(f"CARICOOS Beach Water Quality Data Scraper (PARALLEL - {num_workers} workers)")
    print("=" * 80)
    print(f"Output directory: {output_path.absolute()}\n")

    # Get list of locations using a single browser
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        try:
            locations = await get_unique_beach_locations(page)
        finally:
            await browser.close()

    # Save metadata
    metadata_file = output_path / "locations_metadata.json"
    with open(metadata_file, 'w') as f:
        json.dump(locations, f, indent=2)

    # Create location lookup map
    location_map = {loc['title']: loc for loc in locations}

    # Shared results
    results = []
    failed = []

    print("=" * 80)
    print(f"Downloading CSV files for {len(locations)} locations...")
    print("=" * 80 + "\n")

    start_time = time.time()

    # Initial download attempt
    queue = asyncio.Queue()
    for location in locations:
        await queue.put(location)

    workers = [
        asyncio.create_task(worker(i+1, queue, output_path, results, failed))
        for i in range(num_workers)
    ]

    await asyncio.gather(*workers)

    # Retry failed locations
    retry_count = 0
    while failed and retry_count < max_retries:
        retry_count += 1
        print(f"\n{'=' * 80}")
        print(f"RETRY ATTEMPT {retry_count}/{max_retries} - {len(failed)} failed locations")
        print("=" * 80 + "\n")

        # Prepare retry queue
        retry_locations = [location_map[beach_name] for beach_name in failed if beach_name in location_map]
        failed.clear()

        queue = asyncio.Queue()
        for location in retry_locations:
            await queue.put(location)

        # Use fewer workers for retries (more careful)
        retry_workers = min(3, num_workers)
        workers = [
            asyncio.create_task(worker(i+1, queue, output_path, results, failed))
            for i in range(retry_workers)
        ]

        await asyncio.gather(*workers)

    elapsed = time.time() - start_time

    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)
    print(f"OK Successfully downloaded: {len(results)} files")
    print(f"X Failed: {len(failed)} locations")
    print(f"Time elapsed: {elapsed:.1f} seconds ({elapsed/60:.1f} minutes)")
    print(f"Average: {elapsed/len(locations):.1f} seconds per location")

    if failed:
        print(f"\nFailed locations (after {retry_count} retries):")
        for loc in failed:
            print(f"  - {loc}")
    else:
        print(f"\n✓ All locations downloaded successfully!")

    print(f"\nOK All files saved to: {output_path.absolute()}")

    # Save summary
    summary_file = output_path / "download_summary.json"
    with open(summary_file, 'w') as f:
        json.dump({
            'timestamp': datetime.now().isoformat(),
            'total_locations': len(locations),
            'successful_downloads': len(results),
            'failed_downloads': len(failed),
            'elapsed_seconds': elapsed,
            'num_workers': num_workers,
            'max_retries': max_retries,
            'retry_attempts': retry_count,
            'downloaded_files': results,
            'failed_locations': failed
        }, f, indent=2)

    return results


def main():
    """CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Download Enterococcus beach water quality data from CARICOOS (PARALLEL VERSION)"
    )
    parser.add_argument(
        "-o", "--output",
        default="data",
        help="Output directory for CSV files (default: data)"
    )
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=5,
        help="Number of parallel workers (default: 5, max recommended: 10)"
    )
    parser.add_argument(
        "-r", "--max-retries",
        type=int,
        default=2,
        help="Maximum number of retry attempts for failed downloads (default: 2)"
    )

    args = parser.parse_args()

    if args.workers > 10:
        print("Warning: Using more than 10 workers may overwhelm the server")
        print("Limiting to 10 workers...")
        args.workers = 10

    if args.max_retries > 5:
        print("Warning: More than 5 retries is excessive")
        print("Limiting to 5 retries...")
        args.max_retries = 5

    try:
        asyncio.run(scrape_all_beaches(
            output_dir=args.output,
            num_workers=args.workers,
            max_retries=args.max_retries
        ))
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    except Exception as e:
        print(f"\n\nX Error: {e}")
        raise


if __name__ == "__main__":
    main()
