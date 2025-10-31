# Country Boundary Scraper

Automated scraper to download country boundary data (GeoJSON) for all countries from [Mapscaping's GeoJSON World Map](https://mapscaping.com/geojson-every-country-in-the-world/).

## Features

- Downloads ADM0 (country-level) boundaries for all 250+ countries
- Supports filtering by country (regex)
- Skips existing files to allow resuming interrupted downloads
- Handles resolution selection (downloads full resolution)
- Headless or visible browser mode

## Installation

1. **Create a virtual environment:**
```bash
python3 -m venv .venv
```

2. **Activate the virtual environment:**
```bash
source .venv/bin/activate
```

3. **Install dependencies:**
```bash
pip install playwright
python -m playwright install chromium
```

## Usage

### Basic Usage (All Countries)

Download ADM0 boundaries for all countries:

```bash
python scrape_boundaries.py \
  --url "https://mapscaping.com/geojson-every-country-in-the-world/" \
  --outdir ./admin-boundaries \
  --skip-existing
```

### Filter Specific Countries

Download only specific countries using regex:

```bash
# Single country (Afghanistan)
python scrape_boundaries.py \
  --url "https://mapscaping.com/geojson-every-country-in-the-world/" \
  --outdir ./admin-boundaries \
  --country-filter "^AFG$"

# Multiple countries
python scrape_boundaries.py \
  --url "https://mapscaping.com/geojson-every-country-in-the-world/" \
  --outdir ./admin-boundaries \
  --country-filter "^(USA|CAN|MEX)$"
```

### Visible Browser Mode

Run with a visible browser window (useful for debugging):

```bash
python scrape_boundaries.py \
  --url "https://mapscaping.com/geojson-every-country-in-the-world/" \
  --outdir ./admin-boundaries \
  --headful
```

## Command-Line Options

| Option | Description | Default |
|--------|-------------|---------|
| `--url` | Page URL with boundary data (required) | - |
| `--outdir` | Directory to save downloads | `downloads` |
| `--headful` | Run with visible browser window | Headless mode |
| `--country-filter` | Regex to filter countries (e.g., `^US\|^CA$`) | All countries |
| `--skip-existing` | Skip files that already exist | False |

## Output

Files are saved as: `{ISO_CODE}_ADM0.geojson`

Examples:
- `USA_ADM0.geojson` - United States
- `CAN_ADM0.geojson` - Canada
- `GBR_ADM0.geojson` - United Kingdom

## Notes

- The script automatically handles the download modal and resolution selection
- Browser zoom is set to 70% to prevent footer ads from blocking UI elements
- Downloads are paced with small delays to be respectful to the server
- Progress is logged to the console with success/failure indicators

