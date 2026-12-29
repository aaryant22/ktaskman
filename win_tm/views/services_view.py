"""Windows 11 Services tab backed by systemd (system + user units)."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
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

from win_tm.collectors.services import ServiceEntry, control_service, list_services
from win_tm.theme import ThemePalette
from win_tm.widgets.dialogs import ServiceDetailsDialog


class ServicesView(QWidget):
    statusMessage = pyqtSignal(str)

    COLS = ["Name", "PID", "Description", "Status", "Scope", "Boot state"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self._pal: ThemePalette | None = None
        self._services: list[ServiceEntry] = []
        self._search = ""
        self._warning = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        title = QLabel("Services")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)

        self.user_chk = QCheckBox("Include user services")
        self.user_chk.setChecked(True)
        self.user_chk.toggled.connect(self.refresh)
        bar.addWidget(self.user_chk)

        self.start_btn = QPushButton("▶  Start")
        self.start_btn.setObjectName("toolbarBtn")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(lambda: self._action("start"))
        bar.addWidget(self.start_btn)

        self.stop_btn = QPushButton("■  Stop")
        self.stop_btn.setObjectName("toolbarBtn")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(lambda: self._action("stop"))
        bar.addWidget(self.stop_btn)

        self.restart_btn = QPushButton("↻  Restart")
        self.restart_btn.setObjectName("toolbarBtn")
        self.restart_btn.setEnabled(False)
        self.restart_btn.clicked.connect(lambda: self._action("restart"))
        bar.addWidget(self.restart_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setObjectName("toolbarBtn")
        refresh_btn.clicked.connect(self.refresh)
        bar.addWidget(refresh_btn)

        layout.addLayout(bar)

        self.warn_lbl = QLabel("")
        self.warn_lbl.setObjectName("mutedLabel")
        self.warn_lbl.setVisible(False)
        layout.addWidget(self.warn_lbl)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemSelectionChanged.connect(self._on_sel)
        self.tree.itemDoubleClicked.connect(lambda _it, _c: self._open_details())
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for i, w in enumerate([230, 72, 320, 96, 80, 96]):
            self.tree.setColumnWidth(i, w)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        layout.addWidget(self.tree, 1)

        self.refresh()

    def apply_palette(self, pal: ThemePalette) -> None:
        self._pal = pal
        self._render()

    def set_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self._render()

    def refresh(self) -> None:
        self._services, self._warning = list_services(include_user=self.user_chk.isChecked())
        self.warn_lbl.setText(self._warning)
        self.warn_lbl.setVisible(bool(self._warning))
        self._render()

    def _render(self) -> None:
        q = self._search
        pal = self._pal
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for s in self._services:
            if q and not (q in s.name.lower() or q in s.description.lower() or q in s.status.lower()):
                continue
            it = QTreeWidgetItem(self.tree)
            it.setText(0, s.name)
            it.setText(1, str(s.pid) if s.pid else "")
            it.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it.setText(2, s.description)
            it.setText(3, s.status)
            it.setText(4, s.scope)
            it.setText(5, s.boot_state)
            it.setData(0, Qt.ItemDataRole.UserRole, s)
            if pal:
                if s.status == "Running":
                    it.setForeground(3, QBrush(QColor(pal.success)))
                elif s.status == "Failed":
                    it.setForeground(3, QBrush(QColor(pal.danger)))
                elif s.status in ("Stopped", "Unavailable"):
                    it.setForeground(3, QBrush(QColor(pal.text_muted)))
        self.tree.setSortingEnabled(True)
        self._on_sel()

    def _selected(self) -> ServiceEntry | None:
        it = self.tree.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it else None

    def _on_sel(self) -> None:
        s = self._selected()
        ok = s is not None and not self._warning
        self.start_btn.setEnabled(ok and s.status != "Running")
        self.stop_btn.setEnabled(ok and s.status == "Running")
        self.restart_btn.setEnabled(ok)

    def _action(self, act: str) -> None:
        s = self._selected()
        if not s:
            return
        ok, msg = control_service(s.name, s.scope, act)
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "Services", msg)
        self.refresh()

    def _open_details(self) -> None:
        s = self._selected()
        if not s:
            return
        ServiceDetailsDialog(s.name, s.scope, self).exec()

    def _context_menu(self, pos) -> None:
        it = self.tree.itemAt(pos)
        if not it:
            return
        self.tree.setCurrentItem(it)
        s = self._selected()
        if not s:
            return
        menu = QMenu(self)
        for label, act in (("Start", "start"), ("Stop", "stop"), ("Restart", "restart")):
            a = QAction(label, self)
            a.setEnabled(not self._warning)
            a.triggered.connect(lambda _c, action=act: self._action(action))
            menu.addAction(a)
        menu.addSeparator()
        det = QAction("Open details & logs...", self)
        det.triggered.connect(self._open_details)
        menu.addAction(det)
        cp = QAction("Copy unit name", self)
        cp.triggered.connect(lambda: QApplication.clipboard().setText(f"{s.name}.service"))
        menu.addAction(cp)
        menu.exec(self.tree.viewport().mapToGlobal(pos))
