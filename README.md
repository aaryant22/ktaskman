# KTaskMan

[![CI](https://github.com/aaryant22/ktaskman/actions/workflows/ci.yml/badge.svg)](https://github.com/aaryant22/ktaskman/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Status: v0.1.0 Alpha](https://img.shields.io/badge/Status-v0.1.0%20Alpha-orange.svg)

A lightweight, **native PyQt6** system monitor modeled after **Windows 11 Task Manager** — built for **Kubuntu / KDE Plasma** and other Linux desktops.

> **Made using Gemini.** KTaskMan was designed and built collaboratively with Google Gemini, targeting users who want a fast, zero-compile, native Qt/KDE alternative to GTK4-based monitors like [Mission Center](https://missioncenter.io/).

## Screenshots

> *Preview captures rendered during development (`v0.1.0` alpha).*

| CPU (Dark Mode) | Logical Processors |
|---|---|
| ![CPU Dark Mode](docs/screenshots/cpu-dark.png) | ![CPU Logical Processors](docs/screenshots/cpu-logical-dark.png) |

| Memory (Dark Mode) | GPU 4-Quadrant View |
|---|---|
| ![Memory Dark Mode](docs/screenshots/memory-dark.png) | ![GPU Dark Mode](docs/screenshots/gpu-dark.png) |

| Disk (NVMe) | Memory (Light Mode) |
|---|---|
| ![Disk Dark Mode](docs/screenshots/disk-dark.png) | ![Memory Light Mode](docs/screenshots/memory-light.png) |

## Features
- **Processes**: Grouped collapsible **Apps**, **Background processes**, and **System processes**, live `%` column totals, Windows amber/orange heat-map shading, **Efficiency mode** (`nice +10`), Suspend/Resume (`SIGSTOP`/`SIGCONT`), End task, Force kill, Go to details, Open file location, and Properties.
- **Performance**: Real-time 60-second area graphs with left sparkline device cards (double-click any graph for a floating always-on-top **Summary view**):
  - **CPU**: Overall vs **Logical processors** grid, kernel-time overlay, clock speed, cores/threads, handles, uptime, L1/L2/L3 cache, virtualization, and temperature.
  - **Memory**: Usage graph, **Memory composition** stacked bar, in use / available / committed / cached / buffers / swap.
  - **Disks**: Per-disk Active time & Read/Write transfer rate graphs (solid read, dashed write), average response time, NVMe/SATA/HDD type, temperature, capacity, and system/swap flags.
  - **Network**: Per-interface throughput (solid receive, dashed send), link speed, SSID, IPv4/IPv6, and MAC.
  - **GPU**: 4-quadrant engine grid (**3D / Compute**, **Memory Controller**, **Video Encode**, **Video Decode**), dedicated VRAM graph, temperature, power draw, clocks, driver/CUDA version, and PCIe link via `nvidia-smi` (with AMD/Intel sysfs fallback).
- **App history**: Cumulative CPU time, Disk R/W, and peak memory persisted across sessions.
- **Startup apps**: Safely manages XDG autostart entries via `~/.config/autostart/` overrides (never modifies `/etc/xdg/autostart`).
- **Users**: Active sessions and per-user resource totals with expandable process lists.
- **Details**: Flat full-control table with **Set priority** (`renice`), **Set affinity** (per-core CPU checkboxes), **End process tree**, Suspend/Resume, Efficiency mode, and full command line.
- **Services**: `systemd` system & user units with Start / Stop / Restart (`pkexec` for system services) and live `systemctl status` + `journalctl` log viewer.
- **Settings**: Dark / Light / System (auto-detects KDE Plasma color scheme), update speed (`0.5s`, `1s`, `2s`, `Paused`), default start tab, always on top, heat-map toggle, MB vs % memory toggle, and Mbps vs MB/s network units.

## Why KTaskMan?
| | KTaskMan (`v0.1.0`) | Mission Center |
|---|---|---|
| UI Toolkit | **PyQt6 (native Qt/KDE)** | GTK4 / Libadwaita |
| Install footprint | Pure Python (~100 KB source) | Rust binary / Flatpak |
| Windows 11 layout | Yes (all 7 tabs + Settings) | Yes |
| Built-in `systemd` Services | Yes (with `journalctl` viewer) | Yes |
| Startup apps & App history | Yes | Partial |

## Installation

### Prerequisites (Kubuntu / Ubuntu / Debian)
```bash
sudo apt install python3 python3-pyqt6 python3-psutil lm-sensors pciutils
```
*(Optional: NVIDIA proprietary drivers with `nvidia-smi` for full GPU telemetry.)*

### Run from source
```bash
git clone https://github.com/aaryant22/ktaskman.git
cd ktaskman
python3 run.py
```

### Add to your Application Menu
```bash
bash install.sh
```

### Build & install a `.deb` package
```bash
bash scripts/build_deb.sh
sudo apt install ./dist/ktaskman_0.1.0_all.deb
```

## Keyboard Shortcuts
- `Ctrl+F` — Focus search box
- `Ctrl+1` .. `Ctrl+7` — Switch tabs
- `Alt+N` — Run new task
- `F5` — Manual refresh

## Known Limitations (`v0.1.0` Alpha)
- **AMD & Intel GPUs**: NVIDIA (`nvidia-smi`) has full telemetry; AMD sysfs currently exposes utilization + VRAM only, and Intel iGPU utilization is not yet polled.
- **Per-process Network usage**: Not yet implemented (requires eBPF/netlink or a privileged helper).
- **Root-gated metrics**: Memory DIMM specs (`dmidecode`) and `/proc/<pid>/io` or open FDs for other users' processes require root privileges and show `N/A` / `—` when running unprivileged.
- **App grouping**: Uses executable/cmdline heuristics rather than live KWin/X11 window introspection, so some GUI helpers may occasionally group differently than expected.

## Contributing & Development
```bash
python3 -m compileall -q win_tm run.py
python3 -m unittest discover -s tests -v
```

## License
[MIT](LICENSE) — Made using Gemini.
