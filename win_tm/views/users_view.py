"""Windows 11 Users tab showing active sessions and their running processes."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont
from PyQt6.QtWidgets import (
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

from win_tm.collectors.processes import ProcessSnapshot, end_task
from win_tm.collectors.users import aggregate_users
from win_tm.formatters import format_disk_rate, format_mb
from win_tm.theme import ThemePalette, heatmap_color


class UsersView(QWidget):
    statusMessage = pyqtSignal(str)

    COLS = ["User", "Status", "CPU", "Memory", "Disk", "GPU"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self._pal: ThemePalette | None = None
        self._snapshot: ProcessSnapshot | None = None
        self._search = ""
        self._expanded_users: set[str] = set()
        self._initialized_expand = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        title = QLabel("Users")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)

        self.end_btn = QPushButton("⊗  End selected task")
        self.end_btn.setObjectName("toolbarBtn")
        self.end_btn.setEnabled(False)
        self.end_btn.clicked.connect(self._end_selected)
        bar.addWidget(self.end_btn)
        layout.addLayout(bar)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(False)
        self.tree.itemExpanded.connect(self._on_exp)
        self.tree.itemCollapsed.connect(self._on_col)
        self.tree.itemSelectionChanged.connect(self._on_sel)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i, w in enumerate([300, 140, 88, 110, 96, 80]):
            self.tree.setColumnWidth(i, w)
        layout.addWidget(self.tree, 1)

    def _on_exp(self, item: QTreeWidgetItem) -> None:
        u = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if u:
            self._expanded_users.add(u)

    def _on_col(self, item: QTreeWidgetItem) -> None:
        u = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if u:
            self._expanded_users.discard(u)

    def _on_sel(self) -> None:
        it = self.tree.currentItem()
        pid = it.data(0, Qt.ItemDataRole.UserRole + 1) if it else None
        self.end_btn.setEnabled(bool(pid))

    def apply_palette(self, pal: ThemePalette) -> None:
        self._pal = pal
        if self._snapshot:
            self.update_data(self._snapshot)

    def set_search(self, text: str) -> None:
        self._search = text.strip().lower()
        if self._snapshot:
            self.update_data(self._snapshot)

    def update_data(self, snap: ProcessSnapshot) -> None:
        self._snapshot = snap
        pal = self._pal
        if pal is None:
            return
        users = aggregate_users(snap)
        if not self._initialized_expand and users:
            self._expanded_users.add(users[0].username)
            self._initialized_expand = True

        vscroll = self.tree.verticalScrollBar().value()
        cur = self.tree.currentItem()
        cur_pid = cur.data(0, Qt.ItemDataRole.UserRole + 1) if cur else None

        self.tree.blockSignals(True)
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()

        bold = QFont(self.tree.font())
        bold.setBold(True)
        q = self._search
        to_sel: QTreeWidgetItem | None = None

        for u in users:
            procs = [p for p in u.processes if not q or q in p.name.lower() or q in u.username.lower() or q in str(p.pid)]
            if q and not procs and q not in u.username.lower():
                continue
            ui = QTreeWidgetItem(self.tree)
            ui.setText(0, f"{u.username}  ({len(u.processes)})")
            ui.setFont(0, bold)
            ui.setText(1, f"{u.status} • {u.session_info}")
            ui.setText(2, f"{min(100.0, u.cpu_percent):.1f}%")
            ui.setText(3, format_mb(u.memory_bytes, 1))
            ui.setText(4, format_disk_rate(u.disk_bps))
            ui.setText(5, f"{min(100.0, u.gpu_percent):.0f}%")
            for c in range(2, 6):
                ui.setTextAlignment(c, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            ui.setData(0, Qt.ItemDataRole.UserRole + 2, u.username)
            ui.setForeground(1, QBrush(QColor(pal.success)))
            for c in range(len(self.COLS)):
                ui.setBackground(c, QBrush(QColor(pal.group_bg)))

            # Show top 80 processes per user to keep UI snappy
            for p in procs[:80]:
                ci = QTreeWidgetItem(ui)
                ci.setText(0, f"{p.display_name}  ({p.pid})")
                ci.setText(1, p.status)
                ci.setText(2, f"{p.cpu_percent:.1f}%")
                ci.setText(3, format_mb(p.memory_bytes, 1))
                ci.setText(4, format_disk_rate(p.disk_read_bps + p.disk_write_bps))
                ci.setText(5, f"{p.gpu_percent:.0f}%")
                for c in range(2, 6):
                    ci.setTextAlignment(c, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                ci.setData(0, Qt.ItemDataRole.UserRole + 1, p.pid)
                hc = heatmap_color(p.cpu_percent, pal)
                if hc.alpha() > 0:
                    ci.setBackground(2, QBrush(hc))
                if cur_pid and p.pid == cur_pid:
                    to_sel = ci
            ui.setExpanded(u.username in self._expanded_users or bool(q))

        if to_sel:
            self.tree.setCurrentItem(to_sel)
        self.tree.verticalScrollBar().setValue(vscroll)
        self.tree.setUpdatesEnabled(True)
        self.tree.blockSignals(False)
        self._on_sel()

    def _end_selected(self) -> None:
        it = self.tree.currentItem()
        if not it:
            return
        pid = it.data(0, Qt.ItemDataRole.UserRole + 1)
        if not pid:
            return
        ok, msg = end_task(int(pid))
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "End task", msg)
