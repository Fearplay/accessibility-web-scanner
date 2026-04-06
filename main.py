"""Accessibility Web Scanner — PyQt6 GUI.

Scans websites for WCAG accessibility violations using Playwright + axe-core
and presents results in an interactive GUI with export capability.
"""

import sys
import html as html_mod
import base64

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QSplitter, QLineEdit, QPushButton, QLabel, QFrame,
    QTreeWidget, QTreeWidgetItem, QTextBrowser, QProgressBar,
    QFileDialog, QMessageBox, QHeaderView, QScrollArea, QDialog,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QRectF, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen, QFont, QPixmap, QIcon

from scanner import AccessibilityScanner, ScanResult, Violation

IMPACT_META = {
    "critical": {"color": "#DC2626", "bg": "#FEF2F2", "label": "Critical"},
    "serious":  {"color": "#EA580C", "bg": "#FFF7ED", "label": "Serious"},
    "moderate": {"color": "#EAB308", "bg": "#FEFCE8", "label": "Moderate"},
    "minor":    {"color": "#3B82F6", "bg": "#EFF6FF", "label": "Minor"},
}

SCORE_COLORS = [
    (90, "#16A34A"),
    (70, "#EAB308"),
    (50, "#EA580C"),
    (0,  "#DC2626"),
]

SCAN_COOLDOWN_MS = 5000


def score_color(score: int) -> str:
    for threshold, color in SCORE_COLORS:
        if score >= threshold:
            return color
    return "#DC2626"


def plural(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return f"{n}\u00a0{one}"
    if 2 <= n <= 4:
        return f"{n}\u00a0{few}"
    return f"{n}\u00a0{many}"


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------

STYLE = """
QMainWindow, QWidget#centralWidget {
    background-color: #F1F5F9;
}

QLineEdit#urlInput {
    padding: 10px 16px;
    border: 2px solid #CBD5E1;
    border-radius: 8px;
    font-size: 14px;
    background: white;
    color: #1E293B;
    selection-background-color: #3B82F6;
}
QLineEdit#urlInput:focus {
    border-color: #3B82F6;
}

QPushButton#scanBtn {
    padding: 10px 28px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #3B82F6, stop:1 #2563EB);
    color: white;
    border: none;
    border-radius: 8px;
    font-size: 14px;
    font-weight: bold;
}
QPushButton#scanBtn:hover { background: #2563EB; }
QPushButton#scanBtn:pressed { background: #1D4ED8; }
QPushButton#scanBtn:disabled { background: #94A3B8; }

QPushButton#exportBtn {
    padding: 10px 22px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #10B981, stop:1 #059669);
    color: white;
    border: none;
    border-radius: 8px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#exportBtn:hover { background: #059669; }
QPushButton#exportBtn:disabled { background: #94A3B8; }

QPushButton#screenshotBtn {
    padding: 8px 16px;
    background: white;
    color: #475569;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    font-size: 12px;
}
QPushButton#screenshotBtn:hover { background: #F8FAFC; border-color: #3B82F6; }
QPushButton#screenshotBtn:disabled { color: #CBD5E1; }

QTreeWidget {
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    background: white;
    font-size: 13px;
    outline: none;
    alternate-background-color: #F8FAFC;
}
QTreeWidget::item {
    padding: 5px 4px;
    border-bottom: 1px solid #F1F5F9;
}
QTreeWidget::item:selected {
    background: #EFF6FF;
    color: #1E293B;
}
QTreeWidget::item:hover:!selected {
    background: #F8FAFC;
}
QHeaderView::section {
    background: #F8FAFC;
    border: none;
    border-bottom: 2px solid #E2E8F0;
    padding: 8px;
    font-weight: 600;
    color: #475569;
    font-size: 12px;
}

QTextBrowser#detailBrowser {
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    background: white;
    font-size: 13px;
    color: #1E293B;
}

QProgressBar {
    border: none;
    border-radius: 3px;
    background: #E2E8F0;
    max-height: 6px;
    text-align: center;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #3B82F6, stop:1 #8B5CF6);
    border-radius: 3px;
}

QLabel#statusLabel {
    color: #64748B;
    font-size: 12px;
    padding: 2px 4px;
}
QLabel#sectionTitle {
    color: #1E293B;
    font-size: 13px;
    font-weight: bold;
    padding: 4px 0;
}

QSplitter::handle { background: #E2E8F0; }
QSplitter::handle:horizontal { width: 2px; }
QSplitter::handle:vertical { height: 2px; }

QFrame#summaryPanel {
    background: white;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}
"""


# ---------------------------------------------------------------------------
# Score gauge widget
# ---------------------------------------------------------------------------

class ScoreGauge(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._score = 0
        self._display = 0.0
        self._timer: QTimer | None = None
        self.setFixedSize(170, 170)

    def set_score(self, value: int) -> None:
        self._score = value
        self._display = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        diff = self._score - self._display
        if abs(diff) < 0.5:
            self._display = float(self._score)
            if self._timer:
                self._timer.stop()
        else:
            self._display += diff * 0.12
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy = self.width() / 2, self.height() / 2
        radius = 68.0
        pen_w = 11.0
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)

        bg_pen = QPen(QColor("#E2E8F0"), pen_w)
        bg_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(bg_pen)
        p.drawArc(rect, 0, 360 * 16)

        if self._display > 0:
            fg_pen = QPen(QColor(score_color(int(self._display))), pen_w)
            fg_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(fg_pen)
            span = int(self._display * 360 / 100) * 16
            p.drawArc(rect, 90 * 16, -span)

        font = QFont()
        font.setPixelSize(40)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#1E293B"))
        p.drawText(
            QRectF(rect.x(), rect.y() - 10, rect.width(), rect.height()),
            Qt.AlignmentFlag.AlignCenter,
            str(int(self._display)),
        )

        font.setPixelSize(13)
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor("#94A3B8"))
        p.drawText(
            QRectF(rect.x(), rect.y() + 24, rect.width(), rect.height()),
            Qt.AlignmentFlag.AlignCenter,
            "/ 100",
        )
        p.end()


