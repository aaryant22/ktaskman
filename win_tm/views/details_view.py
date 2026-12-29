"""Windows 11 Details tab: flat full-control table with Set Priority & Set Affinity."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from win_tm.collectors.processes import (
    ProcessEntry,
    ProcessSnapshot,
    end_task,
    kill_process_tree,
    open_file_location,
    set_efficiency_mode,
    set_priority,
    set_suspended,
)
from win_tm.formatters import format_bytes, format_cpu_time, format_mb
from win_tm.settings import AppSettings
from win_tm.theme import ThemePalette
from win_tm.widgets.dialogs import CpuAffinityDialog, ProcessPropertiesDialog


class DetailItem(QTreeWidgetItem):
    def __lt__(self, other: QTreeWidgetItem) -> bool:
        tree = self.treeWidget()
        if tree is None:
            return super().__lt__(other)
        col = tree.sortColumn()
        v1 = self.data(col, Qt.ItemDataRole.UserRole)
        v2 = other.data(col, Qt.ItemDataRole.UserRole)
        if v1 is not None and v2 is not None:
            try:
                return v1 < v2
            except TypeError:
                pass
        return self.text(col).lower() < other.text(col).lower()


class DetailsView(QWidget):
    """Flat Windows-style Details view with full Linux process controls."""

    requestRunTask = pyqtSignal()
    statusMessage = pyqtSignal(str)

    COLS = [
        "Name", "PID", "Status", "User name", "CPU",
        "CPU time", "Memory", "Threads", "Handles", "Nice",
        "I/O Read", "I/O Write", "Command line",
    ]

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self.settings = settings
        self._snapshot: ProcessSnapshot | None = None
        self._search = ""
        self._selected_pid: int | None = None
        self._sort_col = 4
        self._sort_order = Qt.SortOrder.DescendingOrder

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        title = QLabel("Details")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)

        run_btn = QPushButton("+  Run new task")
        run_btn.setObjectName("toolbarBtn")
        run_btn.clicked.connect(self.requestRunTask.emit)
        bar.addWidget(run_btn)

        self.end_btn = QPushButton("⊗  End task")
        self.end_btn.setObjectName("toolbarBtn")
        self.end_btn.setEnabled(False)
        self.end_btn.clicked.connect(lambda: self._end_selected(False))
        bar.addWidget(self.end_btn)

        self.eff_btn = QPushButton("🌿  Efficiency mode")
        self.eff_btn.setObjectName("toolbarBtn")
        self.eff_btn.setEnabled(False)
        self.eff_btn.clicked.connect(self._toggle_efficiency)
        bar.addWidget(self.eff_btn)

        layout.addLayout(bar)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemSelectionChanged.connect(self._on_sel_changed)
        self.tree.header().sortIndicatorChanged.connect(self._on_sort)
        self.tree.header().setSectionResizeMode(len(self.COLS) - 1, QHeaderView.ResizeMode.Stretch)
        widths = [180, 72, 88, 100, 68, 86, 98, 70, 70, 60, 88, 88, 220]
        for i, w in enumerate(widths):
            self.tree.setColumnWidth(i, w)
        self.tree.sortByColumn(self._sort_col, self._sort_order)
        layout.addWidget(self.tree, 1)

    def _on_sort(self, col: int, order: Qt.SortOrder) -> None:
        self._sort_col = col
        self._sort_order = order

    def _on_sel_changed(self) -> None:
        item = self.tree.currentItem()
        if item is None:
            self._selected_pid = None
            self.end_btn.setEnabled(False)
            self.eff_btn.setEnabled(False)
            return
        pid = item.data(1, Qt.ItemDataRole.UserRole)
        self._selected_pid = int(pid) if pid is not None else None
        self.end_btn.setEnabled(self._selected_pid is not None)
        self.eff_btn.setEnabled(self._selected_pid is not None)

    def apply_palette(self, pal: ThemePalette) -> None:
        pass

    def set_search(self, text: str) -> None:
        self._search = text.strip().lower()
        if self._snapshot:
            self.update_data(self._snapshot)

    def focus_pid(self, pid: int) -> None:
        self._selected_pid = pid
        if self._snapshot:
            self.update_data(self._snapshot)
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it and it.data(1, Qt.ItemDataRole.UserRole) == pid:
                self.tree.setCurrentItem(it)
                self.tree.scrollToItem(it)
                break

    def update_data(self, snap: ProcessSnapshot) -> None:
        self._snapshot = snap
        vscroll = self.tree.verticalScrollBar().value()
        prev_pid = self._selected_pid

        self.tree.blockSignals(True)
        self.tree.setSortingEnabled(False)
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()

        target: QTreeWidgetItem | None = None
        q = self._search
        for p in snap.processes:
            if q and not (
                q in p.name.lower()
                or q in str(p.pid)
                or q in p.username.lower()
                or q in p.cmdline.lower()
            ):
                continue
            it = DetailItem(self.tree)
            it.setText(0, p.name)
            it.setData(0, Qt.ItemDataRole.UserRole, p.name.lower())
            it.setData(0, Qt.ItemDataRole.UserRole + 3, p)

            it.setText(1, str(p.pid))
            it.setData(1, Qt.ItemDataRole.UserRole, p.pid)
            it.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(2, p.status)
            it.setData(2, Qt.ItemDataRole.UserRole, p.status.lower())

            it.setText(3, p.username)
            it.setData(3, Qt.ItemDataRole.UserRole, p.username.lower())

            it.setText(4, f"{p.cpu_percent:.1f}%")
            it.setData(4, Qt.ItemDataRole.UserRole, p.cpu_percent)
            it.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(5, format_cpu_time(p.cpu_time))
            it.setData(5, Qt.ItemDataRole.UserRole, p.cpu_time)
            it.setTextAlignment(5, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(6, format_mb(p.memory_bytes, 1))
            it.setData(6, Qt.ItemDataRole.UserRole, p.memory_bytes)
            it.setTextAlignment(6, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(7, str(p.threads))
            it.setData(7, Qt.ItemDataRole.UserRole, p.threads)
            it.setTextAlignment(7, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(8, str(p.handles) if p.handles else "—")
            it.setData(8, Qt.ItemDataRole.UserRole, p.handles)
            it.setTextAlignment(8, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(9, str(p.nice))
            it.setData(9, Qt.ItemDataRole.UserRole, p.nice)
            it.setTextAlignment(9, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(10, format_bytes(p.disk_read_total))
            it.setData(10, Qt.ItemDataRole.UserRole, p.disk_read_total)
            it.setTextAlignment(10, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            it.setText(11, format_bytes(p.disk_write_total))
            it.setData(11, Qt.ItemDataRole.UserRole, p.disk_write_total)
            it.setTextAlignment(11, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            cmd_txt = p.cmdline if self.settings.show_full_cmdline else p.cmdline[:140]
            it.setText(12, cmd_txt)
            it.setData(12, Qt.ItemDataRole.UserRole, p.cmdline.lower())

            if p.pid == prev_pid:
                target = it

        self.tree.sortByColumn(self._sort_col, self._sort_order)
        if target is not None:
            self.tree.setCurrentItem(target)
        self.tree.verticalScrollBar().setValue(vscroll)
        self.tree.setUpdatesEnabled(True)
        self.tree.blockSignals(False)
        self._on_sel_changed()

    def _selected_entry(self) -> ProcessEntry | None:
        item = self.tree.currentItem()
        if item is None:
            return None
        return item.data(0, Qt.ItemDataRole.UserRole + 3)

    def _end_selected(self, force: bool = False) -> None:
        entry = self._selected_entry()
        if not entry:
            return
        if self.settings.confirm_end_task and not force:
            res = QMessageBox.question(
                self, "End task", f"End \"{entry.name}\" (PID {entry.pid})?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if res != QMessageBox.StandardButton.Yes:
                return
        ok, msg = end_task(entry.pid, force=force)
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "End task", msg)

    def _toggle_efficiency(self) -> None:
        entry = self._selected_entry()
        if not entry:
            return
        ok, msg = set_efficiency_mode(entry.pid, not entry.efficiency_mode)
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "Efficiency mode", msg)

    def _context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if not item:
            return
        self.tree.setCurrentItem(item)
        entry = self._selected_entry()
        if not entry:
            return

        menu = QMenu(self)
        end_act = QAction("End task", self)
        end_act.triggered.connect(lambda: self._end_selected(False))
        menu.addAction(end_act)

        tree_act = QAction("End process tree", self)
        tree_act.triggered.connect(lambda: self._kill_tree(entry))
        menu.addAction(tree_act)

        kill_act = QAction("Force kill (SIGKILL)", self)
        kill_act.triggered.connect(lambda: self._end_selected(True))
        menu.addAction(kill_act)

        menu.addSeparator()
        eff_act = QAction("Efficiency mode", self)
        eff_act.setCheckable(True)
        eff_act.setChecked(entry.efficiency_mode)
        eff_act.triggered.connect(self._toggle_efficiency)
        menu.addAction(eff_act)

        susp_act = QAction("Resume" if entry.is_suspended else "Suspend", self)
        susp_act.triggered.connect(lambda: self.statusMessage.emit(set_suspended(entry.pid, not entry.is_suspended)[1]))
        menu.addAction(susp_act)

        prio_menu = menu.addMenu("Set priority")
        for label, nice_val in [
            ("Realtime (-20)", -20),
            ("High (-10)", -10),
            ("Above normal (-5)", -5),
            ("Normal (0)", 0),
            ("Below normal (+5)", 5),
            ("Low (+19)", 19),
        ]:
            a = QAction(label, self)
            a.setCheckable(True)
            a.setChecked(entry.nice == nice_val)
            a.triggered.connect(lambda _chk, nv=nice_val, pid=entry.pid: self._apply_priority(pid, nv))
            prio_menu.addAction(a)

        aff_act = QAction("Set affinity...", self)
        aff_act.triggered.connect(lambda: CpuAffinityDialog(entry.pid, entry.name, self).exec())
        menu.addAction(aff_act)

        menu.addSeparator()
        loc_act = QAction("Open file location", self)
        loc_act.triggered.connect(lambda: self.statusMessage.emit(open_file_location(entry.exe)[1]))
        menu.addAction(loc_act)

        copy_cmd = QAction("Copy command line", self)
        copy_cmd.triggered.connect(lambda: QApplication.clipboard().setText(entry.cmdline))
        menu.addAction(copy_cmd)

        props_act = QAction("Properties", self)
        props_act.triggered.connect(lambda: ProcessPropertiesDialog(entry, self).exec())
        menu.addAction(props_act)

        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _kill_tree(self, entry: ProcessEntry) -> None:
        res = QMessageBox.question(
            self, "End process tree",
            f"End \"{entry.name}\" (PID {entry.pid}) and all child processes?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res != QMessageBox.StandardButton.Yes:
            return
        ok, msg = kill_process_tree(entry.pid)
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "End process tree", msg)

    def _apply_priority(self, pid: int, nice_val: int) -> None:
        ok, msg = set_priority(pid, nice_val)
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "Set priority", msg)
