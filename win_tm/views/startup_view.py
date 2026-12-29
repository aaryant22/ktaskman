"""Windows 11 Startup apps tab managing XDG autostart entries safely."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor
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

from win_tm.collectors.startup import (
    StartupApp,
    list_startup_apps,
    open_startup_location,
    set_startup_enabled,
)
from win_tm.theme import ThemePalette


class StartupView(QWidget):
    statusMessage = pyqtSignal(str)

    COLS = ["Name", "Description / Publisher", "Status", "Startup impact", "Command"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self._pal: ThemePalette | None = None
        self._apps: list[StartupApp] = []
        self._search = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 8)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        title = QLabel("Startup apps")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)

        self.toggle_btn = QPushButton("Disable")
        self.toggle_btn.setObjectName("toolbarBtn")
        self.toggle_btn.setEnabled(False)
        self.toggle_btn.clicked.connect(self._toggle_selected)
        bar.addWidget(self.toggle_btn)

        refresh_btn = QPushButton("↻  Refresh")
        refresh_btn.setObjectName("toolbarBtn")
        refresh_btn.clicked.connect(self.refresh)
        bar.addWidget(refresh_btn)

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
        self.tree.itemSelectionChanged.connect(self._on_sel)
        self.tree.header().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for i, w in enumerate([220, 220, 96, 118, 260]):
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
        self._apps = list_startup_apps()
        self._render()

    def _render(self) -> None:
        q = self._search
        pal = self._pal
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        for app in self._apps:
            if q and not (q in app.name.lower() or q in app.publisher.lower() or q in app.command.lower()):
                continue
            it = QTreeWidgetItem(self.tree)
            it.setText(0, app.name)
            it.setText(1, app.publisher)
            it.setText(2, "Enabled" if app.enabled else "Disabled")
            it.setText(3, app.impact)
            it.setText(4, app.command)
            it.setData(0, Qt.ItemDataRole.UserRole, app)
            if pal:
                it.setForeground(2, QBrush(QColor(pal.success if app.enabled else pal.text_muted)))
                if app.impact == "High":
                    it.setForeground(3, QBrush(QColor(pal.warning)))
                elif app.impact == "Low":
                    it.setForeground(3, QBrush(QColor(pal.success)))
        self.tree.setSortingEnabled(True)
        self._on_sel()

    def _selected_app(self) -> StartupApp | None:
        it = self.tree.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it else None

    def _on_sel(self) -> None:
        app = self._selected_app()
        self.toggle_btn.setEnabled(app is not None)
        if app:
            self.toggle_btn.setText("Disable" if app.enabled else "Enable")

    def _toggle_selected(self) -> None:
        app = self._selected_app()
        if not app:
            return
        ok, msg = set_startup_enabled(app, not app.enabled)
        self.statusMessage.emit(msg)
        if not ok:
            QMessageBox.warning(self, "Startup apps", msg)
        self.refresh()

    def _context_menu(self, pos) -> None:
        it = self.tree.itemAt(pos)
        if not it:
            return
        self.tree.setCurrentItem(it)
        app = self._selected_app()
        if not app:
            return
        menu = QMenu(self)
        t_act = QAction("Disable" if app.enabled else "Enable", self)
        t_act.triggered.connect(self._toggle_selected)
        menu.addAction(t_act)
        loc_act = QAction("Open file location", self)
        loc_act.triggered.connect(lambda: self.statusMessage.emit(open_startup_location(app)[1]))
        menu.addAction(loc_act)
        cp_act = QAction("Copy command", self)
        cp_act.triggered.connect(lambda: QApplication.clipboard().setText(app.command))
        menu.addAction(cp_act)
        menu.exec(self.tree.viewport().mapToGlobal(pos))