# ---------------------------------------------------------------------------
# Impact card widget
# ---------------------------------------------------------------------------

class ImpactCard(QFrame):
    def __init__(self, impact: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        meta = IMPACT_META[impact]
        c, bg, label = meta["color"], meta["bg"], meta["label"]
        self.setStyleSheet(
            f"QFrame {{ background:{bg}; border:2px solid {c};"
            f" border-radius:10px; }}"
        )
        self.setFixedHeight(72)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(0)

        self._count = QLabel("0")
        self._count.setStyleSheet(
            f"color:{c}; font-size:26px; font-weight:bold; background:transparent;"
        )
        self._count.setAlignment(Qt.AlignmentFlag.AlignCenter)

        name = QLabel(label)
        name.setStyleSheet(
            f"color:{c}; font-size:11px; font-weight:600; background:transparent;"
        )
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self._count)
        layout.addWidget(name)

    def set_count(self, n: int) -> None:
        self._count.setText(str(n))


# ---------------------------------------------------------------------------
# Scan worker thread
# ---------------------------------------------------------------------------

class ScanThread(QThread):
    progress = pyqtSignal(str)
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        try:
            scanner = AccessibilityScanner()
            result = scanner.scan(self.url, progress=self.progress.emit)
            self.completed.emit(result)
        except Exception as exc:
            msg = str(exc)
            if "Executable doesn't exist" in msg or "browserType.launch" in msg:
                msg = (
                    "Failed to launch Playwright Chromium.\n"
                    "The app also tried local Google Chrome,\n"
                    "but it was not available.\n\n"
                    "Run in terminal:\n"
                    "  playwright install chromium\n\n"
                    f"Detail: {msg}"
                )
            self.failed.emit(msg)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._result: ScanResult | None = None
        self._thread: ScanThread | None = None
        self._build_ui()
        self._apply_icon()

    def _apply_icon(self) -> None:
        pm = QPixmap(64, 64)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#3B82F6"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(4, 4, 56, 56, 14, 14)
        p.setPen(QColor("white"))
        f = QFont()
        f.setPixelSize(38)
        f.setBold(True)
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "A")
        p.end()
        self.setWindowIcon(QIcon(pm))

    def _build_ui(self) -> None:
        self.setWindowTitle("Accessibility Web Scanner")
        self.resize(1220, 820)
        self.setMinimumSize(960, 640)

        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 8)
        root.setSpacing(10)

        # -- top bar --------------------------------------------------------
        top = QHBoxLayout()
        top.setSpacing(10)

        self._url = QLineEdit()
        self._url.setObjectName("urlInput")
        self._url.setPlaceholderText("Enter website URL (e.g. example.com)")
        self._url.returnPressed.connect(self._start_scan)
        top.addWidget(self._url, 1)

        self._scan_btn = QPushButton("Scan")
        self._scan_btn.setObjectName("scanBtn")
        self._scan_btn.clicked.connect(self._start_scan)
        top.addWidget(self._scan_btn)

        self._export_btn = QPushButton("Export HTML")
        self._export_btn.setObjectName("exportBtn")
        self._export_btn.setEnabled(False)
        self._export_btn.clicked.connect(self._export_report)
        top.addWidget(self._export_btn)

        root.addLayout(top)

        # -- progress -------------------------------------------------------
        self._progress = QProgressBar()
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(6)
        self._progress.setVisible(False)
        root.addWidget(self._progress)

        self._status_lbl = QLabel("")
        self._status_lbl.setObjectName("statusLabel")
        root.addWidget(self._status_lbl)

        # -- main splitter --------------------------------------------------
        hsplit = QSplitter(Qt.Orientation.Horizontal)

        # left: summary panel
        summary = QFrame()
        summary.setObjectName("summaryPanel")
        sl = QVBoxLayout(summary)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(12)

        title = QLabel("Accessibility Score")
        title.setObjectName("sectionTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sl.addWidget(title)

        self._gauge = ScoreGauge()
        sl.addWidget(self._gauge, 0, Qt.AlignmentFlag.AlignCenter)

        cards_grid = QGridLayout()
        cards_grid.setSpacing(8)
        self._cards: dict[str, ImpactCard] = {}
        for idx, key in enumerate(("critical", "serious", "moderate", "minor")):
            card = ImpactCard(key)
            self._cards[key] = card
            cards_grid.addWidget(card, idx // 2, idx % 2)
        sl.addLayout(cards_grid)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #E2E8F0;")
        sl.addWidget(sep)

        self._stats_lbl = QLabel(
            "Rules passed: —\nElements affected: —\nRules to review: —"
        )
        self._stats_lbl.setStyleSheet(
            "color:#64748B; font-size:12px; line-height:1.6;"
        )
        sl.addWidget(self._stats_lbl)

        self._screenshot_btn = QPushButton("View Screenshot")
        self._screenshot_btn.setObjectName("screenshotBtn")
        self._screenshot_btn.setEnabled(False)
        self._screenshot_btn.clicked.connect(self._show_screenshot)
        sl.addWidget(self._screenshot_btn)

        sl.addStretch()
        summary.setFixedWidth(280)
        hsplit.addWidget(summary)

        # right: violations + detail
        vsplit = QSplitter(Qt.Orientation.Vertical)

        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Rule", "Elements", "WCAG"])
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(True)
        self._tree.setColumnCount(3)
        header = self._tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.itemSelectionChanged.connect(self._on_item_selected)
        vsplit.addWidget(self._tree)

        self._detail = QTextBrowser()
        self._detail.setObjectName("detailBrowser")
        self._detail.setOpenExternalLinks(True)
        self._detail.setHtml(self._welcome_html())
        vsplit.addWidget(self._detail)

        vsplit.setSizes([420, 350])
        hsplit.addWidget(vsplit)
        root.addWidget(hsplit, 1)

        self.setStyleSheet(STYLE)

    @staticmethod
    def _welcome_html() -> str:
        return (
            '<div style="padding:40px; text-align:center;">'
            '<p style="font-size:52px; margin-bottom:0;">&#128270;</p>'
            '<h2 style="color:#1E293B; margin:8px 0 4px;">Accessibility Web Scanner</h2>'
            '<p style="color:#64748B;">Automated Web Accessibility Testing</p>'
            '<p style="color:#94A3B8; font-size:12px; margin-top:16px;">'
            "Enter a URL and click <b>Scan</b><br>"
            "to analyze WCAG compliance."
            "</p></div>"
        )

    # ---- scanning ---------------------------------------------------------

    def _start_scan(self) -> None:
        url = self._url.text().strip()
        if not url:
            QMessageBox.warning(self, "Error", "Please enter a website URL.")
            return

        self._scan_btn.setEnabled(False)
        self._export_btn.setEnabled(False)
        self._screenshot_btn.setEnabled(False)
        self._progress.setRange(0, 0)
        self._progress.setVisible(True)
        self._status_lbl.setText("Starting scan...")
        self._tree.clear()
        self._detail.setHtml(
            '<p style="color:#64748B; padding:20px;">Analysis in progress...</p>'
        )

        self._thread = ScanThread(url)
        self._thread.progress.connect(self._on_progress)
        self._thread.completed.connect(self._on_complete)
        self._thread.failed.connect(self._on_error)
        self._thread.start()

    def _on_progress(self, msg: str) -> None:
        self._status_lbl.setText(msg)

    def _on_complete(self, result: ScanResult) -> None:
        self._result = result
        self._progress.setVisible(False)
        self._export_btn.setEnabled(True)
        self._screenshot_btn.setEnabled(result.screenshot is not None)

        n = len(result.violations)
        self._status_lbl.setText(
            f"Scan completed at {result.timestamp:%H:%M:%S}  —  "
            f"{plural(n, 'violation found', 'violations found', 'violations found')}, "
            f"score {result.score}/100"
        )
        self._populate(result)

        # Anti-DDoS: 5-second cooldown before allowing another scan
        QTimer.singleShot(SCAN_COOLDOWN_MS, self._enable_scan_btn)

    def _enable_scan_btn(self) -> None:
        self._scan_btn.setEnabled(True)

    def _on_error(self, msg: str) -> None:
        self._progress.setVisible(False)
        self._scan_btn.setEnabled(True)
        self._status_lbl.setText("Scan failed.")
        QMessageBox.critical(self, "Scan Error", msg)

    # ---- populate results -------------------------------------------------

    def _populate(self, r: ScanResult) -> None:
        self._gauge.set_score(r.score)

        groups = r.violations_by_impact()
        for key, card in self._cards.items():
            card.set_count(len(groups[key]))

        self._stats_lbl.setText(
            f"Rules passed: {r.passes_count}\n"
            f"Elements affected: {r.total_affected_elements}\n"
            f"Rules to review: {r.incomplete_count}"
        )

        self._tree.clear()
        for impact in ("critical", "serious", "moderate", "minor"):
            viols = groups[impact]
            if not viols:
                continue
            meta = IMPACT_META[impact]
            total_el = sum(v.node_count for v in viols)

            group = QTreeWidgetItem()
            group.setText(
                0,
                f"{meta['label']} — "
                f"{plural(len(viols), 'rule', 'rules', 'rules')}, "
                f"{plural(total_el, 'element', 'elements', 'elements')}",
            )
            group.setForeground(0, QColor(meta["color"]))
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            self._tree.addTopLevelItem(group)

            for v in viols:
                child = QTreeWidgetItem(group)
                child.setText(0, v.help_text or v.rule_id)
                child.setText(1, str(v.node_count))
                wcag_str = ", ".join(v.wcag_criteria[:4]) or "best-practice"
                child.setText(2, wcag_str)
                child.setData(0, Qt.ItemDataRole.UserRole, v)

        self._tree.expandAll()

        if not r.violations:
            self._detail.setHtml(
                '<div style="padding:40px; text-align:center;">'
                '<p style="font-size:48px;">&#9989;</p>'
                '<h2 style="color:#16A34A;">No violations found!</h2>'
                '<p style="color:#64748B;">The page passed all checks.</p>'
                "</div>"
            )
        else:
            self._detail.setHtml(
                '<p style="color:#64748B; padding:20px;">'
                "Click a rule in the list to view details.</p>"
            )

    # ---- detail view ------------------------------------------------------

    def _on_item_selected(self) -> None:
        items = self._tree.selectedItems()
        if not items:
            return
        v = items[0].data(0, Qt.ItemDataRole.UserRole)
        if isinstance(v, Violation):
            self._show_detail(v)

    def _show_detail(self, v: Violation) -> None:
        meta = IMPACT_META.get(v.impact, IMPACT_META["minor"])
        wcag = ", ".join(v.wcag_criteria) or "best-practice"

        elements_html = ""
        for i, node in enumerate(v.nodes, 1):
            target = ", ".join(node.target) if node.target else "—"
            fix = html_mod.escape(node.failure_summary).replace("\n", "<br>")
            escaped = html_mod.escape(node.html)
            elements_html += (
                f'<table width="100%" cellpadding="10" '
                f'style="background-color:#F8FAFC; margin-bottom:10px;">'
                f"<tr><td>"
                f'<p style="margin:0 0 6px 0;"><b>#{i}</b> &nbsp; '
                f'<code style="color:#475569;">{html_mod.escape(target)}</code></p>'
                f'<pre style="background-color:#1E293B; color:#E2E8F0; '
                f'padding:10px; white-space:pre-wrap; font-size:12px;">'
                f"{escaped}</pre>"
                f'<p style="color:#64748B; font-size:12px; margin-top:6px;">'
                f"{fix}</p>"
                f"</td></tr></table>"
            )

        detail = (
            f'<h2 style="color:#1E293B; margin-bottom:4px;">'
            f"{html_mod.escape(v.rule_id)}</h2>"
            f'<p style="margin:4px 0 12px 0;">'
            f'<span style="color:{meta["color"]}; font-weight:bold;">'
            f'{meta["label"]}</span>'
            f'<span style="color:#94A3B8;"> &nbsp;|&nbsp; WCAG: {wcag}</span></p>'
            f"<p>{html_mod.escape(v.description)}</p>"
            f'<p style="margin:8px 0;">'
            f'<a href="{v.help_url}" style="color:#3B82F6;">'
            f"Rule documentation &#8599;</a></p>"
            f'<hr style="border:none; border-top:1px solid #E2E8F0; margin:14px 0;">'
            f'<h3 style="color:#1E293B; margin-bottom:10px;">'
            f"Affected elements ({v.node_count})</h3>"
            f"{elements_html}"
        )
        self._detail.setHtml(detail)

    # ---- screenshot -------------------------------------------------------

    def _show_screenshot(self) -> None:
        if not self._result or not self._result.screenshot:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Screenshot — {self._result.page_title or self._result.url}")
        dlg.resize(900, 640)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        lbl = QLabel()
        pm = QPixmap()
        pm.loadFromData(self._result.screenshot)
        lbl.setPixmap(pm)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll.setWidget(lbl)
        layout.addWidget(scroll)
        dlg.exec()

    # ---- export -----------------------------------------------------------

    def _export_report(self) -> None:
        if not self._result:
            return
        ts = self._result.timestamp.strftime("%Y%m%d_%H%M%S")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export report",
            f"a11y_report_{ts}.html",
            "HTML files (*.html)",
        )
        if not path:
            return
        content = generate_html_report(self._result)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        QMessageBox.information(
            self, "Export complete", f"Report saved:\n{path}"
        )

    def closeEvent(self, event) -> None:
        if self._thread and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(3000)
        event.accept()


# ---------------------------------------------------------------------------
# HTML report generator
# ---------------------------------------------------------------------------

def generate_html_report(r: ScanResult) -> str:
    sc = score_color(r.score)
    deg = r.score * 3.6
    groups = r.violations_by_impact()

    cards_html = ""
    for key in ("critical", "serious", "moderate", "minor"):
        meta = IMPACT_META[key]
        n = len(groups[key])
        cards_html += (
            f'<div style="background:{meta["bg"]}; border:2px solid {meta["color"]};'
            f' border-radius:12px; padding:20px; text-align:center;">'
            f'<div style="font-size:32px; font-weight:bold; color:{meta["color"]};">'
            f"{n}</div>"
            f'<div style="font-size:13px; color:{meta["color"]}; font-weight:600;">'
            f'{meta["label"]}</div></div>'
        )

    violations_html = ""
    for v in sorted(
        r.violations,
        key=lambda x: ["critical", "serious", "moderate", "minor"].index(
            x.impact if x.impact in IMPACT_META else "minor"
        ),
    ):
        meta = IMPACT_META.get(v.impact, IMPACT_META["minor"])
        wcag = ", ".join(v.wcag_criteria) or "best-practice"
        nodes_html = ""
        for i, nd in enumerate(v.nodes, 1):
            target = ", ".join(nd.target) if nd.target else "—"
            fix = html_mod.escape(nd.failure_summary).replace("\n", "<br>")
            nodes_html += (
                f'<div style="background:#F8FAFC; padding:14px; border-radius:8px;'
                f" border-left:4px solid {meta['color']}; margin-bottom:10px;\">"
                f"<p><strong>#{i}</strong> &nbsp;"
                f"<code style=\"background:#E2E8F0; padding:2px 8px;"
                f' border-radius:4px; font-size:12px;">'
                f"{html_mod.escape(target)}</code></p>"
                f'<pre style="background:#1E293B; color:#E2E8F0; padding:12px;'
                f" border-radius:6px; overflow-x:auto; white-space:pre-wrap;"
                f' font-size:12px; margin:8px 0;">'
                f"{html_mod.escape(nd.html)}</pre>"
                f'<p style="color:#64748B; font-size:12px; margin:0;">{fix}</p>'
                f"</div>"
            )
        violations_html += (
            f"<details style=\"background:white; border:1px solid #E2E8F0;"
            f' border-radius:10px; margin-bottom:12px;">'
            f"<summary style=\"padding:16px; cursor:pointer; font-weight:600;"
            f' font-size:14px; list-style:none;">'
            f'<span style="color:{meta["color"]};">[{meta["label"]}]</span> '
            f"{html_mod.escape(v.rule_id)} "
            f'<span style="color:#94A3B8; font-weight:normal;">'
            f"— {v.node_count} el. | {wcag}</span></summary>"
            f'<div style="padding:0 16px 16px;">'
            f"<p>{html_mod.escape(v.description)}</p>"
            f'<p><a href="{v.help_url}" style="color:#3B82F6;">'
            f"Documentation &#8599;</a></p>"
            f"<hr style=\"border:none; border-top:1px solid #E2E8F0;"
            f' margin:12px 0;">'
            f"{nodes_html}</div></details>"
        )

    screenshot_html = ""
    if r.screenshot:
        b64 = base64.b64encode(r.screenshot).decode()
        screenshot_html = (
            '<h2 style="margin-top:40px;">Page Screenshot</h2>'
            f'<img src="data:image/png;base64,{b64}" '
            f'style="max-width:100%; border-radius:10px;'
            f' border:1px solid #E2E8F0; margin-top:12px;">'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Accessibility Report — {html_mod.escape(r.page_title or r.url)}</title>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,
    'Helvetica Neue',Arial,sans-serif; background:#F1F5F9; color:#1E293B;
    line-height:1.6; }}
  .header {{ background:linear-gradient(135deg,#1E40AF,#3B82F6);
    color:white; padding:48px 24px; text-align:center; }}
  .header h1 {{ font-size:32px; margin-bottom:8px; }}
  .header p {{ opacity:.85; font-size:14px; }}
  .container {{ max-width:960px; margin:0 auto; padding:32px 20px; }}
  .score-section {{ text-align:center; margin-bottom:32px; }}
  .score-ring {{ width:140px; height:140px; border-radius:50%;
    background:conic-gradient({sc} 0deg,{sc} {deg}deg,#E2E8F0 {deg}deg);
    display:inline-flex; align-items:center; justify-content:center;
    position:relative; }}
  .score-ring::after {{ content:''; width:112px; height:112px;
    border-radius:50%; background:white; position:absolute; }}
  .score-val {{ position:relative; z-index:1; font-size:36px;
    font-weight:bold; color:{sc}; }}
  .cards {{ display:grid; grid-template-columns:repeat(4,1fr);
    gap:16px; margin-bottom:32px; }}
  h2 {{ font-size:20px; margin-bottom:16px; }}
  details summary::-webkit-details-marker {{ display:none; }}
  details summary::before {{ content:'\\25B6\\FE0F '; font-size:12px; }}
  details[open] summary::before {{ content:'\\25BC\\FE0F '; }}
  pre {{ tab-size:2; }}
  a {{ text-decoration:none; }}
  a:hover {{ text-decoration:underline; }}
  .footer {{ text-align:center; padding:32px; color:#94A3B8;
    font-size:12px; }}
</style>
</head>
<body>
<div class="header">
  <h1>Accessibility Web Scanner &mdash; Report</h1>
  <p>{html_mod.escape(r.url)} &nbsp;|&nbsp; {r.timestamp:%d.%m.%Y %H:%M:%S}
  &nbsp;|&nbsp; {html_mod.escape(r.page_title)}</p>
</div>
<div class="container">
  <div class="score-section">
    <div class="score-ring"><span class="score-val">{r.score}</span></div>
    <p style="margin-top:12px; color:#64748B;">
      Accessibility score &mdash;
      {plural(r.passes_count, 'rule passed', 'rules passed', 'rules passed')},
      {plural(len(r.violations), 'violation', 'violations', 'violations')}
    </p>
  </div>
  <div class="cards">{cards_html}</div>
  <h2>Violations found ({len(r.violations)})</h2>
  {violations_html}
  {screenshot_html}
</div>
<div class="footer">
  Generated by Accessibility Web Scanner &mdash; {r.timestamp:%d.%m.%Y %H:%M:%S}
</div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
