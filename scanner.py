"""Accessibility Web Scanner — scanner engine.

Uses Playwright to load pages and axe-core to evaluate WCAG compliance.
"""

import platform
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable

AXE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
CACHE_DIR = Path.home() / ".a11y_scanner_cache"

MIN_SCAN_INTERVAL = 3.0


@dataclass
class ViolationNode:
    html: str
    target: list[str]
    failure_summary: str


@dataclass
class Violation:
    rule_id: str
    impact: str
    description: str
    help_text: str
    help_url: str
    tags: list[str]
    nodes: list[ViolationNode] = field(default_factory=list)

    @property
    def wcag_criteria(self) -> list[str]:
        return [t for t in self.tags if t.startswith("wcag")]

    @property
    def node_count(self) -> int:
        return len(self.nodes)


@dataclass
class ScanResult:
    url: str
    timestamp: datetime
    violations: list[Violation]
    passes_count: int
    incomplete_count: int
    inapplicable_count: int
    screenshot: Optional[bytes] = None
    page_title: str = ""

    @property
    def score(self) -> int:
        total = self.passes_count + len(self.violations)
        if total == 0:
            return 100
        return max(0, round((self.passes_count / total) * 100))

    def violations_by_impact(self) -> dict[str, list["Violation"]]:
        groups: dict[str, list[Violation]] = {
            "critical": [], "serious": [], "moderate": [], "minor": [],
        }
        for v in self.violations:
            key = v.impact if v.impact in groups else "minor"
            groups[key].append(v)
        return groups

    @property
    def total_affected_elements(self) -> int:
        return sum(v.node_count for v in self.violations)


class AccessibilityScanner:
    def __init__(self) -> None:
        self._axe_script: Optional[str] = None
        self._last_scan_time: float = 0.0

    def _enforce_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_scan_time
        if elapsed < MIN_SCAN_INTERVAL:
            time.sleep(MIN_SCAN_INTERVAL - elapsed)

    def _launch_browser(self, pw, progress: Optional[Callable[[str], None]] = None):
        attempts: list[tuple[str, str]] = []
        launch_options = [
            ("Playwright Chromium", {"headless": True}),
            ("Google Chrome (channel)", {"headless": True, "channel": "chrome"}),
        ]

        if platform.system() == "Darwin":
            mac_path = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
            launch_options.append(
                ("Google Chrome (local install)", {"headless": True, "executable_path": mac_path})
            )

        for label, kwargs in launch_options:
            try:
                if progress:
                    progress(f"Launching browser: {label}...")
                return pw.chromium.launch(**kwargs)
            except Exception as exc:
                attempts.append((label, str(exc)))

        lines = [
            "Failed to launch any supported browser.",
            "",
            "Attempted:",
        ]
        for label, err in attempts:
            lines.append(f"- {label}: {err.splitlines()[0] if err else 'unknown error'}")
        lines.extend(
            [
                "",
                "If you have Chrome installed, make sure it is accessible.",
                "As a fallback run: playwright install chromium",
            ]
        )
        raise RuntimeError("\n".join(lines))

    def _load_axe(self, progress: Optional[Callable[[str], None]] = None) -> None:
        if self._axe_script:
            return
        cache_file = CACHE_DIR / "axe.min.js"
        if cache_file.exists():
            self._axe_script = cache_file.read_text(encoding="utf-8")
            return
        if progress:
            progress("Downloading axe-core library...")
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(AXE_CDN, headers={"User-Agent": "AccessibilityWebScanner/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            self._axe_script = resp.read().decode("utf-8")
        cache_file.write_text(self._axe_script, encoding="utf-8")

    def scan(
        self,
        url: str,
        progress: Optional[Callable[[str], None]] = None,
    ) -> ScanResult:
        from playwright.sync_api import sync_playwright

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        self._enforce_rate_limit()
        self._load_axe(progress)

        with sync_playwright() as pw:
            browser = self._launch_browser(pw, progress)
            ctx = browser.new_context(
                viewport={"width": 1280, "height": 720},
                locale="en-US",
            )
            page = ctx.new_page()

            if progress:
                progress(f"Loading page: {url}")
            page.goto(url, wait_until="networkidle", timeout=30_000)
            title = page.title()

            if progress:
                progress("Injecting axe-core...")
            page.evaluate(self._axe_script)

            if progress:
                progress("Analyzing accessibility (WCAG)...")
            raw = page.evaluate(
                """() => axe.run(document, {
                    runOnly: {
                        type: 'tag',
                        values: ['wcag2a','wcag2aa','wcag2aaa',
                                 'wcag21a','wcag21aa','best-practice']
                    }
                })"""
            )

            if progress:
                progress("Taking screenshot...")
            screenshot = page.screenshot(full_page=False)
            browser.close()

        self._last_scan_time = time.monotonic()

        violations: list[Violation] = []
        for v in raw.get("violations", []):
            nodes = [
                ViolationNode(
                    html=n.get("html", ""),
                    target=n.get("target", []),
                    failure_summary=n.get("failureSummary", ""),
                )
                for n in v.get("nodes", [])
            ]
            violations.append(
                Violation(
                    rule_id=v.get("id", ""),
                    impact=v.get("impact", "minor") or "minor",
                    description=v.get("description", ""),
                    help_text=v.get("help", ""),
                    help_url=v.get("helpUrl", ""),
                    tags=v.get("tags", []),
                    nodes=nodes,
                )
            )

        if progress:
            progress("Analysis complete!")

        return ScanResult(
            url=url,
            timestamp=datetime.now(),
            violations=violations,
            passes_count=len(raw.get("passes", [])),
            incomplete_count=len(raw.get("incomplete", [])),
            inapplicable_count=len(raw.get("inapplicable", [])),
            screenshot=screenshot,
            page_title=title,
        )
