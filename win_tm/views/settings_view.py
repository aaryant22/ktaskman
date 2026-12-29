"""Windows 11 Settings page matching the Fluent card layout."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from win_tm import __version__
from win_tm.settings import AppSettings


def _card(title: str, subtitle: str, control: QWidget) -> QFrame:
    frame = QFrame()
    frame.setObjectName("settingsCard")
    row = QHBoxLayout(frame)
    row.setContentsMargins(16, 12, 16, 12)
    row.setSpacing(12)
    text_col = QVBoxLayout()
    text_col.setSpacing(2)
    t = QLabel(title)
    f = t.font()
    f.setBold(True)
    t.setFont(f)
    s = QLabel(subtitle)
    s.setObjectName("mutedLabel")
    s.setWordWrap(True)
    text_col.addWidget(t)
    text_col.addWidget(s)
    row.addLayout(text_col, 1)
    row.addWidget(control)
    return frame


class SettingsView(QWidget):
    settingsChanged = pyqtSignal()
    themeChanged = pyqtSignal(str)
    speedChanged = pyqtSignal()
    alwaysOnTopChanged = pyqtSignal(bool)

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self.settings = settings

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 8)
        outer.setSpacing(10)

        title = QLabel("Settings")
        title.setObjectName("pageTitle")
        outer.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("cardsHost")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 4, 8, 12)
        layout.setSpacing(8)

        # General
        g_lbl = QLabel("General")
        g_lbl.setObjectName("sectionTitle")
        layout.addWidget(g_lbl)

        self.theme_box = QComboBox()
        self.theme_box.addItem("Use system setting", "system")
        self.theme_box.addItem("Dark", "dark")
        self.theme_box.addItem("Light", "light")
        self.theme_box.setCurrentIndex(max(0, self.theme_box.findData(settings.theme)))
        self.theme_box.currentIndexChanged.connect(self._on_theme)
        layout.addWidget(_card("App theme", "Select which app theme to display (auto-detects KDE Plasma theme).", self.theme_box))

        self.speed_box = QComboBox()
        self.speed_box.addItem("High (0.5s)", "high")
        self.speed_box.addItem("Normal (1s)", "normal")
        self.speed_box.addItem("Low (2s)", "low")
        self.speed_box.addItem("Paused", "paused")
        self.speed_box.setCurrentIndex(max(0, self.speed_box.findData(settings.update_speed)))
        self.speed_box.currentIndexChanged.connect(self._on_speed)
        layout.addWidget(_card("Real time update speed", "Adjust how often Task Manager refreshes live graphs and tables.", self.speed_box))

        self.tab_box = QComboBox()
        for key, label in [
            ("processes", "Processes"), ("performance", "Performance"),
            ("app_history", "App history"), ("startup", "Startup apps"),
            ("users", "Users"), ("details", "Details"), ("services", "Services"),
        ]:
            self.tab_box.addItem(label, key)
        self.tab_box.setCurrentIndex(max(0, self.tab_box.findData(settings.default_tab)))
        self.tab_box.currentIndexChanged.connect(self._on_tab)
        layout.addWidget(_card("Default start page", "Choose which tab opens when Task Manager starts.", self.tab_box))

        layout.addSpacing(6)
        w_lbl = QLabel("Window management & display")
        w_lbl.setObjectName("sectionTitle")
        layout.addWidget(w_lbl)

        self.aot_chk = QCheckBox("Enabled")
        self.aot_chk.setChecked(settings.always_on_top)
        self.aot_chk.toggled.connect(self._on_aot)
        layout.addWidget(_card("Always on top", "Keep Task Manager visible above other windows.", self.aot_chk))

        self.confirm_chk = QCheckBox("Enabled")
        self.confirm_chk.setChecked(settings.confirm_end_task)
        self.confirm_chk.toggled.connect(lambda c: self._save_flag("confirm_end_task", c))
        layout.addWidget(_card("Confirm before ending task", "Prompt before terminating a process from Processes or Details.", self.confirm_chk))

        self.hm_chk = QCheckBox("Enabled")
        self.hm_chk.setChecked(settings.heatmap_enabled)
        self.hm_chk.toggled.connect(lambda c: self._save_flag("heatmap_enabled", c))
        layout.addWidget(_card("Highlight usage heat map", "Shade high CPU, Memory, Disk, and GPU cells like Windows Task Manager.", self.hm_chk))

        self.mem_pct_chk = QCheckBox("Percent")
        self.mem_pct_chk.setChecked(settings.memory_as_percent)
        self.mem_pct_chk.toggled.connect(lambda c: self._save_flag("memory_as_percent", c))
        layout.addWidget(_card("Show Memory as percentage", "Switch Processes Memory column between MB values and percentages.", self.mem_pct_chk))

        self.net_unit_box = QComboBox()
        self.net_unit_box.addItem("Mbps / Kbps", "Mbps")
        self.net_unit_box.addItem("MB/s / KB/s", "MB/s")
        self.net_unit_box.setCurrentIndex(max(0, self.net_unit_box.findData(settings.network_unit)))
        self.net_unit_box.currentIndexChanged.connect(self._on_net_unit)
        layout.addWidget(_card("Network speed units", "Choose bits per second (Windows default) or bytes per second.", self.net_unit_box))

        self.cmd_chk = QCheckBox("Enabled")
        self.cmd_chk.setChecked(settings.show_full_cmdline)
        self.cmd_chk.toggled.connect(lambda c: self._save_flag("show_full_cmdline", c))
        layout.addWidget(_card("Show full command line in Details", "Avoid truncating long command lines in the Details tab.", self.cmd_chk))

        layout.addSpacing(6)
        about_lbl = QLabel("About")
        about_lbl.setObjectName("sectionTitle")
        layout.addWidget(about_lbl)
        layout.addWidget(_card(
            f"KTaskMan v{__version__}",
            "Windows 11-style Task Manager built natively with PyQt6, psutil, systemd, and nvidia-smi for KDE Plasma & Linux. Made using Gemini.",
            QLabel("KDE / Linux"),
        ))
        layout.addStretch(1)

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

    def _on_theme(self) -> None:
        mode = self.theme_box.currentData()
        self.settings.theme = mode
        self.settings.save()
        self.themeChanged.emit(mode)

    def _on_speed(self) -> None:
        self.settings.update_speed = self.speed_box.currentData()
        self.settings.save()
        self.speedChanged.emit()

    def _on_tab(self) -> None:
        self.settings.default_tab = self.tab_box.currentData()
        self.settings.save()

    def _on_aot(self, checked: bool) -> None:
        self.settings.always_on_top = checked
        self.settings.save()
        self.alwaysOnTopChanged.emit(checked)

    def _on_net_unit(self) -> None:
        self.settings.network_unit = self.net_unit_box.currentData()
        self.settings.save()
        self.settingsChanged.emit()

    def _save_flag(self, attr: str, value: bool) -> None:
        setattr(self.settings, attr, value)
        self.settings.save()
        self.settingsChanged.emit()
