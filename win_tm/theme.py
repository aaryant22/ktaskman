"""Windows 11 Fluent Design palettes, QSS stylesheet, and heat-map colors."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemePalette:
    is_dark: bool
    window_bg: str
    sidebar_bg: str
    surface_bg: str
    surface_alt: str
    card_bg: str
    card_hover: str
    card_selected: str
    border: str
    border_subtle: str
    header_bg: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_text: str
    danger: str
    success: str
    warning: str
    selection_bg: str
    selection_text: str
    group_bg: str
    search_bg: str
    button_bg: str
    button_hover: str
    button_pressed: str
    scrollbar_handle: str
    scrollbar_hover: str
    # Graph colors matching Windows 11 Task Manager
    cpu_line: str
    cpu_fill: str
    cpu_kernel_fill: str
    cpu_grid: str
    mem_line: str
    mem_fill: str
    mem_grid: str
    disk_line: str
    disk_fill: str
    disk_grid: str
    net_line: str
    net_fill: str
    net_grid: str
    gpu_line: str
    gpu_fill: str
    gpu_grid: str


DARK_PALETTE = ThemePalette(
    is_dark=True,
    window_bg="#1C1C1C",
    sidebar_bg="#1F1F1F",
    surface_bg="#272727",
    surface_alt="#232323",
    card_bg="#2B2B2B",
    card_hover="#333333",
    card_selected="#363636",
    border="#3A3A3A",
    border_subtle="#2F2F2F",
    header_bg="#202020",
    text_primary="#F5F5F5",
    text_secondary="#B8B8B8",
    text_muted="#8A8A8A",
    accent="#60CDFF",
    accent_hover="#72D4FF",
    accent_text="#000000",
    danger="#FF99A4",
    success="#6CCB5F",
    warning="#FCE100",
    selection_bg="#353E47",
    selection_text="#FFFFFF",
    group_bg="#242424",
    search_bg="#2D2D2D",
    button_bg="#323232",
    button_hover="#3C3C3C",
    button_pressed="#292929",
    scrollbar_handle="#555555",
    scrollbar_hover="#6E6E6E",
    cpu_line="#1E9AE0",
    cpu_fill="#3C1E9AE0",
    cpu_kernel_fill="#6E117DBB",
    cpu_grid="#301E9AE0",
    mem_line="#A655D9",
    mem_fill="#3CA655D9",
    mem_grid="#30A655D9",
    disk_line="#64B043",
    disk_fill="#3C64B043",
    disk_grid="#3064B043",
    net_line="#D9822B",
    net_fill="#38D9822B",
    net_grid="#30D9822B",
    gpu_line="#26A9E0",
    gpu_fill="#3826A9E0",
    gpu_grid="#3026A9E0",
)

LIGHT_PALETTE = ThemePalette(
    is_dark=False,
    window_bg="#F3F3F3",
    sidebar_bg="#F3F3F3",
    surface_bg="#FFFFFF",
    surface_alt="#FAFAFA",
    card_bg="#FFFFFF",
    card_hover="#F5F5F5",
    card_selected="#EAEAEA",
    border="#DCDCDC",
    border_subtle="#EBEBEB",
    header_bg="#F3F3F3",
    text_primary="#1A1A1A",
    text_secondary="#5C5C5C",
    text_muted="#7A7A7A",
    accent="#0067C0",
    accent_hover="#1878CC",
    accent_text="#FFFFFF",
    danger="#C42B1C",
    success="#0F7B0F",
    warning="#9D5D00",
    selection_bg="#CCE4F7",
    selection_text="#000000",
    group_bg="#F7F7F7",
    search_bg="#FFFFFF",
    button_bg="#FBFBFB",
    button_hover="#F0F0F0",
    button_pressed="#E5E5E5",
    scrollbar_handle="#BDBDBD",
    scrollbar_hover="#999999",
    cpu_line="#117DBB",
    cpu_fill="#26117DBB",
    cpu_kernel_fill="#4A117DBB",
    cpu_grid="#26117DBB",
    mem_line="#8B12AE",
    mem_fill="#248B12AE",
    mem_grid="#268B12AE",
    disk_line="#4D8F29",
    disk_fill="#244D8F29",
    disk_grid="#264D8F29",
    net_line="#A74F01",
    net_fill="#24A74F01",
    net_grid="#26A74F01",
    gpu_line="#117DBB",
    gpu_fill="#24117DBB",
    gpu_grid="#26117DBB",
)


def detect_system_dark() -> bool:
    """Detect whether KDE Plasma / Qt system palette is dark."""
    app = QApplication.instance()
    if app is not None:
        win_color = app.palette().color(QPalette.ColorRole.Window)
        if win_color.lightness() < 128:
            return True
    try:
        kdeglobals = Path.home() / ".config" / "kdeglobals"
        if kdeglobals.exists():
            text = kdeglobals.read_text(encoding="utf-8", errors="ignore")
            in_colors = False
            for line in text.splitlines():
                s = line.strip()
                if s.startswith("["):
                    in_colors = s == "[Colors:Window]"
                elif in_colors and s.startswith("BackgroundNormal="):
                    parts = s.split("=", 1)[1].split(",")
                    if len(parts) == 3:
                        r, g, b = (int(p) for p in parts)
                        return (0.299 * r + 0.587 * g + 0.114 * b) < 128
            if "Dark" in text and "ColorScheme=" in text:
                for line in text.splitlines():
                    if line.strip().startswith("ColorScheme=") and "dark" in line.lower():
                        return True
    except Exception:
        pass
    return True


def resolve_palette(theme_mode: str) -> ThemePalette:
    if theme_mode == "light":
        return LIGHT_PALETTE
    if theme_mode == "dark":
        return DARK_PALETTE
    return DARK_PALETTE if detect_system_dark() else LIGHT_PALETTE


def heatmap_color(percent: float, palette: ThemePalette) -> QColor:
    """Return Windows Task Manager style amber/orange cell tint."""
    p = max(0.0, min(100.0, percent))
    if palette.is_dark:
        if p < 1.0:
            return QColor(0, 0, 0, 0)
        if p < 10.0:
            return QColor(140, 108, 22, 42)
        if p < 25.0:
            return QColor(175, 128, 20, 68)
        if p < 50.0:
            return QColor(200, 130, 15, 96)
        if p < 75.0:
            return QColor(210, 110, 12, 122)
        return QColor(215, 86, 15, 148)
    else:
        if p < 1.0:
            return QColor(255, 255, 255, 0)
        if p < 10.0:
            return QColor(255, 244, 206, 200)
        if p < 25.0:
            return QColor(252, 232, 155, 210)
        if p < 50.0:
            return QColor(248, 210, 104, 215)
        if p < 75.0:
            return QColor(244, 180, 65, 220)
        return QColor(235, 140, 40, 225)


def build_stylesheet(p: ThemePalette) -> str:
    return f"""
    QMainWindow, QWidget#rootWindow {{
        background-color: {p.window_bg};
        color: {p.text_primary};
        font-family: "Segoe UI", "Noto Sans", "Inter", "Ubuntu", sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        color: {p.text_primary};
        font-family: "Segoe UI", "Noto Sans", "Inter", "Ubuntu", sans-serif;
    }}
    QWidget#headerBar {{
        background-color: {p.header_bg};
        border-bottom: 1px solid {p.border_subtle};
    }}
    QWidget#sidebar {{
        background-color: {p.sidebar_bg};
        border-right: 1px solid {p.border_subtle};
    }}
    QWidget#contentArea {{
        background-color: {p.surface_bg};
        border-top-left-radius: 8px;
    }}
    QWidget#pageContainer {{
        background-color: {p.surface_bg};
    }}
    QLabel#pageTitle {{
        font-size: 20px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel#sectionTitle {{
        font-size: 15px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel#mutedLabel {{
        color: {p.text_secondary};
        font-size: 12px;
    }}
    QLabel#metricValue {{
        font-size: 18px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel#metricLabel {{
        font-size: 11px;
        color: {p.text_secondary};
    }}
    QLabel#specValue {{
        font-size: 13px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel#specLabel {{
        font-size: 12px;
        color: {p.text_secondary};
    }}
    QLineEdit#searchBox {{
        background-color: {p.search_bg};
        border: 1px solid {p.border};
        border-bottom: 2px solid {p.border};
        border-radius: 4px;
        padding: 5px 10px 5px 28px;
        color: {p.text_primary};
        font-size: 12.5px;
        selection-background-color: {p.accent};
        selection-color: {p.accent_text};
    }}
    QLineEdit#searchBox:focus {{
        border-bottom: 2px solid {p.accent};
        background-color: {p.surface_bg};
    }}
    QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit {{
        background-color: {p.search_bg};
        border: 1px solid {p.border};
        border-radius: 4px;
        padding: 4px 8px;
        color: {p.text_primary};
        selection-background-color: {p.accent};
        selection-color: {p.accent_text};
    }}
    QLineEdit:focus, QComboBox:focus {{
        border-color: {p.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.card_bg};
        border: 1px solid {p.border};
        color: {p.text_primary};
        selection-background-color: {p.selection_bg};
        selection-color: {p.selection_text};
        outline: none;
    }}
    QPushButton {{
        background-color: {p.button_bg};
        border: 1px solid {p.border};
        border-radius: 4px;
        padding: 5px 12px;
        color: {p.text_primary};
        font-size: 12.5px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {p.button_hover};
    }}
    QPushButton:pressed {{
        background-color: {p.button_pressed};
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        background-color: {p.surface_alt};
        border-color: {p.border_subtle};
    }}
    QPushButton#toolbarBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 4px;
        padding: 5px 10px;
        font-size: 12.5px;
    }}
    QPushButton#toolbarBtn:hover {{
        background-color: {p.card_hover};
        border-color: {p.border_subtle};
    }}
    QPushButton#toolbarBtn:pressed {{
        background-color: {p.button_pressed};
    }}
    QPushButton#toolbarBtn:disabled {{
        color: {p.text_muted};
    }}
    QPushButton#accentBtn {{
        background-color: {p.accent};
        color: {p.accent_text};
        border: none;
        font-weight: 600;
    }}
    QPushButton#accentBtn:hover {{
        background-color: {p.accent_hover};
    }}
    QPushButton#linkBtn {{
        background-color: transparent;
        border: none;
        color: {p.accent};
        padding: 2px 4px;
        text-align: left;
    }}
    QPushButton#linkBtn:hover {{
        text-decoration: underline;
    }}
    QTreeView, QTreeWidget, QTableView, QTableWidget {{
        background-color: {p.surface_bg};
        alternate-background-color: {p.surface_alt};
        border: none;
        border-top: 1px solid {p.border_subtle};
        gridline-color: {p.border_subtle};
        outline: none;
        color: {p.text_primary};
        font-size: 12.5px;
        selection-background-color: {p.selection_bg};
        selection-color: {p.selection_text};
    }}
    QTreeView::item, QTreeWidget::item, QTableView::item, QTableWidget::item {{
        padding: 3px 6px;
        border-bottom: 1px solid {p.border_subtle};
    }}
    QTreeView::item:hover, QTreeWidget::item:hover, QTableView::item:hover, QTableWidget::item:hover {{
        background-color: {p.card_hover};
    }}
    QTreeView::item:selected, QTreeWidget::item:selected, QTableView::item:selected, QTableWidget::item:selected {{
        background-color: {p.selection_bg};
        color: {p.selection_text};
    }}
    QHeaderView {{
        background-color: {p.surface_bg};
        border: none;
    }}
    QHeaderView::section {{
        background-color: {p.surface_bg};
        color: {p.text_secondary};
        border: none;
        border-right: 1px solid {p.border_subtle};
        border-bottom: 1px solid {p.border};
        padding: 6px 8px;
        font-size: 12px;
        font-weight: 500;
    }}
    QHeaderView::section:hover {{
        background-color: {p.card_hover};
        color: {p.text_primary};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar_handle};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.scrollbar_handle};
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: none;
        width: 0px;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}
    QWidget#cardsHost {{
        background-color: {p.surface_bg};
    }}
    QFrame#settingsCard {{
        background-color: {p.card_bg};
        border: 1px solid {p.border_subtle};
        border-radius: 6px;
    }}
    QFrame#separator {{
        background-color: {p.border_subtle};
        max-height: 1px;
        min-height: 1px;
    }}
    QMenu {{
        background-color: {p.card_bg};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 4px;
        color: {p.text_primary};
    }}
    QMenu::item {{
        padding: 6px 24px 6px 12px;
        border-radius: 4px;
        font-size: 12.5px;
    }}
    QMenu::item:selected {{
        background-color: {p.card_hover};
    }}
    QMenu::item:disabled {{
        color: {p.text_muted};
    }}
    QMenu::separator {{
        height: 1px;
        background-color: {p.border_subtle};
        margin: 4px 8px;
    }}
    QDialog {{
        background-color: {p.window_bg};
        color: {p.text_primary};
    }}
    QCheckBox {{
        spacing: 8px;
        color: {p.text_primary};
    }}
    QToolTip {{
        background-color: {p.card_bg};
        color: {p.text_primary};
        border: 1px solid {p.border};
        padding: 4px 8px;
        border-radius: 4px;
    }}
    QStatusBar {{
        background-color: {p.window_bg};
        border-top: 1px solid {p.border_subtle};
        color: {p.text_secondary};
        font-size: 11.5px;
    }}
    QSplitter::handle {{
        background-color: {p.border_subtle};
        width: 1px;
    }}
    """
