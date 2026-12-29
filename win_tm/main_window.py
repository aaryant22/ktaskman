"""Main window coordinating sidebar, top search bar, worker thread, and all views."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from win_tm import __app_name__
from win_tm.collectors.app_history import AppHistoryTracker
from win_tm.collectors.processes import ProcessCollector, ProcessSnapshot
from win_tm.collectors.system_metrics import SystemMetricsCollector, SystemSnapshot
from win_tm.settings import AppSettings
from win_tm.theme import ThemePalette, build_stylesheet, resolve_palette
from win_tm.views.app_history_view import AppHistoryView
from win_tm.views.details_view import DetailsView
from win_tm.views.performance_view import PerformanceView
from win_tm.views.processes_view import ProcessesView
from win_tm.views.services_view import ServicesView
from win_tm.views.settings_view import SettingsView
from win_tm.views.startup_view import StartupView
from win_tm.views.users_view import UsersView
from win_tm.widgets.dialogs import RunNewTaskDialog
from win_tm.widgets.sidebar import SidebarNav

ICON_PATH = Path(__file__).resolve().parent.parent / "assets" / "icon.svg"


class TelemetryWorker(QObject):
    """Runs hardware & process collection off the GUI thread."""

    updated = pyqtSignal(object, object)  # (SystemSnapshot, ProcessSnapshot)

    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._sys = SystemMetricsCollector()
        self._proc = ProcessCollector()

    def trigger_refresh(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def run(self) -> None:
        # Initial quick sample so UI fills immediately
        while not self._stop.is_set():
            interval_ms = self.settings.interval_ms()
            if interval_ms == 0:
                self._wake.wait(timeout=0.3)
                if self._stop.is_set():
                    break
                if not self._wake.is_set():
                    continue
                self._wake.clear()
            else:
                self._wake.clear()

            t0 = time.monotonic()
            try:
                sys_snap = self._sys.sample()
                proc_snap = self._proc.sample()
                self.updated.emit(sys_snap, proc_snap)
            except Exception:
                pass

            if self._stop.is_set():
                break
            interval_ms = self.settings.interval_ms()
            if interval_ms == 0:
                continue
            elapsed = time.monotonic() - t0
            wait_s = max(0.05, (interval_ms / 1000.0) - elapsed)
            self._wake.wait(timeout=wait_s)


def _make_search_icon(color: str) -> QIcon:
    pm = QPixmap(16, 16)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(QPen(QColor(color), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawEllipse(QRectF(2.5, 2.5, 8.0, 8.0))
    p.drawLine(QPointF(9.3, 9.3), QPointF(13.5, 13.5))
    p.end()
    return QIcon(pm)


def _make_app_icon() -> QIcon:
    if ICON_PATH.exists():
        ic = QIcon(str(ICON_PATH))
        if not ic.isNull():
            return ic
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor("#117DBB"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(2, 4, 28, 24), 5, 5)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    path = QPainterPath()
    path.moveTo(6, 17)
    path.lineTo(11, 17)
    path.lineTo(14, 10)
    path.lineTo(18, 22)
    path.lineTo(21, 14)
    path.lineTo(23, 17)
    path.lineTo(26, 17)
    p.drawPath(path)
    p.end()
    return QIcon(pm)


class TaskManagerWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.history_tracker = AppHistoryTracker()
        self._palette: ThemePalette = resolve_palette(settings.theme)
        self._last_sys: SystemSnapshot | None = None
        self._last_proc: ProcessSnapshot | None = None
        self._current_tab = settings.default_tab

        self.setWindowTitle(__app_name__)
        self.setWindowIcon(_make_app_icon())
        self.resize(settings.window_width, settings.window_height)
        self.setMinimumSize(860, 540)
        if settings.always_on_top:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

        self._build_ui()
        self._setup_shortcuts()
        self._apply_theme(settings.theme)
        self._switch_tab(self._current_tab)

        # Start background worker
        self._worker_thread = QThread(self)
        self._worker = TelemetryWorker(self.settings)
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        self._worker.updated.connect(self._on_telemetry)
        self._worker_thread.start()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("rootWindow")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Top Header Bar (Windows 11 style) ──
        header = QWidget()
        header.setObjectName("headerBar")
        header.setFixedHeight(48)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 0, 14, 0)
        hl.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(_make_app_icon().pixmap(QSize(20, 20)))
        hl.addWidget(icon_lbl)

        title_lbl = QLabel(__app_name__)
        f = title_lbl.font()
        f.setPointSize(10)
        f.setWeight(600)
        title_lbl.setFont(f)
        hl.addWidget(title_lbl)

        hl.addStretch(1)

        self.search_box = QLineEdit()
        self.search_box.setObjectName("searchBox")
        self.search_box.setPlaceholderText("Type a name, publisher, or PID to search")
        self.search_box.setFixedWidth(360)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._on_search_changed)
        hl.addWidget(self.search_box)

        hl.addStretch(1)

        self.header_stats = QLabel("CPU —   Memory —")
        self.header_stats.setObjectName("mutedLabel")
        hl.addWidget(self.header_stats)

        outer.addWidget(header)

        # ── Main Body: Left Sidebar + Right Stacked Content ──
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sidebar = SidebarNav(expanded=self.settings.sidebar_expanded)
        self.sidebar.tabSelected.connect(self._switch_tab)
        self.sidebar.toggled.connect(self._on_sidebar_toggled)
        body.addWidget(self.sidebar)

        content_wrap = QWidget()
        content_wrap.setObjectName("contentArea")
        cl = QVBoxLayout(content_wrap)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        self.stack = QStackedWidget()
        self.views: dict[str, QWidget] = {}

        self.processes_view = ProcessesView(self.settings)
        self.performance_view = PerformanceView(self.settings)
        self.app_history_view = AppHistoryView(self.settings, self.history_tracker)
        self.startup_view = StartupView()
        self.users_view = UsersView()
        self.details_view = DetailsView(self.settings)
        self.services_view = ServicesView()
        self.settings_view = SettingsView(self.settings)

        view_map = {
            "processes": self.processes_view,
            "performance": self.performance_view,
            "app_history": self.app_history_view,
            "startup": self.startup_view,
            "users": self.users_view,
            "details": self.details_view,
            "services": self.services_view,
            "settings": self.settings_view,
        }
        for key, vw in view_map.items():
            self.views[key] = vw
            self.stack.addWidget(vw)

        # Cross-view signals
        self.processes_view.requestRunTask.connect(self._open_run_task)
        self.processes_view.requestGoToDetails.connect(self._go_to_details)
        self.processes_view.statusMessage.connect(self._set_status)
        self.performance_view.requestRunTask.connect(self._open_run_task)
        self.details_view.requestRunTask.connect(self._open_run_task)
        self.details_view.statusMessage.connect(self._set_status)
        self.startup_view.statusMessage.connect(self._set_status)
        self.services_view.statusMessage.connect(self._set_status)
        self.users_view.statusMessage.connect(self._set_status)
        self.app_history_view.statusMessage.connect(self._set_status)

        self.settings_view.themeChanged.connect(self._apply_theme)
        self.settings_view.speedChanged.connect(self._on_speed_changed)
        self.settings_view.alwaysOnTopChanged.connect(self._set_always_on_top)
        self.settings_view.settingsChanged.connect(self._rerender_all)

        cl.addWidget(self.stack, 1)
        body.addWidget(content_wrap, 1)
        outer.addLayout(body, 1)

        # ── Status Bar ──
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.status_left = QLabel("Ready")
        self.status_right = QLabel("")
        sb.addWidget(self.status_left, 1)
        sb.addPermanentWidget(self.status_right)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: (self.search_box.setFocus(), self.search_box.selectAll()))
        QShortcut(QKeySequence("F5"), self, activated=lambda: self._worker.trigger_refresh())
        QShortcut(QKeySequence("Alt+N"), self, activated=self._open_run_task)
        tabs = ["processes", "performance", "app_history", "startup", "users", "details", "services"]
        for i, key in enumerate(tabs, start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=key: self._switch_tab(k))

    def _apply_theme(self, mode: str) -> None:
        self._palette = resolve_palette(mode)
        QApplication.instance().setStyleSheet(build_stylesheet(self._palette))
        self.sidebar.apply_palette(self._palette)
        self._search_action_clear()
        self._search_act = self.search_box.addAction(
            _make_search_icon(self._palette.text_secondary),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        for v in (
            self.processes_view, self.performance_view, self.app_history_view,
            self.startup_view, self.users_view, self.details_view, self.services_view,
        ):
            v.apply_palette(self._palette)

    def _search_action_clear(self) -> None:
        old = getattr(self, "_search_act", None)
        if old is not None:
            self.search_box.removeAction(old)

    def _on_sidebar_toggled(self, expanded: bool) -> None:
        self.settings.sidebar_expanded = expanded
        self.settings.save()

    def _switch_tab(self, key: str) -> None:
        if key not in self.views:
            key = "processes"
        self._current_tab = key
        self.sidebar.set_active(key)
        self.stack.setCurrentWidget(self.views[key])
        if key == "app_history":
            self.app_history_view.refresh()
        elif key == "startup":
            self.startup_view.refresh()
        elif key == "services":
            self.services_view.refresh()
        elif self._last_sys and self._last_proc:
            self._render_active_tab(self._last_sys, self._last_proc)

    def _on_search_changed(self, text: str) -> None:
        self.processes_view.set_search(text)
        self.details_view.set_search(text)
        self.services_view.set_search(text)
        self.startup_view.set_search(text)
        self.app_history_view.set_search(text)
        self.users_view.set_search(text)

    def _on_speed_changed(self) -> None:
        self._worker.trigger_refresh()
        self._set_status(f"Update speed set to {self.settings.update_speed}.")

    def _set_always_on_top(self, enabled: bool) -> None:
        flags = self.windowFlags()
        if enabled:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()

    def _open_run_task(self) -> None:
        dlg = RunNewTaskDialog(self.settings.recent_commands, self)
        if dlg.exec() and dlg.command_run:
            cmds = [dlg.command_run] + [c for c in self.settings.recent_commands if c != dlg.command_run]
            self.settings.recent_commands = cmds[:15]
            self.settings.save()
            self._set_status(f"Started: {dlg.command_run}")

    def _go_to_details(self, pid: int) -> None:
        self._switch_tab("details")
        self.details_view.focus_pid(pid)

    def _set_status(self, msg: str) -> None:
        self.status_left.setText(msg)

    def _on_telemetry(self, sys_snap: SystemSnapshot, proc_snap: ProcessSnapshot) -> None:
        self._last_sys = sys_snap
        self._last_proc = proc_snap
        self.history_tracker.update(proc_snap)

        self.header_stats.setText(
            f"CPU {sys_snap.cpu.utilization:.0f}%   •   Memory {sys_snap.memory.percent:.0f}%"
        )
        self.status_right.setText(
            f"Processes: {proc_snap.total_processes}   |   Threads: {proc_snap.total_threads}   |   "
            f"CPU: {sys_snap.cpu.utilization:.0f}%   |   Memory: {sys_snap.memory.percent:.0f}%"
        )
        self._render_active_tab(sys_snap, proc_snap)

    def _render_active_tab(self, sys_snap: SystemSnapshot, proc_snap: ProcessSnapshot) -> None:
        tab = self._current_tab
        if tab == "processes":
            self.processes_view.update_data(proc_snap)
        elif tab == "performance":
            self.performance_view.update_data(sys_snap, proc_snap.total_processes, proc_snap.total_threads)
        elif tab == "details":
            self.details_view.update_data(proc_snap)
        elif tab == "users":
            self.users_view.update_data(proc_snap)
        elif tab == "app_history":
            self.app_history_view.refresh()

    def _rerender_all(self) -> None:
        if self._last_sys and self._last_proc:
            self._render_active_tab(self._last_sys, self._last_proc)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.settings.window_width = self.width()
        self.settings.window_height = self.height()
        self.settings.save()
        self.history_tracker.save()
        self._worker.stop()
        self._worker_thread.quit()
        self._worker_thread.wait(1500)
        super().closeEvent(event)
