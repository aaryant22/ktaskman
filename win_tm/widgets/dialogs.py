"""Task Manager dialogs: Run new task, CPU affinity, Properties, Service logs, Mini summary."""

from __future__ import annotations

import os
import shlex
import subprocess

import psutil
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from win_tm.collectors.processes import ProcessEntry, get_affinity, set_affinity
from win_tm.collectors.services import get_service_details
from win_tm.formatters import format_bytes, format_cpu_time
from win_tm.theme import ThemePalette
from win_tm.widgets.charts import RealTimeGraph


class RunNewTaskDialog(QDialog):
    """Windows-style 'Create new task' dialog."""

    def __init__(self, recent: list[str] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create new task")
        self.setMinimumWidth(460)
        self.command_run = ""

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        intro = QLabel("Type the name of a program, folder, document, or command, and Task Manager will open it for you.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        row = QHBoxLayout()
        row.addWidget(QLabel("Open:"))
        self.cmd_box = QComboBox()
        self.cmd_box.setEditable(True)
        self.cmd_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for c in recent or []:
            self.cmd_box.addItem(c)
        self.cmd_box.setCurrentText("")
        row.addWidget(self.cmd_box, 1)
        layout.addLayout(row)

        self.admin_chk = QCheckBox("Create this task with administrative privileges (pkexec)")
        layout.addWidget(self.admin_chk)

        btns = QHBoxLayout()
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse)
        btns.addWidget(browse_btn)
        btns.addStretch(1)
        ok_btn = QPushButton("OK")
        ok_btn.setObjectName("accentBtn")
        ok_btn.clicked.connect(self._launch)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(ok_btn)
        btns.addWidget(cancel_btn)
        layout.addLayout(btns)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select executable or file", os.path.expanduser("~"))
        if path:
            self.cmd_box.setCurrentText(path)

    def _launch(self) -> None:
        text = self.cmd_box.currentText().strip()
        if not text:
            return
        try:
            args = shlex.split(text)
            if self.admin_chk.isChecked():
                args = ["pkexec"] + args
            subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.command_run = text
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot run task", str(exc))


class CpuAffinityDialog(QDialog):
    """Set CPU core affinity for a running process."""

    def __init__(self, pid: int, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pid = pid
        self.setWindowTitle(f"Processor affinity — {name} (PID {pid})")
        self.setMinimumWidth(340)
        n_cpus = psutil.cpu_count(logical=True) or 1
        current = set(get_affinity(pid))

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Which processors are allowed to run \"{name}\"?"))

        self.all_chk = QCheckBox("<All Processors>")
        self.all_chk.setChecked(len(current) >= n_cpus)
        layout.addWidget(self.all_chk)

        grid = QGridLayout()
        self.core_chks: list[QCheckBox] = []
        cols = 4 if n_cpus >= 8 else 2
        for i in range(n_cpus):
            cb = QCheckBox(f"CPU {i}")
            cb.setChecked(i in current)
            cb.stateChanged.connect(self._sync_all_state)
            self.core_chks.append(cb)
            grid.addWidget(cb, i // cols, i % cols)
        layout.addLayout(grid)

        self.all_chk.clicked.connect(self._toggle_all)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._apply)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)

    def _toggle_all(self, checked: bool) -> None:
        for cb in self.core_chks:
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)

    def _sync_all_state(self) -> None:
        all_on = all(cb.isChecked() for cb in self.core_chks)
        self.all_chk.blockSignals(True)
        self.all_chk.setChecked(all_on)
        self.all_chk.blockSignals(False)

    def _apply(self) -> None:
        selected = [i for i, cb in enumerate(self.core_chks) if cb.isChecked()]
        ok, msg = set_affinity(self.pid, selected)
        if not ok:
            QMessageBox.warning(self, "Processor affinity", msg)
            return
        self.accept()


class ProcessPropertiesDialog(QDialog):
    """Detailed process properties sheet."""

    def __init__(self, proc: ProcessEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{proc.display_name} Properties")
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        form.setSpacing(8)
        rows = [
            ("Name:", proc.name),
            ("PID:", str(proc.pid)),
            ("Parent PID:", str(proc.ppid)),
            ("User:", proc.username),
            ("Status:", proc.status),
            ("Category:", proc.category.capitalize()),
            ("CPU:", f"{proc.cpu_percent:.1f}%"),
            ("CPU Time:", format_cpu_time(proc.cpu_time)),
            ("Memory (RSS):", f"{format_bytes(proc.memory_bytes)} ({proc.memory_percent:.1f}%)"),
            ("Threads:", str(proc.threads)),
            ("Handles (FDs):", str(proc.handles) if proc.handles else "—"),
            ("Priority (nice):", str(proc.nice)),
            ("Disk Read Total:", format_bytes(proc.disk_read_total)),
            ("Disk Write Total:", format_bytes(proc.disk_write_total)),
            ("Executable:", proc.exe or "—"),
        ]
        for label, val in rows:
            v = QLabel(val)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            v.setWordWrap(True)
            form.addRow(QLabel(f"<b>{label}</b>"), v)
        layout.addLayout(form)

        layout.addWidget(QLabel("<b>Command line:</b>"))
        cmd = QPlainTextEdit(proc.cmdline)
        cmd.setReadOnly(True)
        cmd.setMaximumHeight(90)
        layout.addWidget(cmd)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)


class ServiceDetailsDialog(QDialog):
    """Live systemd status and recent journalctl logs."""

    def __init__(self, name: str, scope: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.name = name
        self.scope = scope
        self.setWindowTitle(f"Service Details — {name}.service ({scope})")
        self.resize(740, 500)

        layout = QVBoxLayout(self)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        f = self.text.font()
        f.setFamily("Monospace")
        f.setPointSize(9)
        self.text.setFont(f)
        layout.addWidget(self.text, 1)

        btns = QHBoxLayout()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.reload)
        btns.addWidget(refresh_btn)
        btns.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        layout.addLayout(btns)
        self.reload()

    def reload(self) -> None:
        self.text.setPlainText(get_service_details(self.name, self.scope))


class SummaryMiniWindow(QDialog):
    """Floating compact summary graph window (double-click Performance graph)."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(360, 210)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.header = QLabel(title)
        self.header.setObjectName("sectionTitle")
        layout.addWidget(self.header)
        self.graph = RealTimeGraph()
        layout.addWidget(self.graph, 1)
        self.graph.doubleClicked.connect(self.close)

    def update_view(
        self,
        title: str,
        values: list[float],
        *,
        pal: ThemePalette,
        line: str,
        fill: str,
        grid: str,
        max_val: float = 100.0,
        top_left: str = "",
        top_right: str = "100%",
        secondary: list[float] | None = None,
    ) -> None:
        self.header.setText(title)
        self.graph.configure(
            line_color=line,
            fill_color=fill,
            grid_color=grid,
            bg_color=pal.surface_bg,
            text_color=pal.text_secondary,
            max_val=max_val,
            top_left=top_left,
            top_right=top_right,
        )
        self.graph.set_data(values, secondary=secondary, max_val=max_val)
