"""Real-time hardware telemetry collector: CPU, Memory, Disks, Network, GPUs."""

from __future__ import annotations

import collections
import glob
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Deque

import psutil

HISTORY_LEN = 60


def _run(cmd: list[str], timeout: float = 2.0) -> str:
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return res.stdout or ""
    except Exception:
        return ""


def _read_text(path: str | Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


@dataclass
class CpuMetrics:
    model_name: str = "Unknown CPU"
    utilization: float = 0.0
    kernel_util: float = 0.0
    per_core: list[float] = field(default_factory=list)
    freq_mhz: float = 0.0
    base_mhz: float = 0.0
    max_mhz: float = 0.0
    sockets: int = 1
    physical_cores: int = 1
    logical_processors: int = 1
    virtualization: str = "Unknown"
    l1_cache: str = "—"
    l2_cache: str = "—"
    l3_cache: str = "—"
    processes: int = 0
    threads: int = 0
    handles: int = 0
    uptime_sec: float = 0.0
    temp_c: float | None = None
    history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    kernel_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    per_core_history: list[Deque[float]] = field(default_factory=list)


@dataclass
class MemoryMetrics:
    total: int = 0
    available: int = 0
    used: int = 0
    free: int = 0
    buffers: int = 0
    cached: int = 0
    active: int = 0
    inactive: int = 0
    committed: int = 0
    commit_limit: int = 0
    swap_total: int = 0
    swap_used: int = 0
    percent: float = 0.0
    hardware_reserved: int = 0
    speed_mt_s: str = "N/A"
    slots_used: str = "N/A"
    form_factor: str = "N/A"
    history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))


@dataclass
class DiskMetrics:
    device: str = ""
    display_name: str = ""
    model: str = ""
    disk_type: str = "SSD"  # SSD (NVMe), SSD (SATA), HDD
    capacity: int = 0
    formatted: int = 0
    is_system: bool = False
    has_swap: bool = False
    active_percent: float = 0.0
    read_bps: float = 0.0
    write_bps: float = 0.0
    avg_resp_ms: float = 0.0
    temp_c: float | None = None
    active_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    read_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    write_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))


@dataclass
class NetworkMetrics:
    interface: str = ""
    display_name: str = ""
    conn_type: str = "Ethernet"  # Wi-Fi, Ethernet, Loopback
    adapter_name: str = ""
    ssid: str = ""
    ipv4: str = "—"
    ipv6: str = "—"
    mac: str = "—"
    link_speed_mbps: int = 0
    mtu: int = 0
    is_up: bool = False
    send_bps: float = 0.0
    recv_bps: float = 0.0
    send_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    recv_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))


@dataclass
class GpuMetrics:
    index: int = 0
    name: str = "GPU"
    vendor: str = "Unknown"
    driver_version: str = "—"
    cuda_version: str = "—"
    pci_bus: str = "—"
    pcie_link: str = "—"
    utilization: float = 0.0
    mem_ctrl_util: float = 0.0
    encode_util: float = 0.0
    decode_util: float = 0.0
    vram_total_mb: float = 0.0
    vram_used_mb: float = 0.0
    vram_free_mb: float = 0.0
    vram_reserved_mb: float = 0.0
    shared_total_mb: float = 0.0
    shared_used_mb: float = 0.0
    temp_c: float | None = None
    power_w: float | None = None
    power_limit_w: float | None = None
    clock_sm_mhz: float | None = None
    clock_mem_mhz: float | None = None
    util_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    mem_ctrl_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    encode_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    decode_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))
    vram_history: Deque[float] = field(default_factory=lambda: collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN))


@dataclass
class SystemSnapshot:
    timestamp: float
    cpu: CpuMetrics
    memory: MemoryMetrics
    disks: list[DiskMetrics]
    networks: list[NetworkMetrics]
    gpus: list[GpuMetrics]


