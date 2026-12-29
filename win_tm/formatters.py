"""Formatting helpers for memory, disk, network, CPU time, and uptime."""

from __future__ import annotations


def format_bytes(num_bytes: float, decimals: int = 1) -> str:
    if num_bytes < 0:
        num_bytes = 0
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if num_bytes < 1024.0 or unit == "PB":
            if unit == "B":
                return f"{int(num_bytes)} B"
            return f"{num_bytes:.{decimals}f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.{decimals}f} PB"


def format_mb(num_bytes: float, decimals: int = 1) -> str:
    mb = max(0.0, num_bytes) / (1024.0 * 1024.0)
    if mb >= 1000:
        return f"{mb:,.0f} MB"
    return f"{mb:,.{decimals}f} MB"


def format_gb(num_bytes: float, decimals: int = 1) -> str:
    gb = max(0.0, num_bytes) / (1024.0 ** 3)
    return f"{gb:.{decimals}f} GB"


def format_disk_rate(bytes_per_sec: float) -> str:
    mb_s = max(0.0, bytes_per_sec) / (1024.0 * 1024.0)
    if mb_s >= 100:
        return f"{mb_s:,.0f} MB/s"
    if mb_s >= 10:
        return f"{mb_s:.1f} MB/s"
    return f"{mb_s:.1f} MB/s"


def format_disk_rate_auto(bytes_per_sec: float) -> str:
    bps = max(0.0, bytes_per_sec)
    if bps >= 1024 * 1024 * 1024:
        return f"{bps / (1024 ** 3):.2f} GB/s"
    if bps >= 1024 * 1024:
        return f"{bps / (1024 ** 2):.1f} MB/s"
    if bps >= 1024:
        return f"{bps / 1024:.0f} KB/s"
    return f"{bps:.0f} B/s"


def format_net_rate(bytes_per_sec: float, unit: str = "Mbps") -> str:
    bps = max(0.0, bytes_per_sec)
    if unit == "MB/s":
        return format_disk_rate_auto(bps)
    bits = bps * 8.0
    if bits >= 1_000_000_000:
        return f"{bits / 1_000_000_000:.2f} Gbps"
    if bits >= 1_000_000:
        return f"{bits / 1_000_000:.1f} Mbps"
    if bits >= 1_000:
        return f"{bits / 1_000:.0f} Kbps"
    return f"{bits:.0f} bps"


def format_net_mbps_compact(bytes_per_sec: float, unit: str = "Mbps") -> str:
    bps = max(0.0, bytes_per_sec)
    if unit == "MB/s":
        return f"{bps / (1024 * 1024):.1f} MB/s"
    mbps = (bps * 8.0) / 1_000_000.0
    return f"{mbps:.1f} Mbps"


def format_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{days}:{hours:02d}:{minutes:02d}:{secs:02d}"


def format_cpu_time(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


def format_freq_ghz(mhz: float) -> str:
    if mhz <= 0:
        return "—"
    return f"{mhz / 1000.0:.2f} GHz"


def format_percent(val: float, decimals: int = 0) -> str:
    v = max(0.0, min(100.0, val))
    return f"{v:.{decimals}f}%"
