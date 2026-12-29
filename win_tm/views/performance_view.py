"""Windows 11 Performance tab with live sparkline sidebar & detailed hardware panes."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from win_tm.collectors.system_metrics import SystemSnapshot
from win_tm.formatters import (
    format_disk_rate_auto,
    format_freq_ghz,
    format_gb,
    format_net_rate,
    format_uptime,
)
from win_tm.settings import AppSettings
from win_tm.theme import ThemePalette
from win_tm.widgets.charts import (
    DeviceCard,
    LogicalCpuGrid,
    MemoryCompositionBar,
    RealTimeGraph,
)
from win_tm.widgets.dialogs import SummaryMiniWindow


def _metric_block(label: str) -> tuple[QWidget, QLabel]:
    box = QWidget()
    box.setMinimumWidth(98)
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 12, 4)
    v.setSpacing(1)
    lbl = QLabel(label)
    lbl.setObjectName("metricLabel")
    val = QLabel("—")
    val.setObjectName("metricValue")
    val.setWordWrap(False)
    v.addWidget(lbl)
    v.addWidget(val)
    return box, val


def _spec_row(grid: QGridLayout, row: int, label: str, col_offset: int = 0) -> QLabel:
    l = QLabel(label)
    l.setObjectName("specLabel")
    v = QLabel("—")
    v.setObjectName("specValue")
    grid.addWidget(l, row, col_offset)
    grid.addWidget(v, row, col_offset + 1)
    return v


class PerformanceView(QWidget):
    """Authentic Windows 11 Performance monitor view."""

    requestRunTask = pyqtSignal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageContainer")
        self.settings = settings
        self._pal: ThemePalette | None = None
        self._snapshot: SystemSnapshot | None = None
        self._active_key = "cpu"
        self._cards: dict[str, DeviceCard] = {}
        self._mini_win: SummaryMiniWindow | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 8)
        root.setSpacing(8)

        # Header toolbar
        bar = QHBoxLayout()
        title = QLabel("Performance")
        title.setObjectName("pageTitle")
        bar.addWidget(title)
        bar.addStretch(1)
        run_btn = QPushButton("+  Run new task")
        run_btn.setObjectName("toolbarBtn")
        run_btn.clicked.connect(self.requestRunTask.emit)
        bar.addWidget(run_btn)
        copy_btn = QPushButton("⧉  Copy")
        copy_btn.setObjectName("toolbarBtn")
        copy_btn.clicked.connect(self._copy_current_summary)
        bar.addWidget(copy_btn)
        root.addLayout(bar)

        # Body: left device cards + right stacked detail page
        body = QHBoxLayout()
        body.setSpacing(12)

        cards_scroll = QScrollArea()
        cards_scroll.setWidgetResizable(True)
        cards_scroll.setFixedWidth(220)
        cards_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._cards_host = QWidget()
        self._cards_host.setObjectName("cardsHost")
        self._cards_layout = QVBoxLayout(self._cards_host)
        self._cards_layout.setContentsMargins(0, 0, 4, 0)
        self._cards_layout.setSpacing(4)
        self._cards_layout.addStretch(1)
        cards_scroll.setWidget(self._cards_host)
        body.addWidget(cards_scroll)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)

        self._build_cpu_page()
        self._build_memory_page()
        self._build_disk_page()
        self._build_net_page()
        self._build_gpu_page()

    # ── Page Builders ──────────────────────────────────────────────────────
    def _build_cpu_page(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 0, 4, 0)
        v.setSpacing(10)

        hdr = QHBoxLayout()
        lbl = QLabel("CPU")
        lbl.setObjectName("pageTitle")
        self.cpu_model_lbl = QLabel("")
        self.cpu_model_lbl.setObjectName("sectionTitle")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.cpu_model_lbl)
        v.addLayout(hdr)

        self.cpu_graph_stack = QStackedWidget()
        self.cpu_overall_graph = RealTimeGraph()
        self.cpu_overall_graph.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.cpu_overall_graph.customContextMenuRequested.connect(self._cpu_graph_menu)
        self.cpu_overall_graph.doubleClicked.connect(self._open_mini_summary)

        self.cpu_logical_grid = LogicalCpuGrid(12)
        self.cpu_logical_grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.cpu_logical_grid.customContextMenuRequested.connect(self._cpu_graph_menu)
        self.cpu_logical_grid.doubleClicked.connect(self._open_mini_summary)

        self.cpu_graph_stack.addWidget(self.cpu_overall_graph)
        self.cpu_graph_stack.addWidget(self.cpu_logical_grid)
        v.addWidget(self.cpu_graph_stack, 1)

        # Bottom metrics + specs
        bottom = QHBoxLayout()
        bottom.setSpacing(24)
        mg = QGridLayout()
        mg.setSpacing(6)
        b1, self.cpu_util_val = _metric_block("Utilization")
        b2, self.cpu_speed_val = _metric_block("Speed")
        b3, self.cpu_procs_val = _metric_block("Processes")
        b4, self.cpu_threads_val = _metric_block("Threads")
        b5, self.cpu_handles_val = _metric_block("Handles")
        b6, self.cpu_uptime_val = _metric_block("Up time")
        mg.addWidget(b1, 0, 0)
        mg.addWidget(b2, 0, 1)
        mg.addWidget(b3, 1, 0)
        mg.addWidget(b4, 1, 1)
        mg.addWidget(b5, 1, 2)
        mg.addWidget(b6, 2, 0, 1, 2)
        bottom.addLayout(mg)

        sg = QGridLayout()
        sg.setHorizontalSpacing(14)
        sg.setVerticalSpacing(4)
        self.cpu_spec_base = _spec_row(sg, 0, "Max speed:")
        self.cpu_spec_sockets = _spec_row(sg, 1, "Sockets:")
        self.cpu_spec_cores = _spec_row(sg, 2, "Cores:")
        self.cpu_spec_logical = _spec_row(sg, 3, "Logical processors:")
        self.cpu_spec_virt = _spec_row(sg, 4, "Virtualization:")
        self.cpu_spec_l1 = _spec_row(sg, 5, "L1 cache:")
        self.cpu_spec_l2 = _spec_row(sg, 6, "L2 cache:")
        self.cpu_spec_l3 = _spec_row(sg, 7, "L3 cache:")
        self.cpu_spec_temp = _spec_row(sg, 8, "Temperature:")
        bottom.addLayout(sg)
        bottom.addStretch(1)
        v.addLayout(bottom)

        self.cpu_page = w
        self.stack.addWidget(w)

    def _build_memory_page(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 0, 4, 0)
        v.setSpacing(10)

        hdr = QHBoxLayout()
        lbl = QLabel("Memory")
        lbl.setObjectName("pageTitle")
        self.mem_total_lbl = QLabel("")
        self.mem_total_lbl.setObjectName("sectionTitle")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.mem_total_lbl)
        v.addLayout(hdr)

        self.mem_graph = RealTimeGraph()
        self.mem_graph.doubleClicked.connect(self._open_mini_summary)
        v.addWidget(self.mem_graph, 1)

        self.mem_comp_bar = MemoryCompositionBar()
        v.addWidget(self.mem_comp_bar)

        bottom = QHBoxLayout()
        bottom.setSpacing(28)
        mg = QGridLayout()
        mg.setHorizontalSpacing(14)
        mg.setVerticalSpacing(6)
        b1, self.mem_inuse_val = _metric_block("In use")
        b2, self.mem_avail_val = _metric_block("Available")
        b3, self.mem_commit_val = _metric_block("Committed")
        b4, self.mem_cached_val = _metric_block("Cached")
        b5, self.mem_buffers_val = _metric_block("Buffers / Paged")
        b6, self.mem_swap_val = _metric_block("Swap used")
        b1.setMinimumWidth(112)
        b2.setMinimumWidth(112)
        b4.setMinimumWidth(112)
        b5.setMinimumWidth(112)
        mg.addWidget(b1, 0, 0)
        mg.addWidget(b2, 0, 1)
        mg.addWidget(b3, 1, 0, 1, 2)
        mg.addWidget(b4, 2, 0)
        mg.addWidget(b5, 2, 1)
        mg.addWidget(b6, 3, 0, 1, 2)
        bottom.addLayout(mg)

        sg = QGridLayout()
        sg.setHorizontalSpacing(14)
        sg.setVerticalSpacing(5)
        self.mem_spec_speed = _spec_row(sg, 0, "Speed:")
        self.mem_spec_slots = _spec_row(sg, 1, "Slots used:")
        self.mem_spec_ff = _spec_row(sg, 2, "Form factor:")
        self.mem_spec_hwres = _spec_row(sg, 3, "Hardware reserved:")
        self.mem_spec_active = _spec_row(sg, 4, "Active:")
        self.mem_spec_inactive = _spec_row(sg, 5, "Inactive:")
        bottom.addLayout(sg)
        bottom.addStretch(1)
        v.addLayout(bottom)

        self.mem_page = w
        self.stack.addWidget(w)

    def _build_disk_page(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 0, 4, 0)
        v.setSpacing(10)

        hdr = QHBoxLayout()
        self.disk_title_lbl = QLabel("Disk")
        self.disk_title_lbl.setObjectName("pageTitle")
        self.disk_model_lbl = QLabel("")
        self.disk_model_lbl.setObjectName("sectionTitle")
        hdr.addWidget(self.disk_title_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.disk_model_lbl)
        v.addLayout(hdr)

        self.disk_active_graph = RealTimeGraph()
        self.disk_active_graph.doubleClicked.connect(self._open_mini_summary)
        v.addWidget(self.disk_active_graph, 3)

        self.disk_rate_graph = RealTimeGraph()
        self.disk_rate_graph.setMinimumHeight(105)
        v.addWidget(self.disk_rate_graph, 2)

        bottom = QHBoxLayout()
        bottom.setSpacing(24)
        mg = QGridLayout()
        b1, self.disk_active_val = _metric_block("Active time")
        b2, self.disk_resp_val = _metric_block("Average response time")
        b3, self.disk_read_val = _metric_block("Read speed (solid)")
        b4, self.disk_write_val = _metric_block("Write speed (dashed)")
        mg.addWidget(b1, 0, 0)
        mg.addWidget(b2, 0, 1)
        mg.addWidget(b3, 1, 0)
        mg.addWidget(b4, 1, 1)
        bottom.addLayout(mg)

        sg = QGridLayout()
        sg.setHorizontalSpacing(14)
        sg.setVerticalSpacing(4)
        self.disk_spec_cap = _spec_row(sg, 0, "Capacity:")
        self.disk_spec_fmt = _spec_row(sg, 1, "Formatted:")
        self.disk_spec_sys = _spec_row(sg, 2, "System disk:")
        self.disk_spec_swap = _spec_row(sg, 3, "Swap file:")
        self.disk_spec_type = _spec_row(sg, 4, "Type:")
        self.disk_spec_temp = _spec_row(sg, 5, "Temperature:")
        self.disk_spec_dev = _spec_row(sg, 6, "Device:")
        bottom.addLayout(sg)
        bottom.addStretch(1)
        v.addLayout(bottom)

        self.disk_page = w
        self.stack.addWidget(w)

    def _build_net_page(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 0, 4, 0)
        v.setSpacing(10)

        hdr = QHBoxLayout()
        self.net_title_lbl = QLabel("Network")
        self.net_title_lbl.setObjectName("pageTitle")
        self.net_adapter_lbl = QLabel("")
        self.net_adapter_lbl.setObjectName("sectionTitle")
        hdr.addWidget(self.net_title_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.net_adapter_lbl)
        v.addLayout(hdr)

        self.net_graph = RealTimeGraph()
        self.net_graph.doubleClicked.connect(self._open_mini_summary)
        v.addWidget(self.net_graph, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(24)
        mg = QGridLayout()
        b1, self.net_send_val = _metric_block("Send (dashed)")
        b2, self.net_recv_val = _metric_block("Receive (solid)")
        mg.addWidget(b1, 0, 0)
        mg.addWidget(b2, 1, 0)
        bottom.addLayout(mg)

        sg = QGridLayout()
        sg.setHorizontalSpacing(14)
        sg.setVerticalSpacing(4)
        self.net_spec_iface = _spec_row(sg, 0, "Interface:")
        self.net_spec_ssid = _spec_row(sg, 1, "SSID:")
        self.net_spec_type = _spec_row(sg, 2, "Connection type:")
        self.net_spec_speed = _spec_row(sg, 3, "Link speed:")
        self.net_spec_ipv4 = _spec_row(sg, 4, "IPv4 address:")
        self.net_spec_ipv6 = _spec_row(sg, 5, "IPv6 address:")
        self.net_spec_mac = _spec_row(sg, 6, "MAC address:")
        self.net_spec_state = _spec_row(sg, 7, "State:")
        bottom.addLayout(sg)
        bottom.addStretch(1)
        v.addLayout(bottom)

        self.net_page = w
        self.stack.addWidget(w)

    def _build_gpu_page(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 0, 4, 0)
        v.setSpacing(8)

        hdr = QHBoxLayout()
        self.gpu_title_lbl = QLabel("GPU 0")
        self.gpu_title_lbl.setObjectName("pageTitle")
        self.gpu_model_lbl = QLabel("")
        self.gpu_model_lbl.setObjectName("sectionTitle")
        hdr.addWidget(self.gpu_title_lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.gpu_model_lbl)
        v.addLayout(hdr)

        # Classic 4-quadrant Windows 11 GPU engine graphs
        qgrid = QGridLayout()
        qgrid.setSpacing(8)
        self.gpu_3d_graph = RealTimeGraph()
        self.gpu_memctrl_graph = RealTimeGraph()
        self.gpu_enc_graph = RealTimeGraph()
        self.gpu_dec_graph = RealTimeGraph()
        for g in (self.gpu_3d_graph, self.gpu_memctrl_graph, self.gpu_enc_graph, self.gpu_dec_graph):
            g.setMinimumHeight(96)
            g.doubleClicked.connect(self._open_mini_summary)
        qgrid.addWidget(self.gpu_3d_graph, 0, 0)
        qgrid.addWidget(self.gpu_memctrl_graph, 0, 1)
        qgrid.addWidget(self.gpu_enc_graph, 1, 0)
        qgrid.addWidget(self.gpu_dec_graph, 1, 1)
        v.addLayout(qgrid, 3)

        self.gpu_vram_graph = RealTimeGraph()
        self.gpu_vram_graph.setMinimumHeight(96)
        v.addWidget(self.gpu_vram_graph, 2)

        bottom = QHBoxLayout()
        bottom.setSpacing(28)
        mg = QGridLayout()
        mg.setHorizontalSpacing(18)
        mg.setVerticalSpacing(6)
        b1, self.gpu_util_val = _metric_block("Utilization")
        b2, self.gpu_vram_val = _metric_block("Dedicated GPU memory")
        b3, self.gpu_temp_val = _metric_block("GPU Temperature")
        b4, self.gpu_power_val = _metric_block("Power draw")
        b5, self.gpu_clock_val = _metric_block("Clocks (SM / Mem)")
        b2.setMinimumWidth(160)
        b4.setMinimumWidth(160)
        mg.addWidget(b1, 0, 0)
        mg.addWidget(b2, 0, 1)
        mg.addWidget(b3, 1, 0)
        mg.addWidget(b4, 1, 1)
        mg.addWidget(b5, 2, 0, 1, 2)
        bottom.addLayout(mg)

        sg = QGridLayout()
        sg.setHorizontalSpacing(14)
        sg.setVerticalSpacing(4)
        self.gpu_spec_driver = _spec_row(sg, 0, "Driver version:")
        self.gpu_spec_cuda = _spec_row(sg, 1, "CUDA version:")
        self.gpu_spec_pcie = _spec_row(sg, 2, "PCIe link:")
        self.gpu_spec_bus = _spec_row(sg, 3, "Physical location:")
        self.gpu_spec_free = _spec_row(sg, 4, "VRAM free:")
        self.gpu_spec_res = _spec_row(sg, 5, "VRAM reserved:")
        bottom.addLayout(sg)
        bottom.addStretch(1)
        v.addLayout(bottom)

        self.gpu_page = w
        self.stack.addWidget(w)

    # ── Cards management ───────────────────────────────────────────────────
    def _ensure_cards(self, snap: SystemSnapshot) -> None:
        desired: list[tuple[str, str]] = [("cpu", "CPU"), ("mem", "Memory")]
        for d in snap.disks:
            desired.append((f"disk:{d.device}", d.display_name))
        for n in snap.networks:
            desired.append((f"net:{n.interface}", n.conn_type))
        for g in snap.gpus:
            desired.append((f"gpu:{g.index}", f"GPU {g.index}"))

        existing_keys = list(self._cards.keys())
        desired_keys = [k for k, _ in desired]
        if existing_keys != desired_keys:
            for c in self._cards.values():
                c.deleteLater()
            self._cards.clear()
            for key, label in desired:
                card = DeviceCard(key, label)
                card.clicked.connect(self._select_device)
                self._cards[key] = card
                self._cards_layout.insertWidget(self._cards_layout.count() - 1, card)
            if self._active_key not in self._cards:
                self._active_key = "cpu"
            self._style_cards()
            self._sync_selection()

    def _style_cards(self) -> None:
        pal = self._pal
        if pal is None:
            return
        for key, card in self._cards.items():
            if key == "cpu":
                card.apply_palette(pal, pal.cpu_line, pal.cpu_fill)
            elif key == "mem":
                card.apply_palette(pal, pal.mem_line, pal.mem_fill)
            elif key.startswith("disk:"):
                card.apply_palette(pal, pal.disk_line, pal.disk_fill)
            elif key.startswith("net:"):
                card.apply_palette(pal, pal.net_line, pal.net_fill)
            elif key.startswith("gpu:"):
                card.apply_palette(pal, pal.gpu_line, pal.gpu_fill)

    def _select_device(self, key: str) -> None:
        self._active_key = key
        self._sync_selection()
        if self._snapshot:
            self._render_active_page(self._snapshot)

    def _sync_selection(self) -> None:
        for k, card in self._cards.items():
            card.set_selected(k == self._active_key)
        if self._active_key == "cpu":
            self.stack.setCurrentWidget(self.cpu_page)
        elif self._active_key == "mem":
            self.stack.setCurrentWidget(self.mem_page)
        elif self._active_key.startswith("disk:"):
            self.stack.setCurrentWidget(self.disk_page)
        elif self._active_key.startswith("net:"):
            self.stack.setCurrentWidget(self.net_page)
        elif self._active_key.startswith("gpu:"):
            self.stack.setCurrentWidget(self.gpu_page)

    def apply_palette(self, pal: ThemePalette) -> None:
        self._pal = pal
        self._style_cards()
        self.cpu_overall_graph.configure(
            line_color=pal.cpu_line, fill_color=pal.cpu_fill, grid_color=pal.cpu_grid,
            kernel_color=pal.cpu_kernel_fill, bg_color=pal.surface_bg, text_color=pal.text_secondary,
            top_left="% Utilization", top_right="100%",
        )
        self.cpu_logical_grid.apply_palette(pal)
        self.mem_graph.configure(
            line_color=pal.mem_line, fill_color=pal.mem_fill, grid_color=pal.mem_grid,
            bg_color=pal.surface_bg, text_color=pal.text_secondary, top_left="Memory usage",
        )
        self.mem_comp_bar.apply_palette(pal)
        self.disk_active_graph.configure(
            line_color=pal.disk_line, fill_color=pal.disk_fill, grid_color=pal.disk_grid,
            bg_color=pal.surface_bg, text_color=pal.text_secondary, top_left="Active time", top_right="100%",
        )
        self.disk_rate_graph.configure(
            line_color=pal.disk_line, fill_color=pal.disk_fill, grid_color=pal.disk_grid,
            bg_color=pal.surface_bg, text_color=pal.text_secondary,
            top_left="Disk transfer rate", auto_scale=True, max_val=1024 * 1024,
        )
        self.net_graph.configure(
            line_color=pal.net_line, fill_color=pal.net_fill, grid_color=pal.net_grid,
            bg_color=pal.surface_bg, text_color=pal.text_secondary,
            top_left="Throughput", auto_scale=True, max_val=1024 * 12.5,
        )
        for g, label in (
            (self.gpu_3d_graph, "3D / Compute"),
            (self.gpu_memctrl_graph, "Memory Controller"),
            (self.gpu_enc_graph, "Video Encode"),
            (self.gpu_dec_graph, "Video Decode"),
        ):
            g.configure(
                line_color=pal.gpu_line, fill_color=pal.gpu_fill, grid_color=pal.gpu_grid,
                bg_color=pal.surface_bg, text_color=pal.text_secondary,
                top_left=label, top_right="100%", compact=True, show_axis_labels=False,
                grid_cols=8, grid_rows=4,
            )
        self.gpu_vram_graph.configure(
            line_color=pal.gpu_line, fill_color=pal.gpu_fill, grid_color=pal.gpu_grid,
            bg_color=pal.surface_bg, text_color=pal.text_secondary,
            top_left="Dedicated GPU memory usage",
        )
        if self._snapshot:
            self._render_active_page(self._snapshot)

    def update_data(self, snap: SystemSnapshot, proc_count: int = 0, thread_count: int = 0) -> None:
        self._snapshot = snap
        snap.cpu.processes = proc_count
        snap.cpu.threads = thread_count
        self._ensure_cards(snap)

        # Update sidebar sparkline cards
        cpu = snap.cpu
        self._cards["cpu"].spark.set_data(cpu.history, 100.0)
        self._cards["cpu"].set_text("CPU", f"{cpu.utilization:.0f}%  {format_freq_ghz(cpu.freq_mhz)}")

        mem = snap.memory
        self._cards["mem"].spark.set_data(mem.history, 100.0)
        self._cards["mem"].set_text("Memory", f"{format_gb(mem.used, 1)}/{format_gb(mem.total, 1)} ({mem.percent:.0f}%)")

        for d in snap.disks:
            c = self._cards.get(f"disk:{d.device}")
            if c:
                c.spark.set_data(d.active_history, 100.0)
                c.set_text(d.display_name, f"{d.disk_type}", f"{d.active_percent:.0f}%")

        for n in snap.networks:
            c = self._cards.get(f"net:{n.interface}")
            if c:
                peak = max(12500.0, max(n.recv_history, default=0.0), max(n.send_history, default=0.0)) * 1.1
                c.spark.set_data(n.recv_history, peak, secondary=n.send_history)
                sub = f"S: {format_net_rate(n.send_bps, self.settings.network_unit)}  R: {format_net_rate(n.recv_bps, self.settings.network_unit)}"
                c.set_text(n.conn_type, n.interface if not n.ssid else n.ssid, sub)

        for g in snap.gpus:
            c = self._cards.get(f"gpu:{g.index}")
            if c:
                c.spark.set_data(g.util_history, 100.0)
                short_name = g.name.replace("NVIDIA GeForce ", "").replace("AMD Radeon ", "")
                temp_str = f"  ({g.temp_c:.0f} °C)" if g.temp_c is not None else ""
                c.set_text(f"GPU {g.index}", short_name, f"{g.utilization:.0f}%{temp_str}")

        self._render_active_page(snap)
        self._update_mini_summary(snap)

    def _render_active_page(self, snap: SystemSnapshot) -> None:
        key = self._active_key
        if key == "cpu":
            cpu = snap.cpu
            self.cpu_model_lbl.setText(cpu.model_name)
            mode_idx = 1 if self.settings.cpu_graph_mode == "logical" else 0
            self.cpu_graph_stack.setCurrentIndex(mode_idx)
            self.cpu_overall_graph.set_data(
                cpu.history,
                kernel=cpu.kernel_history if self.settings.show_kernel_times else None,
                max_val=100.0,
            )
            self.cpu_logical_grid.update_cores(cpu.per_core_history, cpu.per_core)
            self.cpu_util_val.setText(f"{cpu.utilization:.0f}%")
            self.cpu_speed_val.setText(format_freq_ghz(cpu.freq_mhz))
            self.cpu_procs_val.setText(str(cpu.processes) if cpu.processes else "—")
            self.cpu_threads_val.setText(str(cpu.threads) if cpu.threads else "—")
            self.cpu_handles_val.setText(f"{cpu.handles:,}" if cpu.handles else "—")
            self.cpu_uptime_val.setText(format_uptime(cpu.uptime_sec))
            self.cpu_spec_base.setText(format_freq_ghz(cpu.max_mhz))
            self.cpu_spec_sockets.setText(str(cpu.sockets))
            self.cpu_spec_cores.setText(str(cpu.physical_cores))
            self.cpu_spec_logical.setText(str(cpu.logical_processors))
            self.cpu_spec_virt.setText(cpu.virtualization)
            self.cpu_spec_l1.setText(cpu.l1_cache)
            self.cpu_spec_l2.setText(cpu.l2_cache)
            self.cpu_spec_l3.setText(cpu.l3_cache)
            self.cpu_spec_temp.setText(f"{cpu.temp_c:.1f} °C" if cpu.temp_c is not None else "—")

        elif key == "mem":
            m = snap.memory
            self.mem_total_lbl.setText(f"{format_gb(m.total, 1)}")
            self.mem_graph.set_data(m.history, max_val=100.0, top_right=format_gb(m.total, 1))
            self.mem_comp_bar.set_values(m.total, m.used, m.buffers, m.cached)
            self.mem_inuse_val.setText(f"{format_gb(m.used, 1)}")
            self.mem_avail_val.setText(f"{format_gb(m.available, 1)}")
            self.mem_commit_val.setText(f"{format_gb(m.committed, 1)} / {format_gb(m.commit_limit, 1)}")
            self.mem_cached_val.setText(format_gb(m.cached, 1))
            self.mem_buffers_val.setText(format_gb(m.buffers, 1))
            self.mem_swap_val.setText(f"{format_gb(m.swap_used, 2)} / {format_gb(m.swap_total, 2)}")
            self.mem_spec_speed.setText(m.speed_mt_s)
            self.mem_spec_slots.setText(m.slots_used)
            self.mem_spec_ff.setText(m.form_factor)
            self.mem_spec_hwres.setText(format_gb(m.hardware_reserved, 2) if m.hardware_reserved else "—")
            self.mem_spec_active.setText(format_gb(m.active, 1))
            self.mem_spec_inactive.setText(format_gb(m.inactive, 1))

        elif key.startswith("disk:"):
            dev = key.split(":", 1)[1]
            d = next((x for x in snap.disks if x.device == dev), None)
            if not d:
                return
            self.disk_title_lbl.setText(d.display_name)
            self.disk_model_lbl.setText(d.model)
            self.disk_active_graph.set_data(d.active_history, max_val=100.0)
            peak_d = max(1024.0 * 1024.0, max(d.read_history, default=0.0), max(d.write_history, default=0.0)) * 1.15
            self.disk_rate_graph.set_data(
                d.read_history, secondary=d.write_history, max_val=peak_d,
                top_right=format_disk_rate_auto(peak_d),
            )
            self.disk_active_val.setText(f"{d.active_percent:.0f}%")
            self.disk_resp_val.setText(f"{d.avg_resp_ms:.1f} ms")
            self.disk_read_val.setText(format_disk_rate_auto(d.read_bps))
            self.disk_write_val.setText(format_disk_rate_auto(d.write_bps))
            self.disk_spec_cap.setText(format_gb(d.capacity, 0))
            self.disk_spec_fmt.setText(format_gb(d.formatted, 0))
            self.disk_spec_sys.setText("Yes" if d.is_system else "No")
            self.disk_spec_swap.setText("Yes" if d.has_swap else "No")
            self.disk_spec_type.setText(d.disk_type)
            self.disk_spec_temp.setText(f"{d.temp_c:.1f} °C" if d.temp_c is not None else "—")
            self.disk_spec_dev.setText(f"/dev/{d.device}")

        elif key.startswith("net:"):
            iface = key.split(":", 1)[1]
            n = next((x for x in snap.networks if x.interface == iface), None)
            if not n:
                return
            self.net_title_lbl.setText(n.conn_type)
            self.net_adapter_lbl.setText(n.adapter_name)
            peak_n = max(12500.0, max(n.recv_history, default=0.0), max(n.send_history, default=0.0)) * 1.2
            self.net_graph.set_data(
                n.recv_history, secondary=n.send_history, max_val=peak_n,
                top_right=format_net_rate(peak_n, self.settings.network_unit),
            )
            self.net_send_val.setText(format_net_rate(n.send_bps, self.settings.network_unit))
            self.net_recv_val.setText(format_net_rate(n.recv_bps, self.settings.network_unit))
            self.net_spec_iface.setText(n.interface)
            self.net_spec_ssid.setText(n.ssid or "—")
            self.net_spec_type.setText(n.conn_type)
            self.net_spec_speed.setText(f"{n.link_speed_mbps} Mbps" if n.link_speed_mbps > 0 else "—")
            self.net_spec_ipv4.setText(n.ipv4)
            self.net_spec_ipv6.setText(n.ipv6)
            self.net_spec_mac.setText(n.mac)
            self.net_spec_state.setText("Connected" if n.is_up else "Disconnected")

        elif key.startswith("gpu:"):
            idx = int(key.split(":", 1)[1])
            g = next((x for x in snap.gpus if x.index == idx), None)
            if not g:
                return
            self.gpu_title_lbl.setText(f"GPU {g.index}")
            self.gpu_model_lbl.setText(g.name)
            self.gpu_3d_graph.set_data(g.util_history, max_val=100.0, top_left=f"3D / Compute  {g.utilization:.0f}%")
            self.gpu_memctrl_graph.set_data(g.mem_ctrl_history, max_val=100.0, top_left=f"Memory Controller  {g.mem_ctrl_util:.0f}%")
            self.gpu_enc_graph.set_data(g.encode_history, max_val=100.0, top_left=f"Video Encode  {g.encode_util:.0f}%")
            self.gpu_dec_graph.set_data(g.decode_history, max_val=100.0, top_left=f"Video Decode  {g.decode_util:.0f}%")
            vram_gb_tot = g.vram_total_mb / 1024.0
            vram_gb_used = g.vram_used_mb / 1024.0
            self.gpu_vram_graph.set_data(
                g.vram_history, max_val=100.0, top_right=f"{vram_gb_tot:.1f} GB",
                top_left=f"Dedicated GPU memory usage ({vram_gb_used:.1f} / {vram_gb_tot:.1f} GB)",
            )
            self.gpu_util_val.setText(f"{g.utilization:.0f}%")
            self.gpu_vram_val.setText(f"{vram_gb_used:.1f} / {vram_gb_tot:.1f} GB")
            self.gpu_temp_val.setText(f"{g.temp_c:.1f} °C" if g.temp_c is not None else "—")
            if g.power_w is not None:
                lim = f" / {g.power_limit_w:.0f} W" if g.power_limit_w else ""
                self.gpu_power_val.setText(f"{g.power_w:.1f} W{lim}")
            else:
                self.gpu_power_val.setText("—")
            if g.clock_sm_mhz is not None:
                mem_c = f" / {g.clock_mem_mhz:.0f} MHz" if g.clock_mem_mhz else ""
                self.gpu_clock_val.setText(f"{g.clock_sm_mhz:.0f} MHz{mem_c}")
            else:
                self.gpu_clock_val.setText("—")
            self.gpu_spec_driver.setText(g.driver_version)
            self.gpu_spec_cuda.setText(g.cuda_version)
            self.gpu_spec_pcie.setText(g.pcie_link)
            self.gpu_spec_bus.setText(g.pci_bus)
            self.gpu_spec_free.setText(f"{g.vram_free_mb / 1024.0:.2f} GB")
            self.gpu_spec_res.setText(f"{g.vram_reserved_mb:.0f} MB")

    def _cpu_graph_menu(self, pos) -> None:
        menu = QMenu(self)
        ov_act = QAction("Overall utilization", self)
        ov_act.setCheckable(True)
        ov_act.setChecked(self.settings.cpu_graph_mode == "overall")
        ov_act.triggered.connect(lambda: self._set_cpu_mode("overall"))
        menu.addAction(ov_act)

        lg_act = QAction("Logical processors", self)
        lg_act.setCheckable(True)
        lg_act.setChecked(self.settings.cpu_graph_mode == "logical")
        lg_act.triggered.connect(lambda: self._set_cpu_mode("logical"))
        menu.addAction(lg_act)

        menu.addSeparator()
        kt_act = QAction("Show kernel times", self)
        kt_act.setCheckable(True)
        kt_act.setChecked(self.settings.show_kernel_times)
        kt_act.triggered.connect(self._toggle_kernel_times)
        menu.addAction(kt_act)

        mini_act = QAction("Graph summary view", self)
        mini_act.triggered.connect(self._open_mini_summary)
        menu.addAction(mini_act)

        sender = self.sender()
        if isinstance(sender, QWidget):
            menu.exec(sender.mapToGlobal(pos))

    def _set_cpu_mode(self, mode: str) -> None:
        self.settings.cpu_graph_mode = mode
        self.settings.save()
        if self._snapshot:
            self._render_active_page(self._snapshot)

    def _toggle_kernel_times(self, checked: bool) -> None:
        self.settings.show_kernel_times = checked
        self.settings.save()
        if self._snapshot:
            self._render_active_page(self._snapshot)

    def _open_mini_summary(self) -> None:
        if self._mini_win is None:
            self._mini_win = SummaryMiniWindow("Performance Summary", self)
        if self._snapshot:
            self._update_mini_summary(self._snapshot)
        self._mini_win.show()
        self._mini_win.raise_()

    def _update_mini_summary(self, snap: SystemSnapshot) -> None:
        if self._mini_win is None or not self._mini_win.isVisible() or self._pal is None:
            return
        pal = self._pal
        k = self._active_key
        if k == "cpu":
            self._mini_win.update_view(
                f"CPU — {snap.cpu.utilization:.0f}% ({format_freq_ghz(snap.cpu.freq_mhz)})",
                list(snap.cpu.history), pal=pal, line=pal.cpu_line, fill=pal.cpu_fill, grid=pal.cpu_grid,
            )
        elif k == "mem":
            self._mini_win.update_view(
                f"Memory — {snap.memory.percent:.0f}%",
                list(snap.memory.history), pal=pal, line=pal.mem_line, fill=pal.mem_fill, grid=pal.mem_grid,
            )
        elif k.startswith("disk:"):
            d = next((x for x in snap.disks if f"disk:{x.device}" == k), None)
            if d:
                self._mini_win.update_view(
                    f"{d.display_name} — {d.active_percent:.0f}%",
                    list(d.active_history), pal=pal, line=pal.disk_line, fill=pal.disk_fill, grid=pal.disk_grid,
                )
        elif k.startswith("net:"):
            n = next((x for x in snap.networks if f"net:{x.interface}" == k), None)
            if n:
                peak = max(12500.0, max(n.recv_history, default=0.0), max(n.send_history, default=0.0)) * 1.15
                self._mini_win.update_view(
                    f"{n.conn_type} — R: {format_net_rate(n.recv_bps, self.settings.network_unit)}",
                    list(n.recv_history), secondary=list(n.send_history),
                    pal=pal, line=pal.net_line, fill=pal.net_fill, grid=pal.net_grid, max_val=peak,
                    top_right=format_net_rate(peak, self.settings.network_unit),
                )
        elif k.startswith("gpu:"):
            g = next((x for x in snap.gpus if f"gpu:{x.index}" == k), None)
            if g:
                self._mini_win.update_view(
                    f"GPU {g.index} — {g.utilization:.0f}%",
                    list(g.util_history), pal=pal, line=pal.gpu_line, fill=pal.gpu_fill, grid=pal.gpu_grid,
                )

    def _copy_current_summary(self) -> None:
        if not self._snapshot:
            return
        s = self._snapshot
        lines = [
            f"CPU: {s.cpu.model_name} | {s.cpu.utilization:.0f}% | {format_freq_ghz(s.cpu.freq_mhz)}",
            f"Memory: {format_gb(s.memory.used, 1)} / {format_gb(s.memory.total, 1)} ({s.memory.percent:.0f}%)",
        ]
        for d in s.disks:
            lines.append(f"{d.display_name}: {d.model} | Active {d.active_percent:.0f}% | R {format_disk_rate_auto(d.read_bps)} W {format_disk_rate_auto(d.write_bps)}")
        for g in s.gpus:
            lines.append(f"GPU {g.index}: {g.name} | {g.utilization:.0f}% | VRAM {g.vram_used_mb/1024:.1f}/{g.vram_total_mb/1024:.1f} GB")
        QApplication.clipboard().setText("\n".join(lines))
