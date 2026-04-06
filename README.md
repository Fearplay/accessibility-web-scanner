# Accessibility Web Scanner

Automated WCAG accessibility testing tool with a PyQt6 GUI. Scans any website for accessibility violations using [Playwright](https://playwright.dev/python/) and [axe-core](https://github.com/dequelabs/axe-core), then presents results in an interactive desktop application with HTML report export.

## Features

- **WCAG 2.0 / 2.1 analysis** — checks against wcag2a, wcag2aa, wcag2aaa, wcag21a, wcag21aa, and best-practice rules
- **Accessibility score** — animated gauge showing pass rate across all evaluated rules
- **Violation breakdown** — grouped by impact level (critical, serious, moderate, minor)
- **Detailed inspection** — view affected HTML elements, CSS selectors, and fix suggestions for each violation
- **Page screenshot** — captured during scan for visual reference
- **HTML report export** — self-contained HTML file with full results, suitable for sharing or archiving
- **Rate limiting** — built-in cooldowns prevent excessive requests to target servers

## Installation

**Requirements:** Python 3.10+

```bash
# Clone the repository
git clone https://github.com/Fearplay/accessibility-web-scanner.git
cd accessibility-web-scanner

# Install dependencies
pip install -r requirements.txt

# Install Playwright browser (required once)
playwright install chromium
```

## Usage

```bash
python main.py
```

1. Enter a URL in the address bar (e.g. `example.com`)
2. Click **Scan** to start the accessibility analysis
3. Browse violations in the tree view; click any rule to see affected elements
4. Click **Export HTML** to save a standalone report file
5. Click **View Screenshot** to see the captured page

## How It Works

1. Playwright launches a headless Chromium browser and navigates to the target URL
2. The [axe-core](https://github.com/dequelabs/axe-core) JavaScript library is injected into the page
3. axe-core evaluates the DOM against WCAG rules and returns structured results
4. Results are parsed and displayed in the PyQt6 GUI with score, impact cards, and violation details

## Anti-Abuse Safeguards

This tool is designed for legitimate accessibility testing, not for flooding websites:

- **Single-page scanning** — processes exactly one URL per scan, no recursive crawling
- **Rate limiter** — enforces a minimum 3-second gap between consecutive scans at the engine level
- **GUI cooldown** — the Scan button is disabled for 5 seconds after each scan completes
- **Respectful loading** — waits for `networkidle` with a 30-second timeout, single browser connection

## Third-Party Licenses

| Component | License | Usage |
|-----------|---------|-------|
| [Playwright](https://github.com/microsoft/playwright-python) | Apache 2.0 | Browser automation |
| [axe-core](https://github.com/dequelabs/axe-core) | MPL 2.0 | WCAG evaluation (loaded from CDN, unmodified) |
| [PyQt6](https://riverbankcomputing.com/software/pyqt/) | GPL v3 | Desktop GUI framework |

## License

This project is licensed under the **GNU General Public License v3.0** — see the [LICENSE](LICENSE) file for details.

GPL v3 is required by PyQt6's licensing terms and is compatible with Playwright's Apache 2.0 and axe-core's MPL 2.0 licenses.

---

Made with [Cursor](https://cursor.com)