class SystemMetricsCollector:
    """Collects hardware performance metrics with low overhead."""

    def __init__(self) -> None:
        self.cpu = CpuMetrics()
        self.memory = MemoryMetrics()
        self.disks: list[DiskMetrics] = []
        self.networks: list[NetworkMetrics] = []
        self.gpus: list[GpuMetrics] = []

        self._last_time = time.monotonic()
        self._last_cpu_times = psutil.cpu_times()
        self._last_per_core = psutil.cpu_times(percpu=True)
        self._last_diskstats: dict[str, tuple[int, ...]] = self._read_diskstats()
        self._last_net_io = psutil.net_io_counters(pernic=True) or {}
        self._last_sensor_time = 0.0
        self._cached_temps: dict[str, float] = {}
        self._last_gpu_static = 0.0
        self._last_net_static = 0.0
        self._has_nvidia = False
        self._disk_index_map: dict[str, DiskMetrics] = {}
        self._net_index_map: dict[str, NetworkMetrics] = {}
        self._boot_time = psutil.boot_time()

        self._init_static_cpu()
        self._init_static_memory()
        self._init_static_disks()
        self._init_gpus()
        self._update_network_static()

        # Prime per-core deques
        n_logical = max(1, self.cpu.logical_processors)
        self.cpu.per_core_history = [
            collections.deque([0.0] * HISTORY_LEN, maxlen=HISTORY_LEN)
            for _ in range(n_logical)
        ]

    # ── Static Discovery ───────────────────────────────────────────────────
    def _init_static_cpu(self) -> None:
        self.cpu.physical_cores = psutil.cpu_count(logical=False) or 1
        self.cpu.logical_processors = psutil.cpu_count(logical=True) or 1
        freq = psutil.cpu_freq()
        if freq:
            self.cpu.freq_mhz = freq.current
            self.cpu.max_mhz = freq.max or freq.current
            self.cpu.base_mhz = freq.min or freq.current

        out = _run(["lscpu"])
        if out:
            kv: dict[str, str] = {}
            for line in out.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    kv[k.strip().lower()] = v.strip()
            self.cpu.model_name = kv.get("model name", self.cpu.model_name)
            try:
                self.cpu.sockets = int(kv.get("socket(s)", "1"))
            except ValueError:
                pass
            virt = kv.get("virtualization", "")
            self.cpu.virtualization = f"Enabled ({virt})" if virt else "Disabled"
            # L1 = L1d + L1i if present
            l1d = kv.get("l1d cache", "")
            l1i = kv.get("l1i cache", "")
            if l1d and l1i:
                self.cpu.l1_cache = f"{l1d.split('(')[0].strip()} + {l1i.split('(')[0].strip()}"
            elif l1d:
                self.cpu.l1_cache = l1d.split("(")[0].strip()
            elif kv.get("l1 cache"):
                self.cpu.l1_cache = kv["l1 cache"].split("(")[0].strip()
            if kv.get("l2 cache"):
                self.cpu.l2_cache = kv["l2 cache"].split("(")[0].strip()
            if kv.get("l3 cache"):
                self.cpu.l3_cache = kv["l3 cache"].split("(")[0].strip()
            if "cpu max mhz" in kv:
                try:
                    self.cpu.max_mhz = float(kv["cpu max mhz"])
                except ValueError:
                    pass
        if self.cpu.model_name == "Unknown CPU":
            for line in _read_text("/proc/cpuinfo").splitlines():
                if line.startswith("model name"):
                    self.cpu.model_name = line.split(":", 1)[1].strip()
                    break

    def _init_static_memory(self) -> None:
        vm = psutil.virtual_memory()
        self.memory.total = vm.total
        # Check DMI/dmidecode if readable without elevation
        out = _run(["dmidecode", "-t", "memory"], timeout=1.5)
        if "Speed:" in out:
            speeds = re.findall(r"Speed:\s*(\d+\s*MT/s|\d+\s*MHz)", out)
            configured = re.findall(r"Configured Memory Speed:\s*(\d+\s*MT/s|\d+\s*MHz)", out)
            ff = re.findall(r"Form Factor:\s*(.+)", out)
            total_slots = len(re.findall(r"Memory Device", out))
            used_slots = len([s for s in speeds if not s.startswith("Unknown")])
            if configured:
                self.memory.speed_mt_s = configured[0].strip()
            elif speeds:
                self.memory.speed_mt_s = speeds[0].strip()
            if total_slots:
                self.memory.slots_used = f"{used_slots} of {total_slots}"
            if ff:
                self.memory.form_factor = ff[0].strip()
        else:
            # Estimate installed round-GB minus usable as hardware reserved
            total_gb = vm.total / (1024 ** 3)
            for std in (4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 256):
                if std >= total_gb and (std - total_gb) <= std * 0.15:
                    self.memory.hardware_reserved = max(0, int((std - total_gb) * (1024 ** 3)))
                    break

    def _init_static_disks(self) -> None:
        self.disks.clear()
        self._disk_index_map.clear()

        root_dev = ""
        swap_devs: set[str] = set()
        for part in psutil.disk_partitions(all=False):
            if part.mountpoint == "/":
                root_dev = os.path.basename(part.device)
        for line in _read_text("/proc/swaps").splitlines()[1:]:
            parts = line.split()
            if parts:
                swap_devs.add(os.path.basename(parts[0]))

        out = _run(["lsblk", "-J", "-b", "-o", "NAME,KNAME,MODEL,SIZE,TYPE,ROTA,TRAN,MOUNTPOINT,RM"])
        if out:
            try:
                data = json.loads(out)
                idx = 0
                for dev in data.get("blockdevices", []):
                    if dev.get("type") != "disk":
                        continue
                    name = dev.get("name", "")
                    if name.startswith(("loop", "ram", "zram", "sr")):
                        continue
                    size = int(dev.get("size") or 0)
                    if size <= 0:
                        continue
                    rota = bool(dev.get("rota"))
                    tran = (dev.get("tran") or "").lower()
                    if tran == "nvme" or name.startswith("nvme"):
                        dtype = "SSD (NVMe)"
                    elif rota:
                        dtype = "HDD"
                    elif tran == "usb":
                        dtype = "USB Drive"
                    else:
                        dtype = "SSD (SATA)"

                    children = dev.get("children") or []
                    is_sys = False
                    has_swap = False
                    formatted = 0
                    for ch in children:
                        cname = ch.get("name", "")
                        if ch.get("mountpoint") == "/" or (root_dev and root_dev.startswith(name)):
                            is_sys = True
                        if cname in swap_devs or ch.get("mountpoint") == "[SWAP]":
                            has_swap = True
                        if ch.get("mountpoint"):
                            formatted += int(ch.get("size") or 0)
                        for sub in ch.get("children") or []:
                            if sub.get("mountpoint") == "/":
                                is_sys = True
                            if sub.get("name", "") in swap_devs:
                                has_swap = True
                            if sub.get("mountpoint"):
                                formatted += int(sub.get("size") or 0)
                    if dev.get("mountpoint") == "/":
                        is_sys = True
                    if formatted == 0:
                        formatted = sum(int(c.get("size") or 0) for c in children) or size

                    model = (dev.get("model") or name).strip()
                    dm = DiskMetrics(
                        device=name,
                        display_name=f"Disk {idx} ({name})",
                        model=model,
                        disk_type=dtype,
                        capacity=size,
                        formatted=formatted,
                        is_system=is_sys,
                        has_swap=has_swap,
                    )
                    self.disks.append(dm)
                    self._disk_index_map[name] = dm
                    idx += 1
            except json.JSONDecodeError:
                pass

    def _init_gpus(self) -> None:
        self.gpus.clear()
        out = _run(
            [
                "nvidia-smi",
                "--query-gpu=index,name,driver_version,pci.bus_id,memory.total",
                "--format=csv,noheader,nounits",
            ],
            timeout=2.5,
        )
        if out.strip():
            self._has_nvidia = True
            cuda_ver = "—"
            q_out = _run(["nvidia-smi", "-q", "-d", "COMPUTE"], timeout=2.0)
            m = re.search(r"CUDA (?:UMD )?Version\s*:\s*([\d.]+)", q_out)
            if m:
                cuda_ver = m.group(1)
            for line in out.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) < 5:
                    continue
                try:
                    idx = int(parts[0])
                    mem_total = float(parts[4])
                except ValueError:
                    continue
                self.gpus.append(
                    GpuMetrics(
                        index=idx,
                        name=parts[1],
                        vendor="NVIDIA",
                        driver_version=parts[2],
                        cuda_version=cuda_ver,
                        pci_bus=parts[3],
                        vram_total_mb=mem_total,
                    )
                )
            return

        # Fallback: AMD / Intel via /sys/class/drm
        idx = 0
        for card_path in sorted(glob.glob("/sys/class/drm/card[0-9]")):
            dev_dir = Path(card_path) / "device"
            vendor_id = _read_text(dev_dir / "vendor").lower()
            if vendor_id == "0x1002":
                vendor = "AMD"
            elif vendor_id == "0x8086":
                vendor = "Intel"
            elif vendor_id == "0x10de":
                vendor = "NVIDIA"
            else:
                continue
            name = f"{vendor} Graphics"
            lspci = _run(["lspci", "-mm", "-s", os.path.basename(os.path.realpath(dev_dir))])
            if lspci.strip():
                tokens = re.findall(r'"([^"]*)"', lspci)
                if len(tokens) >= 3:
                    name = f"{tokens[1]} {tokens[2]}".strip()
            vram_b = _read_text(dev_dir / "mem_info_vram_total")
            vram_mb = float(vram_b) / (1024 * 1024) if vram_b.isdigit() else 0.0
            self.gpus.append(
                GpuMetrics(
                    index=idx,
                    name=name,
                    vendor=vendor,
                    pci_bus=os.path.basename(os.path.realpath(dev_dir)),
                    vram_total_mb=vram_mb,
                )
            )
            idx += 1

    # ── Reading helpers ────────────────────────────────────────────────────
    @staticmethod
    def _read_diskstats() -> dict[str, tuple[int, ...]]:
        stats: dict[str, tuple[int, ...]] = {}
        for line in _read_text("/proc/diskstats").splitlines():
            parts = line.split()
            if len(parts) >= 14:
                name = parts[2]
                try:
                    stats[name] = tuple(int(x) for x in parts[3:14])
                except ValueError:
                    pass
        return stats

    def _update_sensors(self, now: float) -> None:
        if now - self._last_sensor_time < 2.0 and self._cached_temps:
            return
        self._last_sensor_time = now
        temps: dict[str, float] = {}
        try:
            all_temps = psutil.sensors_temperatures(fahrenheit=False) or {}
            for chip, entries in all_temps.items():
                for e in entries:
                    if e.current is not None and e.current > 0:
                        key = f"{chip}:{e.label or 'temp'}".lower()
                        temps[key] = float(e.current)
        except Exception:
            pass
        self._cached_temps = temps

        # CPU temp
        cpu_t = None
        for prefer in ("k10temp:tctl", "k10temp:tdie", "coretemp:package id 0", "zenpower:tctl"):
            if prefer in temps:
                cpu_t = temps[prefer]
                break
        if cpu_t is None:
            for k, v in temps.items():
                if any(tok in k for tok in ("k10temp", "coretemp", "acpitz", "cpu")):
                    cpu_t = v
                    break
        self.cpu.temp_c = cpu_t

        # Disk temps
        for dm in self.disks:
            if dm.device.startswith("nvme"):
                for k, v in temps.items():
                    if "nvme" in k and ("composite" in k or "sensor" in k):
                        dm.temp_c = v
                        break
            else:
                for k, v in temps.items():
                    if "drivetemp" in k or dm.device.lower() in k:
                        dm.temp_c = v
                        break

    def _update_network_static(self) -> None:
        addrs = psutil.net_if_addrs() or {}
        stats = psutil.net_if_stats() or {}
        real_ifaces = [name for name in sorted(addrs.keys()) if name != "lo"]
        if not real_ifaces:
            # Show loopback gracefully when offline / isolated
            real_ifaces = ["lo"] if "lo" in addrs else []

        # Remove disappeared interfaces
        for stale in list(self._net_index_map.keys()):
            if stale not in real_ifaces:
                del self._net_index_map[stale]

        for iface in real_ifaces:
            is_wifi = Path(f"/sys/class/net/{iface}/wireless").exists() or iface.startswith(("wl", "wlan"))
            if iface == "lo":
                ctype = "Loopback"
                display = "Loopback (Offline)"
            elif is_wifi:
                ctype = "Wi-Fi"
                display = f"Wi-Fi ({iface})"
            elif iface.startswith(("docker", "br-", "virbr", "veth", "tun", "tap")):
                ctype = "Virtual"
                display = f"Virtual ({iface})"
            else:
                ctype = "Ethernet"
                display = f"Ethernet ({iface})"

            nm = self._net_index_map.get(iface)
            if nm is None:
                nm = NetworkMetrics(interface=iface, display_name=display, conn_type=ctype)
                self._net_index_map[iface] = nm
            nm.display_name = display
            nm.conn_type = ctype

            # IPs & MAC
            nm.ipv4 = "—"
            nm.ipv6 = "—"
            nm.mac = "—"
            for a in addrs.get(iface, []):
                if a.family.name == "AF_INET":
                    nm.ipv4 = a.address
                elif a.family.name == "AF_INET6" and not a.address.startswith("fe80::"):
                    nm.ipv6 = a.address.split("%")[0]
                elif a.family.name == "AF_PACKET":
                    nm.mac = a.address
            if nm.ipv6 == "—":
                for a in addrs.get(iface, []):
                    if a.family.name == "AF_INET6":
                        nm.ipv6 = a.address.split("%")[0]
                        break

            st = stats.get(iface)
            if st:
                nm.is_up = bool(st.isup)
                nm.link_speed_mbps = int(st.speed or 0)
                nm.mtu = int(st.mtu or 0)

            # Hardware adapter name via sysfs/uevent
            driver_link = Path(f"/sys/class/net/{iface}/device/driver")
            if driver_link.exists():
                nm.adapter_name = os.path.basename(os.path.realpath(driver_link))
            else:
                nm.adapter_name = "Local Loopback Interface" if iface == "lo" else iface

            if is_wifi and nm.is_up:
                ssid = _run(["iwgetid", "-r", iface], timeout=0.6).strip()
                if not ssid:
                    nm_out = _run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"], timeout=0.8)
                    for line in nm_out.splitlines():
                        if line.startswith("yes:"):
                            ssid = line.split(":", 1)[1].strip()
                            break
                nm.ssid = ssid or "Connected"
            else:
                nm.ssid = ""

        # Order: Wi-Fi/Ethernet up first, then others
        self.networks = sorted(
            self._net_index_map.values(),
            key=lambda n: (
                0 if n.conn_type in ("Wi-Fi", "Ethernet") and n.is_up else 1 if n.conn_type != "Loopback" else 2,
                n.display_name,
            ),
        )

    def _update_gpus(self) -> None:
        if self._has_nvidia and self.gpus:
            out = _run(
                [
                    "nvidia-smi",
                    "--query-gpu=index,utilization.gpu,utilization.memory,utilization.encoder,utilization.decoder,"
                    "memory.total,memory.used,memory.free,temperature.gpu,power.draw,power.limit,"
                    "clocks.sm,clocks.mem,pcie.link.gen.current,pcie.link.width.current",
                    "--format=csv,noheader,nounits",
                ],
                timeout=2.0,
            )
            by_idx = {g.index: g for g in self.gpus}
            for line in out.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) < 15:
                    continue
                try:
                    idx = int(parts[0])
                except ValueError:
                    continue
                g = by_idx.get(idx)
                if not g:
                    continue

                def _f(val: str) -> float | None:
                    try:
                        return float(val)
                    except ValueError:
                        return None

                g.utilization = _f(parts[1]) or 0.0
                g.mem_ctrl_util = _f(parts[2]) or 0.0
                g.encode_util = _f(parts[3]) or 0.0
                g.decode_util = _f(parts[4]) or 0.0
                g.vram_total_mb = _f(parts[5]) or g.vram_total_mb
                g.vram_used_mb = _f(parts[6]) or 0.0
                g.vram_free_mb = _f(parts[7]) or 0.0
                g.vram_reserved_mb = max(0.0, g.vram_total_mb - g.vram_used_mb - g.vram_free_mb)
                g.temp_c = _f(parts[8])
                g.power_w = _f(parts[9])
                g.power_limit_w = _f(parts[10])
                g.clock_sm_mhz = _f(parts[11])
                g.clock_mem_mhz = _f(parts[12])
                gen, width = parts[13], parts[14]
                if gen and width and gen != "[N/A]":
                    g.pcie_link = f"PCIe Gen {gen} ×{width}"
                g.util_history.append(g.utilization)
                g.mem_ctrl_history.append(g.mem_ctrl_util)
                g.encode_history.append(g.encode_util)
                g.decode_history.append(g.decode_util)
                vram_pct = (g.vram_used_mb / g.vram_total_mb * 100.0) if g.vram_total_mb > 0 else 0.0
                g.vram_history.append(vram_pct)
            return

        # AMD sysfs fallback
        for g in self.gpus:
            if g.vendor == "AMD":
                card_dir = Path(f"/sys/class/drm/card{g.index}/device")
                busy = _read_text(card_dir / "gpu_busy_percent")
                g.utilization = float(busy) if busy.isdigit() else 0.0
                v_used = _read_text(card_dir / "mem_info_vram_used")
                v_tot = _read_text(card_dir / "mem_info_vram_total")
                if v_used.isdigit() and v_tot.isdigit():
                    g.vram_used_mb = float(v_used) / (1024 * 1024)
                    g.vram_total_mb = float(v_tot) / (1024 * 1024)
                    g.vram_free_mb = max(0.0, g.vram_total_mb - g.vram_used_mb)
                g.util_history.append(g.utilization)
                vram_pct = (g.vram_used_mb / g.vram_total_mb * 100.0) if g.vram_total_mb > 0 else 0.0
                g.vram_history.append(vram_pct)

    # ── Main Sample ────────────────────────────────────────────────────────
    def sample(self) -> SystemSnapshot:
        now = time.monotonic()
        dt = max(0.1, now - self._last_time)
        self._last_time = now

        # ── CPU ──
        cur_times = psutil.cpu_times()
        prev_times = self._last_cpu_times
        self._last_cpu_times = cur_times

        total_d = sum(cur_times) - sum(prev_times)
        if total_d > 0:
            idle_d = (cur_times.idle - prev_times.idle) + (getattr(cur_times, "iowait", 0.0) - getattr(prev_times, "iowait", 0.0))
            sys_d = getattr(cur_times, "system", 0.0) - getattr(prev_times, "system", 0.0)
            self.cpu.utilization = max(0.0, min(100.0, (1.0 - idle_d / total_d) * 100.0))
            self.cpu.kernel_util = max(0.0, min(self.cpu.utilization, (sys_d / total_d) * 100.0))

        cur_pc = psutil.cpu_times(percpu=True)
        prev_pc = self._last_per_core
        self._last_per_core = cur_pc
        per_core_vals: list[float] = []
        for i, (c, p) in enumerate(zip(cur_pc, prev_pc)):
            td = sum(c) - sum(p)
            if td > 0:
                id_ = (c.idle - p.idle) + (getattr(c, "iowait", 0.0) - getattr(p, "iowait", 0.0))
                val = max(0.0, min(100.0, (1.0 - id_ / td) * 100.0))
            else:
                val = 0.0
            per_core_vals.append(val)
            if i < len(self.cpu.per_core_history):
                self.cpu.per_core_history[i].append(val)
        self.cpu.per_core = per_core_vals

        freq = psutil.cpu_freq()
        if freq:
            self.cpu.freq_mhz = freq.current
        self.cpu.history.append(self.cpu.utilization)
        self.cpu.kernel_history.append(self.cpu.kernel_util)

        # Handles (system-wide open FDs)
        file_nr = _read_text("/proc/sys/fs/file-nr").split()
        if file_nr and file_nr[0].isdigit():
            self.cpu.handles = int(file_nr[0])

        self.cpu.uptime_sec = max(0.0, time.time() - self._boot_time)

        # ── Memory ──
        vm = psutil.virtual_memory()
        sm = psutil.swap_memory()
        self.memory.total = vm.total
        self.memory.available = vm.available
        self.memory.used = vm.total - vm.available
        self.memory.free = vm.free
        self.memory.buffers = getattr(vm, "buffers", 0)
        self.memory.cached = getattr(vm, "cached", 0)
        self.memory.active = getattr(vm, "active", 0)
        self.memory.inactive = getattr(vm, "inactive", 0)
        self.memory.swap_total = sm.total
        self.memory.swap_used = sm.used
        self.memory.committed = self.memory.used + sm.used
        self.memory.commit_limit = vm.total + sm.total
        self.memory.percent = float(vm.percent)
        self.memory.history.append(self.memory.percent)

        # ── Disks ──
        cur_ds = self._read_diskstats()
        prev_ds = self._last_diskstats
        self._last_diskstats = cur_ds
        for dm in self.disks:
            c = cur_ds.get(dm.device)
            p = prev_ds.get(dm.device)
            if c and p:
                # fields in /proc/diskstats[3:]:
                # 0:reads, 1:r_merged, 2:r_sectors, 3:r_ms, 4:writes, 5:w_merged, 6:w_sectors, 7:w_ms, 8:inflight, 9:io_ms, 10:weighted_io_ms
                r_sec = max(0, c[2] - p[2])
                w_sec = max(0, c[6] - p[6])
                io_ms = max(0, c[9] - p[9])
                r_ops = max(0, c[0] - p[0])
                w_ops = max(0, c[4] - p[4])
                r_ms = max(0, c[3] - p[3])
                w_ms = max(0, c[7] - p[7])
                dm.read_bps = (r_sec * 512.0) / dt
                dm.write_bps = (w_sec * 512.0) / dt
                dm.active_percent = max(0.0, min(100.0, (io_ms / (dt * 1000.0)) * 100.0))
                total_ops = r_ops + w_ops
                dm.avg_resp_ms = ((r_ms + w_ms) / total_ops) if total_ops > 0 else 0.0
                dm.active_history.append(dm.active_percent)
                dm.read_history.append(dm.read_bps)
                dm.write_history.append(dm.write_bps)

        # ── Network ──
        if now - self._last_net_static > 5.0:
            self._last_net_static = now
            self._update_network_static()

        cur_net = psutil.net_io_counters(pernic=True) or {}
        prev_net = self._last_net_io
        self._last_net_io = cur_net
        for nm in self.networks:
            c = cur_net.get(nm.interface)
            p = prev_net.get(nm.interface)
            if c and p:
                nm.send_bps = max(0.0, (c.bytes_sent - p.bytes_sent) / dt)
                nm.recv_bps = max(0.0, (c.bytes_recv - p.bytes_recv) / dt)
            else:
                nm.send_bps = 0.0
                nm.recv_bps = 0.0
            nm.send_history.append(nm.send_bps)
            nm.recv_history.append(nm.recv_bps)

        # ── Sensors & GPU ──
        self._update_sensors(now)
        self._update_gpus()

        return SystemSnapshot(
            timestamp=now,
            cpu=self.cpu,
            memory=self.memory,
            disks=list(self.disks),
            networks=list(self.networks),
            gpus=list(self.gpus),
        )
