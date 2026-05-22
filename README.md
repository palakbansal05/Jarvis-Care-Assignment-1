# Boericke Materia Medica Scraper

A Python web scraper that extracts structured remedy data from [Boericke's Homoeopathic Materia Medica](http://homeoint.org/books/boericmm/index.htm) (William Boericke, hosted at homeoint.org). The script crawls all letter index pages (A–Z), parses each remedy monograph, and produces machine-readable JSON suitable for search, analysis, or downstream applications.

## Overview

| | |
|---|---|
| **Source** | http://homeoint.org/books/boericmm/ |
| **Coverage** | 715 unique remedies (A–Z) |
| **Output** | Single JSON array (`boericke_remedies.json`) |
| **Runtime** | ~45–90 minutes for a full scrape |

## Features

- Crawls all 26 letter index pages (`a.htm` … `z.htm`) and follows every remedy link
- Extracts full name, common name, general description, organ-system sections, and relationships
- Strips HTML and normalizes whitespace while preserving full text (no truncation)
- Rate-limited requests (0.75s between calls) to reduce load on the host
- Resumable: skips URLs already present in the output file
- Logs failed fetches and parse errors to `failed_urls.txt`

## Prerequisites

- **Python** 3.9 or newer
- Network access to `homeoint.org`

## Installation

1. Clone or download this repository.

2. Create and activate a virtual environment (recommended):

   ```bash
   python -m venv .venv
   ```

   **Windows (PowerShell)**

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

   **macOS / Linux**

   ```bash
   source .venv/bin/activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Usage

Run the scraper from the project root:

```bash
python scraper.py
```

Progress is printed per letter, for example:

```text
[A] Scraped 12/127 - ACONITUM NAPELLUS
[A] Letter complete (127 remedies)
...
Done. Total remedies: 715
```

To resume after an interruption, run the same command again. Remedies whose `source_url` is already in `boericke_remedies.json` are skipped.

## Project structure

```
.
├── scraper.py              # Main scraper script
├── requirements.txt        # Python dependencies
├── boericke_remedies.json  # Full scraped dataset
├── sample_output.json      # Five-remedy sample for quick review
├── failed_urls.txt         # Failed URLs (empty if scrape succeeded)
└── README.md
```

## Output files

| File | Description |
|------|-------------|
| `boericke_remedies.json` | Complete dataset: JSON array of all scraped remedies |
| `sample_output.json` | Small sample (5 remedies) illustrating the schema |
| `failed_urls.txt` | One URL per line for pages that could not be fetched or parsed |

## Data schema

Each entry in the JSON array is an object with the following fields:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `abbreviation` | string | Yes | Short code from the index (e.g. `ACON`) |
| `full_name` | string | Yes | Latin remedy name from the page heading |
| `common_name` | string \| null | No | English/common name when listed |
| `source_url` | string | Yes | Canonical URL of the remedy page |
| `letter` | string | Yes | Index letter (`A`–`Z`) |
| `general` | string | Yes | Introductory text before the first section |
| `sections` | object | Yes | Map of section title → body text (e.g. `Head`, `Stomach`, `Dose`) |
| `relationships` | string \| null | No | Cross-references to other remedies, if present |

### Example record

```json
{
  "abbreviation": "ABIES-C",
  "full_name": "ABIES CANADENSIS-PINUS CANADENSIS",
  "common_name": "Hemlock Spruce",
  "source_url": "http://homeoint.org/books/boericmm/a/abies-c.htm",
  "letter": "A",
  "general": "Mucous membranes are affected by Abies can and gastric symptoms are most marked...",
  "sections": {
    "Head": "Feels light-headed, tipsy. Irritable.",
    "Stomach": "Canine hunger with torpid liver...",
    "Female": "Uterine displacements...",
    "Fever": "Cold shivering, as if blood were ice-water...",
    "Dose": "First to third potency."
  },
  "relationships": null
}
```

See `sample_output.json` for additional examples including remedies with a populated `relationships` field.

## How it works

1. **Index crawl** — For each letter `a`–`z`, fetch `{letter}.htm` and parse remedy links from the index blockquote (abbreviation + URL).
2. **Page scrape** — Fetch each remedy page, locate the title and body, and split content on section headings (`Head.--`, `Stomach.--`, etc.).
3. **Text cleaning** — Remove HTML, collapse whitespace to single spaces, and map `Relationship` text into `relationships`; all other sections go into `sections`.
4. **Save** — Append each parsed remedy to `boericke_remedies.json` (sorted by letter and abbreviation). Failed URLs are appended to `failed_urls.txt`.

## Dependencies

| Package | Purpose |
|---------|---------|
| [requests](https://pypi.org/project/requests/) | HTTP client |
| [beautifulsoup4](https://pypi.org/project/beautifulsoup4/) | HTML parsing |

Pinned versions are listed in `requirements.txt`.

## Notes

- The index lists multiple abbreviations per URL; the scraper deduplicates by `source_url`, so the output contains one record per unique remedy page.
- Site HTML varies slightly between pages; the parser handles alternate title layouts and missing anchors.
- Source material is in the public domain. Respect the host by keeping the built-in request delay when re-running the scraper.

## License

Scraper code is provided as-is for educational and portfolio use. Remedy text is sourced from the public domain Materia Medica at [homeoint.org](http://homeoint.org/books/boericmm/index.htm).
