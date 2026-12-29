"""Process & grouped-app collector plus real process control actions."""

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil

# Well-known desktop app friendly names for grouping like Windows Task Manager
KNOWN_APPS: dict[str, str] = {
    "chrome": "Google Chrome",
    "google-chrome": "Google Chrome",
    "chromium": "Chromium",
    "firefox": "Firefox",
    "firefox-esr": "Firefox",
    "brave": "Brave Browser",
    "msedge": "Microsoft Edge",
    "code": "Visual Studio Code",
    "antigravity": "Antigravity",
    "dolphin": "Dolphin File Manager",
    "konsole": "Konsole",
    "kate": "Kate",
    "kwrite": "KWrite",
    "plasmashell": "KDE Plasma Shell",
    "kwin_wayland": "KWin Window Manager",
    "kwin_x11": "KWin Window Manager",
    "spectacle": "Spectacle",
    "ark": "Ark",
    "okular": "Okular",
    "gwenview": "Gwenview",
    "vlc": "VLC media player",
    "spotify": "Spotify",
    "discord": "Discord",
    "slack": "Slack",
    "telegram-desktop": "Telegram Desktop",
    "libreoffice": "LibreOffice",
    "soffice.bin": "LibreOffice",
    "thunderbird": "Thunderbird",
    "steam": "Steam",
    "obs": "OBS Studio",
    "gimp": "GIMP",
    "blender": "Blender",
    "inkscape": "Inkscape",
    "alacritty": "Alacritty",
    "kitty": "Kitty",
    "gnome-terminal": "Terminal",
    "systemsettings": "System Settings",
    "plasma-systemmonitor": "System Monitor",
    "discover": "Discover",
    "plasma-discover": "Discover",
    "ksysguard": "KSysGuard",
    "nautilus": "Files",
    "python3": "Python",
    "node": "Node.js",
}

DESKTOP_GUI_KEYWORDS = {
    "chrome", "google-chrome", "chromium", "firefox", "brave", "msedge",
    "code", "antigravity", "dolphin", "konsole", "kate", "kwrite",
    "spectacle", "ark", "okular", "gwenview", "vlc", "spotify", "discord",
    "slack", "telegram", "libreoffice", "soffice.bin", "thunderbird",
    "steam", "obs", "gimp", "blender", "inkscape", "alacritty", "kitty",
    "systemsettings", "discover", "plasma-discover", "plasma-systemmonitor",
    "nautilus", "cursor", "zed", "subl", "idea", "pycharm",
}


@dataclass
class ProcessEntry:
    pid: int
    ppid: int
    name: str
    display_name: str
    group_key: str
    category: str  # "app", "background", "system"
    status: str  # "Running", "Sleeping", "Stopped", "Zombie", "Idle"
    username: str
    cpu_percent: float = 0.0
    cpu_time: float = 0.0
    memory_bytes: int = 0
    memory_percent: float = 0.0
    disk_read_bps: float = 0.0
    disk_write_bps: float = 0.0
    disk_read_total: int = 0
    disk_write_total: int = 0
    gpu_percent: float = 0.0
    gpu_mem_mb: float = 0.0
    gpu_engine: str = ""
    threads: int = 1
    handles: int = 0
    nice: int = 0
    exe: str = ""
    cmdline: str = ""
    create_time: float = 0.0
    efficiency_mode: bool = False
    is_suspended: bool = False


@dataclass
class ProcessGroup:
    key: str
    display_name: str
    category: str
    icon_hint: str
    processes: list[ProcessEntry] = field(default_factory=list)
    cpu_percent: float = 0.0
    memory_bytes: int = 0
    memory_percent: float = 0.0
    disk_bps: float = 0.0
    gpu_percent: float = 0.0
    gpu_engine: str = ""
    efficiency_mode: bool = False
    is_suspended: bool = False

    @property
    def primary_pid(self) -> int:
        # Prefer the process with highest memory or lowest PID in group
        if not self.processes:
            return 0
        return max(self.processes, key=lambda p: (p.memory_bytes, -p.pid)).pid


@dataclass
class ProcessSnapshot:
    processes: list[ProcessEntry]
    apps: list[ProcessGroup]
    background: list[ProcessGroup]
    system: list[ProcessGroup]
    total_processes: int
    total_threads: int
    total_cpu_pct: float
    total_mem_pct: float
    total_gpu_pct: float


def _friendly_name(name: str, exe: str) -> str:
    low = name.lower().strip()
    if low in KNOWN_APPS:
        return KNOWN_APPS[low]
    for k, v in KNOWN_APPS.items():
        if low.startswith(k) and len(k) >= 4:
            return v
    if exe:
        base = os.path.basename(exe).lower()
        if base in KNOWN_APPS:
            return KNOWN_APPS[base]
    return name


