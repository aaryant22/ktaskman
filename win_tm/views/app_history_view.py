"""Windows 11 App history tab tracking cumulative resource usage."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from win_tm.collectors.app_history import AppHistoryTracker
from win_tm.formatters import format_bytes, format_cpu_time
from win_tm.settings import AppSettings
from win_tm.theme import ThemePalette


class HistItem(QTreeWidgetItem):
    def __lt__(self, other: QTreeWidgetItem) -> bool:
        t = self.treeWidget()
        if t is None:
            return super().__lt__(other)
        c = t.sortColumn()
        v1 = self.data(c, Qt.ItemDataRole.UserRole)
        v2 = other.data(c, Qt.ItemDataRole.UserRole)
        if v1 is not None and v2 is not None:
            try:
                return v1 < v2
            except TypeError:
                pass
        return self.text(c).lower() < other.text(c).lower()


class AppHistoryView(QWidget):
    statusMessage = pyqtSignal(str)

    COLS = ["Name", "CPU time", "Disk read", "Disk write", "Peak memory", "Last seen"]

    def __init__(self, settings: AppSettings, tracker: AppHistoryTracker, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self.settings = settings
        self.tracker = tracker
        self._search = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        title = QLabel("App history")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)

        self.all_chk = QCheckBox("Show history for all processes")
        self.all_chk.setChecked(self.settings.show_all_history)
        self.all_chk.toggled.connect(self._toggle_all)
        bar.addWidget(self.all_chk)

        del_btn = QPushButton("🗑  Delete usage history")
        del_btn.setObjectName("toolbarBtn")
        del_btn.clicked.connect(self._clear_history)
        bar.addWidget(del_btn)
        layout.addLayout(bar)

        subtitle = QLabel("Resource usage recorded by Task Manager across sessions.")
        subtitle.setObjectName("mutedLabel")
        layout.addWidget(subtitle)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i, w in enumerate([280, 110, 110, 110, 120, 140]):
            self.tree.setColumnWidth(i, w)
        self.tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        layout.addWidget(self.tree, 1)

    def apply_palette(self, pal: ThemePalette) -> None:
        pass

    def set_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self.refresh()

    def _toggle_all(self, checked: bool) -> None:
        self.settings.show_all_history = checked
        self.settings.save()
        self.refresh()

    def _clear_history(self) -> None:
        res = QMessageBox.question(
            self, "Delete usage history",
            "Clear all recorded app usage history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            self.tracker.clear()
            self.refresh()
            self.statusMessage.emit("Usage history cleared.")

    def refresh(self) -> None:
        entries = self.tracker.list_entries(include_background=self.settings.show_all_history)
        q = self._search
        vscroll = self.tree.verticalScrollBar().value()
        sort_col = self.tree.sortColumn()
        sort_ord = self.tree.header().sortIndicatorOrder()

        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for e in entries:
            if q and q not in e.name.lower():
                continue
            it = HistItem(self.tree)
            it.setText(0, e.name)
            it.setData(0, Qt.ItemDataRole.UserRole, e.name.lower())

            it.setText(1, format_cpu_time(e.cpu_time_sec))
            it.setData(1, Qt.ItemDataRole.UserRole, e.cpu_time_sec)
            it.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(2, format_bytes(e.disk_read_bytes))
            it.setData(2, Qt.ItemDataRole.UserRole, e.disk_read_bytes)
            it.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(3, format_bytes(e.disk_write_bytes))
            it.setData(3, Qt.ItemDataRole.UserRole, e.disk_write_bytes)
            it.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(4, format_bytes(e.peak_memory_bytes))
            it.setData(4, Qt.ItemDataRole.UserRole, e.peak_memory_bytes)
            it.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(5, e.last_seen)
            it.setData(5, Qt.ItemDataRole.UserRole, e.last_seen)

        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(sort_col, sort_ord)
        self.tree.verticalScrollBar().setValue(vscroll)
