"""Collapsible Windows 11 Fluent left navigation rail with vector icons."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from win_tm.theme import ThemePalette

NAV_ITEMS: list[tuple[str, str]] = [
    ("processes", "Processes"),
    ("performance", "Performance"),
    ("app_history", "App history"),
    ("startup", "Startup apps"),
    ("users", "Users"),
    ("details", "Details"),
    ("services", "Services"),
]


def _draw_nav_icon(p: QPainter, icon_id: str, rect: QRectF, color: QColor) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(color, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    cx, cy = rect.center().x(), rect.center().y()
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()

    if icon_id == "menu":
        for dy in (-4.5, 0.0, 4.5):
            p.drawLine(QPointF(x + 2, cy + dy), QPointF(x + w - 2, cy + dy))
    elif icon_id == "processes":
        p.drawRoundedRect(QRectF(x + 1.5, y + 2, w - 3, h - 4), 2, 2)
        p.drawLine(QPointF(x + 1.5, y + 6.5), QPointF(x + w - 1.5, y + 6.5))
        p.drawLine(QPointF(x + 6.5, y + 6.5), QPointF(x + 6.5, y + h - 2))
        p.drawLine(QPointF(x + 11.5, y + 6.5), QPointF(x + 11.5, y + h - 2))
        p.drawLine(QPointF(x + 1.5, y + 11), QPointF(x + w - 1.5, y + 11))
    elif icon_id == "performance":
        path = QPainterPath()
        path.moveTo(x + 1, cy + 1)
        path.lineTo(x + 5, cy + 1)
        path.lineTo(x + 7.5, y + 3)
        path.lineTo(x + 10.5, y + h - 3)
        path.lineTo(x + 13, cy - 1.5)
        path.lineTo(x + 14.5, cy + 1)
        path.lineTo(x + w - 1, cy + 1)
        p.drawPath(path)
    elif icon_id == "app_history":
        p.drawEllipse(QRectF(x + 2, y + 2, w - 4, h - 4))
        p.drawLine(QPointF(cx, cy), QPointF(cx, y + 5.2))
        p.drawLine(QPointF(cx, cy), QPointF(cx + 3.5, cy + 1.8))
    elif icon_id == "startup":
        # Speedometer gauge
        p.drawArc(QRectF(x + 1.5, y + 2.5, w - 3, h - 3), 0, 180 * 16)
        p.drawLine(QPointF(cx, cy + 2.5), QPointF(cx + 4.5, cy - 2.5))
        p.drawLine(QPointF(x + 2.5, cy + 3), QPointF(x + w - 2.5, cy + 3))
    elif icon_id == "users":
        p.drawEllipse(QRectF(cx - 3.2, y + 2.2, 6.4, 6.4))
        path = QPainterPath()
        path.moveTo(x + 2.8, y + h - 2.2)
        path.quadTo(cx, y + 9.2, x + w - 2.8, y + h - 2.2)
        p.drawPath(path)
    elif icon_id == "details":
        for i, dy in enumerate((-4.5, 0.0, 4.5)):
            p.drawPoint(QPointF(x + 2.8, cy + dy))
            p.drawLine(QPointF(x + 5.8, cy + dy), QPointF(x + w - 2, cy + dy))
    elif icon_id == "services":
        # Puzzle / cog-like service bars
        p.drawRoundedRect(QRectF(x + 2.5, y + 3, w - 5, 5), 1.2, 1.2)
        p.drawRoundedRect(QRectF(x + 2.5, y + 10, w - 5, 5), 1.2, 1.2)
        p.drawLine(QPointF(cx - 2.5, y + 8), QPointF(cx - 2.5, y + 10))
        p.drawLine(QPointF(cx + 2.5, y + 8), QPointF(cx + 2.5, y + 10))
    elif icon_id == "settings":
        import math
        p.drawEllipse(QRectF(cx - 3.0, cy - 3.0, 6.0, 6.0))
        for k in range(8):
            ang = math.radians(k * 45)
            p.drawLine(
                QPointF(cx + math.cos(ang) * 4.8, cy + math.sin(ang) * 4.8),
                QPointF(cx + math.cos(ang) * 6.8, cy + math.sin(ang) * 6.8),
            )
    p.restore()


class NavItemButton(QWidget):
    clicked = pyqtSignal(str)

    def __init__(self, key: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self.label = label
        self._expanded = True
        self._selected = False
        self._hovered = False
        self._pal: ThemePalette | None = None
        self.setFixedHeight(38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(label)

    def apply_palette(self, pal: ThemePalette) -> None:
        self._pal = pal
        self.update()

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self.update()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._pal is None:
            return
        pal = self._pal
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(4.0, 2.0, self.width() - 8.0, self.height() - 4.0)
        if self._selected:
            p.setBrush(QColor(pal.card_selected))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(rect, 5, 5)
            # Signature Windows 11 left vertical accent pill
            pill = QRectF(6.0, self.height() / 2.0 - 8.0, 3.0, 16.0)
            p.setBrush(QColor(pal.accent))
            p.drawRoundedRect(pill, 1.5, 1.5)
        elif self._hovered:
            p.setBrush(QColor(pal.card_hover))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(rect, 5, 5)

        icon_color = QColor(pal.accent if (self._selected and self.key != "menu") else pal.text_primary)
        icon_rect = QRectF(15.0, (self.height() - 18.0) / 2.0, 18.0, 18.0)
        _draw_nav_icon(p, self.key, icon_rect, icon_color)

        if self._expanded and self.key != "menu":
            font = QFont(self.font())
            font.setPointSize(10)
            font.setWeight(QFont.Weight.DemiBold if self._selected else QFont.Weight.Normal)
            p.setFont(font)
            p.setPen(QColor(pal.text_primary))
            text_rect = QRectF(44.0, 0.0, self.width() - 50.0, float(self.height()))
            p.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.label)


class SidebarNav(QWidget):
    """Windows 11 Task Manager left navigation rail."""

    tabSelected = pyqtSignal(str)
    toggled = pyqtSignal(bool)

    def __init__(self, expanded: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self._expanded = expanded
        self.buttons: dict[str, NavItemButton] = {}
        self.setFixedWidth(196 if expanded else 48)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 8)
        layout.setSpacing(2)

        self.menu_btn = NavItemButton("menu", "Toggle navigation")
        self.menu_btn.clicked.connect(lambda _k: self.toggle())
        layout.addWidget(self.menu_btn)

        layout.addSpacing(4)
        for key, label in NAV_ITEMS:
            btn = NavItemButton(key, label)
            btn.set_expanded(expanded)
            btn.clicked.connect(self._on_select)
            self.buttons[key] = btn
            layout.addWidget(btn)

        layout.addStretch(1)

        self.settings_btn = NavItemButton("settings", "Settings")
        self.settings_btn.set_expanded(expanded)
        self.settings_btn.clicked.connect(self._on_select)
        self.buttons["settings"] = self.settings_btn
        layout.addWidget(self.settings_btn)

    def _on_select(self, key: str) -> None:
        self.set_active(key)
        self.tabSelected.emit(key)

    def set_active(self, key: str) -> None:
        for k, btn in self.buttons.items():
            btn.set_selected(k == key)

    def toggle(self) -> None:
        self._expanded = not self._expanded
        self.setFixedWidth(196 if self._expanded else 48)
        for btn in self.buttons.values():
            btn.set_expanded(self._expanded)
        self.toggled.emit(self._expanded)

    def apply_palette(self, pal: ThemePalette) -> None:
        self.menu_btn.apply_palette(pal)
        for btn in self.buttons.values():
            btn.apply_palette(pal)