def _group_key(name: str, exe: str) -> str:
    friendly = _friendly_name(name, exe)
    if friendly != name:
        return friendly.lower()
    # Normalize chrome/code helper names
    low = name.lower()
    if "chrome" in low:
        return "google chrome"
    if "electron" in low and exe:
        parent_name = os.path.basename(os.path.dirname(exe)).lower()
        if parent_name and parent_name not in ("bin", "usr", "lib", "opt"):
            return parent_name
    return low


def _map_status(raw: str) -> str:
    return {
        "running": "Running",
        "sleeping": "Sleeping",
        "disk-sleep": "Disk sleep",
        "stopped": "Suspended",
        "tracing-stop": "Stopped",
        "zombie": "Zombie",
        "idle": "Idle",
        "dead": "Dead",
    }.get(raw, raw.capitalize() if raw else "Running")


class ProcessCollector:
    """Collects per-process metrics, IO deltas, GPU engine usage, and groups."""

    def __init__(self) -> None:
        self._last_time = time.monotonic()
        self._prev_cpu: dict[int, float] = {}
        self._prev_io: dict[int, tuple[int, int]] = {}
        self._last_gpu_poll = 0.0
        self._gpu_by_pid: dict[int, tuple[float, float, str]] = {}
        self._total_mem = max(1, psutil.virtual_memory().total)
        self._logical_cpus = max(1, psutil.cpu_count(logical=True) or 1)
        self._my_uid = os.getuid()
        self._has_nvidia = self._check_nvidia()

    @staticmethod
    def _check_nvidia() -> bool:
        try:
            r = subprocess.run(["which", "nvidia-smi"], capture_output=True, timeout=1.0, check=False)
            return r.returncode == 0
        except Exception:
            return False

    def _poll_gpu_processes(self, now: float) -> None:
        if not self._has_nvidia or (now - self._last_gpu_poll < 2.0):
            return
        self._last_gpu_poll = now
        mapping: dict[int, tuple[float, float, str]] = {}
        try:
            # Used VRAM per PID
            r_mem = subprocess.run(
                ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            for line in (r_mem.stdout or "").splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) == 2 and parts[0].isdigit():
                    pid = int(parts[0])
                    try:
                        mem = float(parts[1])
                    except ValueError:
                        mem = 0.0
                    mapping[pid] = (0.0, mem, "Compute")
        except Exception:
            pass
        try:
            # Utilization per PID via pmon
            r_pmon = subprocess.run(
                ["nvidia-smi", "pmon", "-c", "1", "-s", "u"],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            for line in (r_pmon.stdout or "").splitlines():
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = s.split()
                if len(parts) >= 8 and parts[1].isdigit():
                    pid = int(parts[1])
                    ptype = parts[2]
                    def _p(v: str) -> float:
                        return float(v) if v.isdigit() else 0.0
                    sm = _p(parts[3])
                    enc = _p(parts[5])
                    dec = _p(parts[6])
                    top = max(sm, enc, dec)
                    if enc >= sm and enc >= dec and enc > 0:
                        eng = "Video Encode"
                    elif dec >= sm and dec > 0:
                        eng = "Video Decode"
                    elif "G" in ptype:
                        eng = "3D"
                    else:
                        eng = "Compute"
                    prev_mem = mapping.get(pid, (0.0, 0.0, eng))[1]
                    mapping[pid] = (top, prev_mem, eng)
        except Exception:
            pass
        self._gpu_by_pid = mapping

    def sample(self) -> ProcessSnapshot:
        now = time.monotonic()
        dt = max(0.1, now - self._last_time)
        self._last_time = now
        self._poll_gpu_processes(now)

        entries: list[ProcessEntry] = []
        new_cpu: dict[int, float] = {}
        new_io: dict[int, tuple[int, int]] = {}
        total_threads = 0

        attrs = [
            "pid", "ppid", "name", "username", "status",
            "cpu_times", "memory_info", "num_threads",
            "nice", "exe", "cmdline", "create_time",
        ]
        for proc in psutil.process_iter(attrs=attrs, ad_value=None):
            try:
                info = proc.info
                pid = info["pid"]
                if pid is None:
                    continue
                name = info["name"] or f"pid-{pid}"
                ppid = info["ppid"] or 0
                username = info["username"] or "unknown"
                raw_status = info["status"] or ""
                status = _map_status(raw_status)
                exe = info["exe"] or ""
                cmd_list = info["cmdline"] or []
                cmdline = " ".join(cmd_list) if cmd_list else name

                # CPU time delta normalized across logical CPUs (just like Windows Task Manager 0-100%)
                ct = info["cpu_times"]
                total_ct = (ct.user + ct.system) if ct else 0.0
                new_cpu[pid] = total_ct
                prev_ct = self._prev_cpu.get(pid)
                if prev_ct is not None and total_ct >= prev_ct:
                    cpu_pct = ((total_ct - prev_ct) / (dt * self._logical_cpus)) * 100.0
                    cpu_pct = max(0.0, min(100.0, cpu_pct))
                else:
                    cpu_pct = 0.0

                mi = info["memory_info"]
                mem_bytes = int(mi.rss) if mi else 0
                mem_pct = (mem_bytes / self._total_mem) * 100.0

                threads = int(info["num_threads"] or 1)
                total_threads += threads

                nice = int(info["nice"] or 0)
                create_time = float(info["create_time"] or 0.0)

                # Handles (FDs) — cheap for owned processes
                handles = 0
                try:
                    if username == os.environ.get("USER") or self._my_uid == 0:
                        handles = proc.num_fds()
                except Exception:
                    pass

                # Disk I/O delta
                r_bps = w_bps = 0.0
                r_tot = w_tot = 0
                try:
                    io = proc.io_counters()
                    r_tot = int(io.read_bytes)
                    w_tot = int(io.write_bytes)
                    new_io[pid] = (r_tot, w_tot)
                    prev_pair = self._prev_io.get(pid)
                    if prev_pair is not None:
                        r_bps = max(0.0, (r_tot - prev_pair[0]) / dt)
                        w_bps = max(0.0, (w_tot - prev_pair[1]) / dt)
                except Exception:
                    pass

                # GPU info
                gpu_pct, gpu_mem, gpu_eng = self._gpu_by_pid.get(pid, (0.0, 0.0, ""))

                # Classify: App / Background / System
                friendly = _friendly_name(name, exe)
                gkey = _group_key(name, exe)
                low_name = name.lower()
                is_gui_name = (
                    any(k in low_name for k in DESKTOP_GUI_KEYWORDS)
                    or friendly in KNOWN_APPS.values()
                )
                if username in ("root", "systemd-resolve", "systemd-network", "systemd-timesync",
                                "messagebus", "syslog", "avahi", "colord", "rtkit", "polkitd",
                                "whoopsie", "cups-pk-helper", "kernoops", "dnsmasq", "gdm", "sddm",
                                "nobody"):
                    category = "system"
                elif is_gui_name and low_name not in ("plasmashell", "kwin_wayland", "kwin_x11"):
                    category = "app"
                elif username == os.environ.get("USER") and exe.startswith(("/usr/bin/", "/opt/", "/snap/", str(Path.home()))):
                    if any(tok in cmdline.lower() for tok in ("--type=renderer", "--type=gpu", "--type=utility")):
                        category = "app"
                    elif low_name in ("plasmashell", "kwin_wayland", "kwin_x11"):
                        category = "app"
                    else:
                        category = "background"
                else:
                    category = "background"

                eff = nice >= 10
                susp = raw_status == "stopped"

                entries.append(
                    ProcessEntry(
                        pid=pid,
                        ppid=ppid,
                        name=name,
                        display_name=friendly,
                        group_key=gkey,
                        category=category,
                        status="Suspended" if susp else status,
                        username=username,
                        cpu_percent=cpu_pct,
                        cpu_time=total_ct,
                        memory_bytes=mem_bytes,
                        memory_percent=mem_pct,
                        disk_read_bps=r_bps,
                        disk_write_bps=w_bps,
                        disk_read_total=r_tot,
                        disk_write_total=w_tot,
                        gpu_percent=gpu_pct,
                        gpu_mem_mb=gpu_mem,
                        gpu_engine=gpu_eng,
                        threads=threads,
                        handles=handles,
                        nice=nice,
                        exe=exe,
                        cmdline=cmdline,
                        create_time=create_time,
                        efficiency_mode=eff,
                        is_suspended=susp,
                    )
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        self._prev_cpu = new_cpu
        self._prev_io = new_io

        # Group processes by (category, group_key)
        # Promote background entries whose group_key matches an active app group
        app_keys = {e.group_key for e in entries if e.category == "app"}
        groups_map: dict[tuple[str, str], ProcessGroup] = {}
        for e in entries:
            cat = "app" if (e.category == "background" and e.group_key in app_keys) else e.category
            e.category = cat
            gk = (cat, e.group_key)
            g = groups_map.get(gk)
            if g is None:
                g = ProcessGroup(
                    key=e.group_key,
                    display_name=e.display_name,
                    category=cat,
                    icon_hint=e.name.lower(),
                )
                groups_map[gk] = g
            g.processes.append(e)
            g.cpu_percent += e.cpu_percent
            g.memory_bytes += e.memory_bytes
            g.memory_percent += e.memory_percent
            g.disk_bps += e.disk_read_bps + e.disk_write_bps
            g.gpu_percent += e.gpu_percent
            if e.gpu_engine and not g.gpu_engine:
                g.gpu_engine = e.gpu_engine
            if e.efficiency_mode:
                g.efficiency_mode = True
            if e.is_suspended:
                g.is_suspended = True

        apps = [g for g in groups_map.values() if g.category == "app"]
        bg = [g for g in groups_map.values() if g.category == "background"]
        sys_g = [g for g in groups_map.values() if g.category == "system"]

        total_cpu = min(100.0, sum(e.cpu_percent for e in entries))
        total_mem = min(100.0, psutil.virtual_memory().percent)
        total_gpu = min(100.0, sum(e.gpu_percent for e in entries))

        return ProcessSnapshot(
            processes=entries,
            apps=apps,
            background=bg,
            system=sys_g,
            total_processes=len(entries),
            total_threads=total_threads,
            total_cpu_pct=total_cpu,
            total_mem_pct=total_mem,
            total_gpu_pct=total_gpu,
        )


# ── Process Actions ────────────────────────────────────────────────────────
def end_task(pid: int, force: bool = False) -> tuple[bool, str]:
    try:
        proc = psutil.Process(pid)
        if force:
            proc.kill()
        else:
            proc.terminate()
        return True, f"Sent {'SIGKILL' if force else 'SIGTERM'} to PID {pid}."
    except psutil.NoSuchProcess:
        return True, f"Process {pid} already exited."
    except psutil.AccessDenied:
        return False, f"Permission denied for PID {pid}. Try running as administrator."
    except Exception as exc:
        return False, str(exc)


def kill_process_tree(pid: int, force: bool = False) -> tuple[bool, str]:
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        for ch in children:
            try:
                ch.kill() if force else ch.terminate()
            except Exception:
                pass
        parent.kill() if force else parent.terminate()
        return True, f"Terminated PID {pid} and {len(children)} child process(es)."
    except psutil.NoSuchProcess:
        return True, f"Process {pid} already exited."
    except psutil.AccessDenied:
        return False, f"Permission denied for PID {pid}."
    except Exception as exc:
        return False, str(exc)


def set_suspended(pid: int, suspend: bool) -> tuple[bool, str]:
    try:
        os.kill(pid, signal.SIGSTOP if suspend else signal.SIGCONT)
        return True, f"Process {pid} {'suspended' if suspend else 'resumed'}."
    except PermissionError:
        return False, f"Permission denied for PID {pid}."
    except ProcessLookupError:
        return False, f"Process {pid} not found."
    except Exception as exc:
        return False, str(exc)


def set_priority(pid: int, nice_value: int) -> tuple[bool, str]:
    try:
        proc = psutil.Process(pid)
        proc.nice(nice_value)
        return True, f"Priority (nice) of PID {pid} set to {nice_value}."
    except psutil.AccessDenied:
        return False, "Permission denied. Lowering nice below 0 requires root privileges."
    except psutil.NoSuchProcess:
        return False, f"Process {pid} not found."
    except Exception as exc:
        return False, str(exc)


def set_efficiency_mode(pid: int, enable: bool) -> tuple[bool, str]:
    return set_priority(pid, 10 if enable else 0)


def set_affinity(pid: int, cpus: list[int]) -> tuple[bool, str]:
    if not cpus:
        return False, "Select at least one CPU core."
    try:
        proc = psutil.Process(pid)
        proc.cpu_affinity(cpus)
        return True, f"CPU affinity of PID {pid} updated ({len(cpus)} cores)."
    except psutil.AccessDenied:
        return False, f"Permission denied for PID {pid}."
    except Exception as exc:
        return False, str(exc)


def get_affinity(pid: int) -> list[int]:
    try:
        return psutil.Process(pid).cpu_affinity()
    except Exception:
        return list(range(psutil.cpu_count(logical=True) or 1))


def open_file_location(exe_path: str) -> tuple[bool, str]:
    if not exe_path or not os.path.exists(exe_path):
        return False, "Executable path is not available."
    folder = os.path.dirname(exe_path)
    try:
        subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, f"Opened {folder}"
    except Exception as exc:
        return False, str(exc)
