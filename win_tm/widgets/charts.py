"""Authentic Windows 11 Task Manager QPainter graphs, sparklines, and memory bar."""

from __future__ import annotations

import math
from typing import Sequence

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from win_tm.formatters import format_bytes
from win_tm.theme import ThemePalette


class RealTimeGraph(QWidget):
    """60-second area graph with Windows Task Manager grid, labels, and optional overlays."""

    doubleClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._values: list[float] = [0.0] * 60
        self._secondary: list[float] | None = None
        self._kernel: list[float] | None = None
        self._max_val: float = 100.0
        self._auto_scale: bool = False
        self._line_color = QColor("#1E9AE0")
        self._fill_color = QColor("#3C1E9AE0")
        self._kernel_color = QColor("#6E117DBB")
        self._grid_color = QColor("#301E9AE0")
        self._bg_color = QColor("#272727")
        self._text_color = QColor("#A0A0A0")
        self._top_left = ""
        self._top_right = "100%"
        self._bottom_left = "60 seconds"
        self._bottom_right = "0"
        self._dashed_secondary = True
        self._show_axis_labels = True
        self._compact = False
        self._grid_cols = 10
        self._grid_rows = 10

    def configure(
        self,
        *,
        line_color: str,
        fill_color: str,
        grid_color: str,
        bg_color: str,
        text_color: str,
        kernel_color: str | None = None,
        max_val: float = 100.0,
        auto_scale: bool = False,
        top_left: str = "",
        top_right: str = "100%",
        bottom_left: str = "60 seconds",
        bottom_right: str = "0",
        dashed_secondary: bool = True,
        show_axis_labels: bool = True,
        compact: bool = False,
        grid_cols: int = 10,
        grid_rows: int = 10,
    ) -> None:
        self._line_color = QColor(line_color)
        self._fill_color = QColor(fill_color)
        self._grid_color = QColor(grid_color)
        self._bg_color = QColor(bg_color)
        self._text_color = QColor(text_color)
        if kernel_color:
            self._kernel_color = QColor(kernel_color)
        self._max_val = max(1e-6, max_val)
        self._auto_scale = auto_scale
        self._top_left = top_left
        self._top_right = top_right
        self._bottom_left = bottom_left
        self._bottom_right = bottom_right
        self._dashed_secondary = dashed_secondary
        self._show_axis_labels = show_axis_labels
        self._compact = compact
        self._grid_cols = grid_cols
        self._grid_rows = grid_rows
        self.update()

    def set_data(
        self,
        values: Sequence[float],
        *,
        secondary: Sequence[float] | None = None,
        kernel: Sequence[float] | None = None,
        max_val: float | None = None,
        top_right: str | None = None,
        top_left: str | None = None,
    ) -> None:
        self._values = list(values) if values else [0.0] * 60
        self._secondary = list(secondary) if secondary is not None else None
        self._kernel = list(kernel) if kernel is not None else None
        if max_val is not None:
            self._max_val = max(1e-6, max_val)
        if top_right is not None:
            self._top_right = top_right
        if top_left is not None:
            self._top_left = top_left
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)

    def _build_series_paths(
        self, rect: QRectF, vals: list[float], max_v: float
    ) -> tuple[QPainterPath, QPainterPath]:
        n = len(vals)
        line_path = QPainterPath()
        fill_path = QPainterPath()
        if n < 2:
            return line_path, fill_path
        dx = rect.width() / float(n - 1)
        pts: list[QPointF] = []
        for i, v in enumerate(vals):
            ratio = max(0.0, min(1.0, v / max_v))
            x = rect.left() + i * dx
            y = rect.bottom() - ratio * rect.height()
            pts.append(QPointF(x, y))
        line_path.moveTo(pts[0])
        fill_path.moveTo(rect.left(), rect.bottom())
        fill_path.lineTo(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)
            fill_path.lineTo(pt)
        fill_path.lineTo(rect.right(), rect.bottom())
        fill_path.closeSubpath()
        return line_path, fill_path

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        top_pad = 20.0 if (self._show_axis_labels and not self._compact) else 2.0
        bot_pad = 18.0 if (self._show_axis_labels and not self._compact) else 2.0
        rect = QRectF(1.0, top_pad, max(10.0, w - 2.0), max(10.0, h - top_pad - bot_pad))

        # Labels outside graph box (matches Win11 Task Manager!)
        if self._show_axis_labels and not self._compact:
            font = QFont(self.font())
            font.setPointSize(9)
            p.setFont(font)
            p.setPen(self._text_color)
            if self._top_left:
                p.drawText(QRectF(0, 0, w * 0.6, top_pad - 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._top_left)
            if self._top_right:
                p.drawText(QRectF(w * 0.4, 0, w * 0.6, top_pad - 2), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._top_right)
            if self._bottom_left:
                p.drawText(QRectF(0, rect.bottom() + 2, w * 0.5, bot_pad), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._bottom_left)
            if self._bottom_right:
                p.drawText(QRectF(w * 0.5, rect.bottom() + 2, w * 0.5, bot_pad), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._bottom_right)

        # Graph background
        p.fillRect(rect, self._bg_color)

        # Grid lines
        grid_pen = QPen(self._grid_color, 1.0)
        p.setPen(grid_pen)
        cols = self._grid_cols
        rows = self._grid_rows
        for i in range(1, cols):
            x = rect.left() + (rect.width() * i) / cols
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        for j in range(1, rows):
            y = rect.top() + (rect.height() * j) / rows
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

        max_v = self._max_val
        if self._auto_scale:
            peak = max(self._values) if self._values else 0.0
            if self._secondary:
                peak = max(peak, max(self._secondary))
            max_v = max(max_v, peak * 1.15)

        p.save()
        p.setClipRect(rect)

        # Primary series
        line_path, fill_path = self._build_series_paths(rect, self._values, max_v)
        p.fillPath(fill_path, self._fill_color)

        # Optional kernel times overlay (slightly darker fill inside CPU graph)
        if self._kernel:
            k_line, k_fill = self._build_series_paths(rect, self._kernel, max_v)
            p.fillPath(k_fill, self._kernel_color)
            k_pen = QPen(self._line_color.darker(115), 1.0)
            p.setPen(k_pen)
            p.drawPath(k_line)

        # Primary line
        p.setPen(QPen(self._line_color, 1.6))
        p.drawPath(line_path)

        # Optional secondary dashed series (e.g., Network Send / Disk Write)
        if self._secondary:
            s_line, _s_fill = self._build_series_paths(rect, self._secondary, max_v)
            s_pen = QPen(self._line_color, 1.4)
            if self._dashed_secondary:
                s_pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(s_pen)
            p.drawPath(s_line)

        p.restore()

        # Crisp border matching accent line
        border_pen = QPen(self._line_color, 1.0)
        p.setPen(border_pen)
        p.drawRect(rect)

        # Optional compact overlay label (for 4-quadrant GPU & logical CPU boxes)
        if self._compact and self._top_left:
            font = QFont(self.font())
            font.setPointSize(8)
            p.setFont(font)
            p.setPen(self._text_color)
            p.drawText(
                rect.adjusted(4, 2, -4, -2),
                Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                self._top_left,
            )


class MiniSparkline(QWidget):
    """Compact live thumbnail graph shown inside Performance sidebar cards."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(64, 42)
        self._values: list[float] = [0.0] * 30
        self._secondary: list[float] | None = None
        self._max_val = 100.0
        self._line = QColor("#1E9AE0")
        self._fill = QColor("#381E9AE0")
        self._bg = QColor("#202020")

    def set_style(self, line: str, fill: str, bg: str) -> None:
        self._line = QColor(line)
        self._fill = QColor(fill)
        self._bg = QColor(bg)
        self.update()

    def set_data(self, values: Sequence[float], max_val: float = 100.0, secondary: Sequence[float] | None = None) -> None:
        self._values = list(values)[-30:] if values else [0.0] * 30
        self._secondary = list(secondary)[-30:] if secondary is not None else None
        self._max_val = max(1e-6, max_val)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.fillRect(rect, self._bg)

        n = len(self._values)
        if n >= 2:
            dx = rect.width() / float(n - 1)
            lp = QPainterPath()
            fp = QPainterPath()
            for i, v in enumerate(self._values):
                ratio = max(0.0, min(1.0, v / self._max_val))
                x = rect.left() + i * dx
                y = rect.bottom() - ratio * (rect.height() - 2)
                if i == 0:
                    lp.moveTo(x, y)
                    fp.moveTo(rect.left(), rect.bottom())
                    fp.lineTo(x, y)
                else:
                    lp.lineTo(x, y)
                    fp.lineTo(x, y)
            fp.lineTo(rect.right(), rect.bottom())
            fp.closeSubpath()
            p.fillPath(fp, self._fill)
            p.setPen(QPen(self._line, 1.2))
            p.drawPath(lp)

        if self._secondary and len(self._secondary) >= 2:
            dx = rect.width() / float(len(self._secondary) - 1)
            sp = QPainterPath()
            for i, v in enumerate(self._secondary):
                ratio = max(0.0, min(1.0, v / self._max_val))
                x = rect.left() + i * dx
                y = rect.bottom() - ratio * (rect.height() - 2)
                if i == 0:
                    sp.moveTo(x, y)
                else:
                    sp.lineTo(x, y)
            pen = QPen(self._line, 1.0, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawPath(sp)

        p.setPen(QPen(self._line, 0.9))
        p.drawRect(rect)


class DeviceCard(QWidget):
    """Selectable hardware card in the Performance left sub-sidebar."""

    clicked = pyqtSignal(str)

    def __init__(self, key: str, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._selected = False
        self._hovered = False
        self._bg_sel = QColor("#363636")
        self._bg_hov = QColor("#2F2F2F")
        self._border_sel = QColor("#4A4A4A")

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(62)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 10, 8)
        layout.setSpacing(10)

        self.spark = MiniSparkline()
        layout.addWidget(self.spark)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        self.title_lbl = QLabel(title)
        f = self.title_lbl.font()
        f.setPointSize(10)
        f.setBold(True)
        self.title_lbl.setFont(f)
        self.sub1_lbl = QLabel("")
        self.sub2_lbl = QLabel("")
        for lbl in (self.sub1_lbl, self.sub2_lbl):
            sf = lbl.font()
            sf.setPointSize(8)
            lbl.setFont(sf)
        text_col.addWidget(self.title_lbl)
        text_col.addWidget(self.sub1_lbl)
        text_col.addWidget(self.sub2_lbl)
        layout.addLayout(text_col, 1)

    def apply_palette(self, pal: ThemePalette, line: str, fill: str) -> None:
        self._bg_sel = QColor(pal.card_selected)
        self._bg_hov = QColor(pal.card_hover)
        self._border_sel = QColor(pal.border)
        self.spark.set_style(line, fill, pal.surface_bg)
        self.title_lbl.setStyleSheet(f"color: {pal.text_primary}; background: transparent;")
        self.sub1_lbl.setStyleSheet(f"color: {pal.text_secondary}; background: transparent;")
        self.sub2_lbl.setStyleSheet(f"color: {pal.text_muted}; background: transparent;")
        self.update()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.update()

    def set_text(self, title: str, sub1: str, sub2: str = "") -> None:
        self.title_lbl.setText(title)
        self.sub1_lbl.setText(sub1)
        self.sub2_lbl.setText(sub2)
        self.sub2_lbl.setVisible(bool(sub2))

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
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0)
        if self._selected:
            p.setBrush(self._bg_sel)
            p.setPen(QPen(self._border_sel, 1.0))
            p.drawRoundedRect(rect, 6, 6)
        elif self._hovered:
            p.setBrush(self._bg_hov)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(rect, 6, 6)


class LogicalCpuGrid(QWidget):
    """Grid of individual logical processor graphs (exact Windows Task Manager view)."""

    doubleClicked = pyqtSignal()

    def __init__(self, core_count: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(6)
        self._graphs: list[RealTimeGraph] = []
        self._rebuild(core_count)

    def _rebuild(self, n: int) -> None:
        for g in self._graphs:
            g.deleteLater()
        self._graphs.clear()
        cols = math.ceil(math.sqrt(max(1, n)))
        if n == 12:
            cols = 4
        elif n == 8:
            cols = 4
        elif n == 16:
            cols = 4
        elif n == 6:
            cols = 3
        elif n == 24:
            cols = 6
        for i in range(n):
            g = RealTimeGraph()
            g.setMinimumHeight(62)
            g.doubleClicked.connect(self.doubleClicked.emit)
            self._graphs.append(g)
            self._grid.addWidget(g, i // cols, i % cols)

    def apply_palette(self, pal: ThemePalette) -> None:
        for i, g in enumerate(self._graphs):
            g.configure(
                line_color=pal.cpu_line,
                fill_color=pal.cpu_fill,
                grid_color=pal.cpu_grid,
                bg_color=pal.surface_bg,
                text_color=pal.text_secondary,
                max_val=100.0,
                top_left=f"CPU {i}",
                show_axis_labels=False,
                compact=True,
                grid_cols=6,
                grid_rows=4,
            )

    def update_cores(self, histories: list[Sequence[float]], current: list[float]) -> None:
        if len(histories) != len(self._graphs) and histories:
            self._rebuild(len(histories))
        for i, g in enumerate(self._graphs):
            if i < len(histories):
                val = current[i] if i < len(current) else 0.0
                g.set_data(histories[i], max_val=100.0, top_left=f"CPU {i}  {val:.0f}%")


class MemoryCompositionBar(QWidget):
    """Windows Task Manager horizontal stacked memory composition bar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(52)
        self._total = 1
        self._in_use = 0
        self._buffers = 0
        self._cached = 0
        self._free = 1
        self._line = QColor("#A655D9")
        self._bg = QColor("#202020")
        self._text = QColor("#B8B8B8")
        self._in_use_color = QColor("#A655D988")
        self._buf_color = QColor("#A655D94A")
        self._cache_color = QColor("#6C7A8948")

    def apply_palette(self, pal: ThemePalette) -> None:
        self._line = QColor(pal.mem_line)
        self._bg = QColor(pal.surface_bg)
        self._text = QColor(pal.text_secondary)
        base = QColor(pal.mem_line)
        self._in_use_color = QColor(base.red(), base.green(), base.blue(), 170 if pal.is_dark else 135)
        self._buf_color = QColor(base.red(), base.green(), base.blue(), 95 if pal.is_dark else 75)
        self._cache_color = QColor(120, 140, 165, 90 if pal.is_dark else 75)
        self.update()

    def set_values(self, total: int, in_use: int, buffers: int, cached: int) -> None:
        self._total = max(1, total)
        self._in_use = max(0, min(in_use, self._total))
        self._buffers = max(0, min(buffers, self._total - self._in_use))
        self._cached = max(0, min(cached, self._total - self._in_use - self._buffers))
        self._free = max(0, self._total - self._in_use - self._buffers - self._cached)
        self.setToolTip(
            f"In use: {format_bytes(self._in_use)}\n"
            f"Modified / Buffers: {format_bytes(self._buffers)}\n"
            f"Standby / Cached: {format_bytes(self._cached)}\n"
            f"Free: {format_bytes(self._free)}"
        )
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        f = QFont(self.font())
        f.setPointSize(8)
        p.setFont(f)
        p.setPen(self._text)
        p.drawText(QRectF(0, 0, w, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Memory composition")

        bar = QRectF(1.0, 19.0, max(10.0, w - 2.0), 28.0)
        p.fillRect(bar, self._bg)

        x = bar.left()
        segments = [
            (self._in_use, self._in_use_color, "In use"),
            (self._buffers, self._buf_color, "Buffers"),
            (self._cached, self._cache_color, "Standby"),
        ]
        for val, color, _label in segments:
            if val <= 0:
                continue
            seg_w = (val / self._total) * bar.width()
            seg_rect = QRectF(x, bar.top(), seg_w, bar.height())
            p.fillRect(seg_rect, color)
            x += seg_w
            if x < bar.right() - 1:
                p.setPen(QPen(self._line, 1.0))
                p.drawLine(QPointF(x, bar.top()), QPointF(x, bar.bottom()))

        p.setPen(QPen(self._line, 1.0))
        p.drawRect(bar)
