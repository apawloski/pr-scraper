# CARICOOS Beach Water Quality Scraper

Automated scraper for downloading historical Enterococcus beach water quality data from [CARICOOS](https://www.caricoos.org/ecosystem-and-water-quality).

Downloads **20+ years of water quality measurements** from 76 beach locations in Puerto Rico in **~1-2 minutes**.

## Quick Start

### Prerequisites

1. **Install uv** (Python package manager):
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
   Or visit: https://github.com/astral-sh/uv

2. **Clone this repository** (or navigate to the project directory)

### Installation

```bash
# Install Python dependencies
uv sync

# Install Playwright browser (required for web automation)
uv run playwright install chromium
```

### Run the Scraper

```bash
# Download all beach data (~1-2 minutes)
uv run python scraper.py
```

That's it! Your CSV files will be in the `data/` directory.

## What You Get

**76 CSV files** with historical Enterococcus measurements:
- **Date range**: 2006-2025 (varies by location)
- **Data points per beach**: 50-500+ measurements
- **Total**: ~26,000 measurements across all beaches
- **Format**: DateTime, Beach Name, Enterococcus (MPN/100 ml), EPA Limit

Example filenames:
- `Playa_Santa_20260210.csv`
- `Balneario_de_Boqueron_20260210.csv`
- `Ocean_Park_20260210.csv`

Additional files:
- `locations_metadata.json` - All beach locations with coordinates
- `download_summary.json` - Download statistics and results

## Usage

### Basic Usage

```bash
# Download all beaches (default: 5 parallel workers, 2 retries)
uv run python scraper.py

# Specify custom output directory
uv run python scraper.py -o /path/to/output

# Use more workers for faster downloads (~45 seconds with 10 workers)
uv run python scraper.py -w 10

# Disable retries (fastest, but might miss some locations)
uv run python scraper.py -r 0
```

### Command-Line Options

```bash
uv run python scraper.py --help

Options:
  -o, --output DIR        Output directory (default: data)
  -w, --workers N         Number of parallel workers (default: 5, max: 10)
  -r, --max-retries N     Max retry attempts for failures (default: 2)
```

## Performance

The scraper uses parallel processing for optimal speed:

| Workers | Time | Command |
|---------|------|---------|
| 1 worker | ~6 min | `uv run python scraper.py -w 1` |
| 5 workers (default) | **~1-2 min** | `uv run python scraper.py` |
| 10 workers (max) | **~45 sec** | `uv run python scraper.py -w 10` |

## Automated Execution

### Using Cron (macOS/Linux)

Run daily at 6 AM to get latest data:

```bash
# Edit crontab
crontab -e

# Add this line (adjust paths)
0 6 * * * cd /Users/you/pr-scraper && /Users/you/.local/bin/uv run python scraper.py >> scraper.log 2>&1
```

**Find your uv path:**
```bash
which uv  # Use this path in crontab
```

### Using Systemd Timer (Linux)

**Create service file** (`/etc/systemd/system/caricoos-scraper.service`):
```ini
[Unit]
Description=CARICOOS Beach Water Quality Scraper

[Service]
Type=oneshot
WorkingDirectory=/path/to/pr-scraper
ExecStart=/path/to/uv run python scraper.py
User=your-username
```

**Create timer file** (`/etc/systemd/system/caricoos-scraper.timer`):
```ini
[Unit]
Description=Run CARICOOS scraper daily

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

**Enable and start:**
```bash
sudo systemctl enable caricoos-scraper.timer
sudo systemctl start caricoos-scraper.timer

# Check status
sudo systemctl status caricoos-scraper.timer
```

### Headless Servers

On Linux servers without a display, install xvfb:

```bash
# Install xvfb
sudo apt-get install xvfb

# Run with virtual display
xvfb-run uv run python scraper.py
```

## How It Works

The scraper uses browser automation (Playwright) because CARICOOS data is **not available** through their standard THREDDS/ERDDAP data portals. Instead, the data is embedded in interactive Highcharts on their website.

**Process:**
1. Loads the CARICOOS beach water quality map
2. Extracts all 76 beach location markers
3. For each beach (in parallel):
   - Clicks the marker
   - Opens the "Historic Data Graph" (Highcharts)
   - Exports CSV data using JavaScript: `chart.getCSV()`
   - Saves to file
4. Retries any failures (up to 2 times by default)

**Why it's fast:**
- Parallel processing with 5 workers (configurable)
- Direct JavaScript data extraction (no UI clicking)
- Smart polling instead of fixed delays

## Troubleshooting

### Check Installation

```bash
# Verify uv is installed
uv --version

# Verify Python and dependencies
uv run python --version
uv run python -c "import playwright; print('Playwright installed')"
```

### Debug Mode

For debugging, reduce to a single worker:

```bash
# Run with only 1 worker to isolate issues
uv run python scraper.py -w 1
```

### Common Issues

**"Playwright not installed"**
```bash
uv run playwright install chromium
```

**"No markers found"**
- Check your internet connection
- The website might be down or changed structure
- Try running in visible mode to inspect

**"Some locations failed"**
- This is normal! The retry logic handles it
- 75/76 success rate is typical
- Failed locations might succeed on next run

### Getting Help

- Check `download_summary.json` for detailed results
- Run with single worker for easier debugging: `uv run python scraper.py -w 1`
- See `CLAUDE.md` for technical details

## Data Format

Each CSV file contains:

```csv
"DateTime","Beach Name","EPA Limit 70 (MPN/100 ml)"
"2006-01-11 19:35:01",25,
"2006-01-23 19:35:01",28,
"2006-02-07 19:35:01",0,
...
```

- **DateTime**: Sample collection date/time
- **Beach Name**: Enterococcus measurement in MPN/100 ml
- **EPA Limit**: Reference line (always blank, for chart visualization)

## Project Structure

```
pr-scraper/
├── scraper.py               # Parallel async scraper (5 workers by default)
├── test_full_scraper.py     # Test script (first 3 locations)
├── pyproject.toml           # Dependencies
├── README.md                # This file
├── CLAUDE.md                # Technical documentation
└── data/                    # Output directory
    ├── *.csv                # Beach data files
    ├── locations_metadata.json
    └── download_summary.json
```

## Requirements

- **Python**: 3.10 or higher
- **uv**: Latest version
- **Internet**: Required for downloading
- **Disk space**: ~5 MB for all CSV files

## Contributing

Found a bug or improvement? Issues and PRs welcome!

## License

MIT

## Credits

Data source: [CARICOOS](https://www.caricoos.org/) (Caribbean Coastal Ocean Observing System)
