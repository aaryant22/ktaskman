"""Windows 11 Processes tab: grouped Apps/Background/System tree with heat-map cells."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont, QIcon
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
    ProcessGroup,
    ProcessSnapshot,
    end_task,
    open_file_location,
    set_efficiency_mode,
    set_suspended,
)
from win_tm.formatters import format_disk_rate, format_mb
from win_tm.settings import AppSettings
from win_tm.theme import ThemePalette, heatmap_color
from win_tm.widgets.dialogs import ProcessPropertiesDialog


class SortableTreeItem(QTreeWidgetItem):
    """QTreeWidgetItem that sorts numerically using UserRole values per column."""

    def __lt__(self, other: QTreeWidgetItem) -> bool:
        tree = self.treeWidget()
        if tree is None:
            return super().__lt__(other)
        col = tree.sortColumn()
        # Keep top-level category headers pinned in Apps -> Background -> System order
        self_cat = self.data(0, Qt.ItemDataRole.UserRole + 10)
        other_cat = other.data(0, Qt.ItemDataRole.UserRole + 10)
        if self_cat is not None and other_cat is not None:
            ascending = tree.header().sortIndicatorOrder() == Qt.SortOrder.AscendingOrder
            return (self_cat < other_cat) if ascending else (self_cat > other_cat)

        v1 = self.data(col, Qt.ItemDataRole.UserRole)
        v2 = other.data(col, Qt.ItemDataRole.UserRole)
        if v1 is not None and v2 is not None:
            try:
                return v1 < v2
            except TypeError:
                pass
        return self.text(col).lower() < other.text(col).lower()


class ProcessesView(QWidget):
    """Grouped Windows 11 Processes page."""

    requestRunTask = pyqtSignal()
    requestGoToDetails = pyqtSignal(int)
    statusMessage = pyqtSignal(str)

    COLS = ["Name", "Status", "CPU", "Memory", "Disk", "GPU", "GPU engine"]

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self.settings = settings
        self._pal: ThemePalette | None = None
        self._snapshot: ProcessSnapshot | None = None
        self._search = ""
        self._expanded_keys: set[str] = {"__cat_app", "__cat_background", "__cat_system"}
        self._selected_key: str | None = None
        self._icon_cache: dict[str, QIcon] = {}
        self._sort_col = 2  # CPU
        self._sort_order = Qt.SortOrder.DescendingOrder

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        # Command bar (Windows 11 style)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        title = QLabel("Processes")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)

        self.run_btn = QPushButton("+  Run new task")
        self.run_btn.setObjectName("toolbarBtn")
        self.run_btn.clicked.connect(self.requestRunTask.emit)
        bar.addWidget(self.run_btn)

        self.eff_btn = QPushButton("🌿  Efficiency mode")
        self.eff_btn.setObjectName("toolbarBtn")
        self.eff_btn.setEnabled(False)
        self.eff_btn.clicked.connect(self._toggle_efficiency)
        bar.addWidget(self.eff_btn)

        self.end_btn = QPushButton("⊗  End task")
        self.end_btn.setObjectName("toolbarBtn")
        self.end_btn.setEnabled(False)
        self.end_btn.clicked.connect(lambda: self._end_selected(force=False))
        bar.addWidget(self.end_btn)

        layout.addLayout(bar)

        # Process tree
        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setIndentation(18)
        self.tree.setSortingEnabled(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemExpanded.connect(self._on_expanded)
        self.tree.itemCollapsed.connect(self._on_collapsed)
        self.tree.sortByColumn(self._sort_col, self._sort_order)

        hdr = self.tree.header()
        hdr.setDefaultAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 118)
        self.tree.setColumnWidth(2, 78)
        self.tree.setColumnWidth(3, 102)
        self.tree.setColumnWidth(4, 92)
        self.tree.setColumnWidth(5, 72)
        self.tree.setColumnWidth(6, 100)
        hdr.setSectionsClickable(True)
        hdr.sortIndicatorChanged.connect(self._on_sort_changed)
        # Left-align Name & Status header labels
        self.tree.headerItem().setTextAlignment(0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.tree.headerItem().setTextAlignment(1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.tree.headerItem().setTextAlignment(6, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self.tree, 1)

    def _on_sort_changed(self, col: int, order: Qt.SortOrder) -> None:
        self._sort_col = col
        self._sort_order = order

    def _on_expanded(self, item: QTreeWidgetItem) -> None:
        k = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if k:
            self._expanded_keys.add(str(k))

    def _on_collapsed(self, item: QTreeWidgetItem) -> None:
        k = item.data(0, Qt.ItemDataRole.UserRole + 2)
        if k:
            self._expanded_keys.discard(str(k))

    def _on_selection_changed(self) -> None:
        item = self.tree.currentItem()
        if item is None:
            self._selected_key = None
            self.end_btn.setEnabled(False)
            self.eff_btn.setEnabled(False)
            return
        pid = item.data(0, Qt.ItemDataRole.UserRole + 1)
        self._selected_key = item.data(0, Qt.ItemDataRole.UserRole + 2)
        valid = bool(pid)
        self.end_btn.setEnabled(valid)
        self.eff_btn.setEnabled(valid)

    def _get_icon(self, hint: str, category: str) -> QIcon:
        if hint in self._icon_cache:
            return self._icon_cache[hint]
        icon = QIcon.fromTheme(hint)
        if icon.isNull():
            fallback = {
                "app": "application-x-executable",
                "background": "preferences-system",
                "system": "system-run",
            }.get(category, "application-x-executable")
            icon = QIcon.fromTheme(fallback)
        self._icon_cache[hint] = icon
        return icon

    def apply_palette(self, pal: ThemePalette) -> None:
        self._pal = pal
        if self._snapshot:
            self.update_data(self._snapshot)

    def set_search(self, text: str) -> None:
        self._search = text.strip().lower()
        if self._snapshot:
            self.update_data(self._snapshot)

    def _matches(self, g: ProcessGroup) -> bool:
        if not self._search:
            return True
        if self._search in g.display_name.lower():
            return True
        for p in g.processes:
            if (
                self._search in p.name.lower()
                or self._search in str(p.pid)
                or self._search in p.cmdline.lower()
            ):
                return True
        return False

    def update_data(self, snap: ProcessSnapshot) -> None:
        self._snapshot = snap
        pal = self._pal
        if pal is None:
            return

        # Update column headers with live totals (classic Windows Task Manager feature!)
        hdr = self.tree.headerItem()
        hdr.setText(2, f"{snap.total_cpu_pct:.0f}%\nCPU")
        hdr.setText(3, f"{snap.total_mem_pct:.0f}%\nMemory")
        total_disk_bps = sum(p.disk_read_bps + p.disk_write_bps for p in snap.processes)
        hdr.setText(4, f"{format_disk_rate(total_disk_bps)}\nDisk")
        hdr.setText(5, f"{snap.total_gpu_pct:.0f}%\nGPU")

        vscroll = self.tree.verticalScrollBar().value()
        prev_sel = self._selected_key

        self.tree.blockSignals(True)
        self.tree.setSortingEnabled(False)
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()

        cat_defs = [
            (0, "__cat_app", "Apps", [g for g in snap.apps if self._matches(g)]),
            (1, "__cat_background", "Background processes", [g for g in snap.background if self._matches(g)]),
            (2, "__cat_system", "System processes", [g for g in snap.system if self._matches(g)]),
        ]

        to_select: QTreeWidgetItem | None = None
        bold_font = QFont(self.tree.font())
        bold_font.setBold(True)
        group_bg = QBrush(QColor(pal.group_bg))
        group_fg = QBrush(QColor(pal.accent if pal.is_dark else pal.accent))
        muted_fg = QBrush(QColor(pal.text_secondary))
        eff_fg = QBrush(QColor(pal.success))
        susp_fg = QBrush(QColor(pal.warning))

        for order_idx, cat_key, cat_title, groups in cat_defs:
            if not groups and self._search:
                continue
            cat_item = SortableTreeItem(self.tree)
            cat_item.setText(0, f"{cat_title} ({len(groups)})")
            cat_item.setFont(0, bold_font)
            cat_item.setData(0, Qt.ItemDataRole.UserRole + 2, cat_key)
            cat_item.setData(0, Qt.ItemDataRole.UserRole + 10, order_idx)
            for col in range(len(self.COLS)):
                cat_item.setBackground(col, group_bg)
                cat_item.setForeground(col, group_fg if col == 0 else muted_fg)
            cat_item.setFlags(Qt.ItemFlag.ItemIsEnabled)

            for g in groups:
                g_key = f"grp:{g.category}:{g.key}"
                label = g.display_name
                if len(g.processes) > 1:
                    label = f"{g.display_name} ({len(g.processes)})"
                gi = SortableTreeItem(cat_item)
                gi.setText(0, label)
                gi.setIcon(0, self._get_icon(g.icon_hint, g.category))
                gi.setData(0, Qt.ItemDataRole.UserRole, g.display_name.lower())
                gi.setData(0, Qt.ItemDataRole.UserRole + 1, g.primary_pid)
                gi.setData(0, Qt.ItemDataRole.UserRole + 2, g_key)
                gi.setData(0, Qt.ItemDataRole.UserRole + 3, g.processes[0] if len(g.processes) == 1 else self._find_pid(g.primary_pid))

                status_txt = ""
                if g.is_suspended:
                    status_txt = "Suspended"
                    gi.setForeground(1, susp_fg)
                elif g.efficiency_mode:
                    status_txt = "🌿 Efficiency mode"
                    gi.setForeground(1, eff_fg)
                gi.setText(1, status_txt)
                gi.setData(1, Qt.ItemDataRole.UserRole, status_txt.lower())

                self._fill_metric_cells(gi, g.cpu_percent, g.memory_bytes, g.memory_percent, g.disk_bps, g.gpu_percent, g.gpu_engine, pal)

                if g_key == prev_sel:
                    to_select = gi

                # Add child processes when group has > 1 process
                if len(g.processes) > 1:
                    for pr in g.processes:
                        ckey = f"pid:{pr.pid}"
                        ci = SortableTreeItem(gi)
                        ci.setText(0, f"{pr.name}  ({pr.pid})")
                        ci.setForeground(0, QBrush(QColor(pal.text_secondary)))
                        ci.setData(0, Qt.ItemDataRole.UserRole, pr.name.lower())
                        ci.setData(0, Qt.ItemDataRole.UserRole + 1, pr.pid)
                        ci.setData(0, Qt.ItemDataRole.UserRole + 2, ckey)
                        ci.setData(0, Qt.ItemDataRole.UserRole + 3, pr)
                        st = ""
                        if pr.is_suspended:
                            st = "Suspended"
                            ci.setForeground(1, susp_fg)
                        elif pr.efficiency_mode:
                            st = "🌿 Efficiency mode"
                            ci.setForeground(1, eff_fg)
                        ci.setText(1, st)
                        ci.setData(1, Qt.ItemDataRole.UserRole, st.lower())
                        self._fill_metric_cells(
                            ci, pr.cpu_percent, pr.memory_bytes, pr.memory_percent,
                            pr.disk_read_bps + pr.disk_write_bps, pr.gpu_percent, pr.gpu_engine, pal
                        )
                        if ckey == prev_sel:
                            to_select = ci
                    gi.setExpanded(g_key in self._expanded_keys or bool(self._search))

            cat_item.setExpanded(cat_key in self._expanded_keys or bool(self._search))

        self.tree.sortByColumn(self._sort_col, self._sort_order)
        if to_select is not None:
            self.tree.setCurrentItem(to_select)
        self.tree.verticalScrollBar().setValue(vscroll)
        self.tree.setUpdatesEnabled(True)
        self.tree.blockSignals(False)
        self._on_selection_changed()

    def _fill_metric_cells(
        self,
        item: QTreeWidgetItem,
        cpu: float,
        mem_bytes: int,
        mem_pct: float,
        disk_bps: float,
        gpu: float,
        gpu_eng: str,
        pal: ThemePalette,
    ) -> None:
        item.setText(2, f"{cpu:.1f}%")
        item.setData(2, Qt.ItemDataRole.UserRole, cpu)
        item.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        if self.settings.memory_as_percent:
            item.setText(3, f"{mem_pct:.1f}%")
        else:
            item.setText(3, format_mb(mem_bytes, 1))
        item.setData(3, Qt.ItemDataRole.UserRole, mem_bytes)
        item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        item.setText(4, format_disk_rate(disk_bps))
        item.setData(4, Qt.ItemDataRole.UserRole, disk_bps)
        item.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        item.setText(5, f"{gpu:.0f}%" if gpu > 0 else "0%")
        item.setData(5, Qt.ItemDataRole.UserRole, gpu)
        item.setTextAlignment(5, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        item.setText(6, gpu_eng)
        item.setData(6, Qt.ItemDataRole.UserRole, gpu_eng.lower())

        if self.settings.heatmap_enabled:
            c_cpu = heatmap_color(cpu, pal)
            if c_cpu.alpha() > 0:
                item.setBackground(2, QBrush(c_cpu))
            c_mem = heatmap_color(mem_pct * 2.0, pal)
            if c_mem.alpha() > 0:
                item.setBackground(3, QBrush(c_mem))
            disk_pct = min(100.0, (disk_bps / (50 * 1024 * 1024)) * 100.0)
            c_dsk = heatmap_color(disk_pct, pal)
            if c_dsk.alpha() > 0:
                item.setBackground(4, QBrush(c_dsk))
            c_gpu = heatmap_color(gpu, pal)
            if c_gpu.alpha() > 0:
                item.setBackground(5, QBrush(c_gpu))

    def _find_pid(self, pid: int) -> ProcessEntry | None:
        if not self._snapshot:
            return None
        for p in self._snapshot.processes:
            if p.pid == pid:
                return p
        return None

    def _selected_entry(self) -> ProcessEntry | None:
        item = self.tree.currentItem()
        if item is None:
            return None
        entry = item.data(0, Qt.ItemDataRole.UserRole + 3)
        if isinstance(entry, ProcessEntry):
            return entry
        pid = item.data(0, Qt.ItemDataRole.UserRole + 1)
        return self._find_pid(int(pid)) if pid else None

    def _end_selected(self, force: bool = False) -> None:
        entry = self._selected_entry()
        if not entry:
            return
        if self.settings.confirm_end_task and not force:
            res = QMessageBox.question(
                self,
                "End task",
                f"End \"{entry.display_name}\" (PID {entry.pid})?",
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
        if item is None:
            return
        self.tree.setCurrentItem(item)
        entry = self._selected_entry()
        if not entry:
            return

        menu = QMenu(self)
        if item.childCount() > 0:
            exp_act = QAction("Collapse" if item.isExpanded() else "Expand", self)
            exp_act.triggered.connect(lambda: item.setExpanded(not item.isExpanded()))
            menu.addAction(exp_act)
            menu.addSeparator()

        end_act = QAction("End task", self)
        end_act.triggered.connect(lambda: self._end_selected(force=False))
        menu.addAction(end_act)

        kill_act = QAction("Force kill (SIGKILL)", self)
        kill_act.triggered.connect(lambda: self._end_selected(force=True))
        menu.addAction(kill_act)

        eff_act = QAction("Efficiency mode", self)
        eff_act.setCheckable(True)
        eff_act.setChecked(entry.efficiency_mode)
        eff_act.triggered.connect(self._toggle_efficiency)
        menu.addAction(eff_act)

        susp_act = QAction("Resume process" if entry.is_suspended else "Suspend process", self)
        susp_act.triggered.connect(lambda: self.statusMessage.emit(set_suspended(entry.pid, not entry.is_suspended)[1]))
        menu.addAction(susp_act)

        menu.addSeparator()
        mem_act = QAction("Show Memory as percentage", self)
        mem_act.setCheckable(True)
        mem_act.setChecked(self.settings.memory_as_percent)
        mem_act.triggered.connect(self._toggle_mem_pct)
        menu.addAction(mem_act)

        loc_act = QAction("Open file location", self)
        loc_act.triggered.connect(lambda: self.statusMessage.emit(open_file_location(entry.exe)[1]))
        menu.addAction(loc_act)

        det_act = QAction("Go to details", self)
        det_act.triggered.connect(lambda: self.requestGoToDetails.emit(entry.pid))
        menu.addAction(det_act)

        copy_act = QAction(f"Copy PID ({entry.pid})", self)
        copy_act.triggered.connect(lambda: QApplication.clipboard().setText(str(entry.pid)))
        menu.addAction(copy_act)

        props_act = QAction("Properties", self)
        props_act.triggered.connect(lambda: ProcessPropertiesDialog(entry, self).exec())
        menu.addAction(props_act)

        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _toggle_mem_pct(self, checked: bool) -> None:
        self.settings.memory_as_percent = checked
        self.settings.save()
        if self._snapshot:
            self.update_data(self._snapshot)
