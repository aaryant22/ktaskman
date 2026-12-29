"""Cumulative App History tracker persisted to disk."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime

from win_tm.collectors.processes import ProcessSnapshot
from win_tm.settings import DATA_DIR, HISTORY_FILE


@dataclass
class AppHistoryEntry:
    name: str
    category: str = "app"
    cpu_time_sec: float = 0.0
    disk_read_bytes: float = 0.0
    disk_write_bytes: float = 0.0
    peak_memory_bytes: int = 0
    last_seen: str = ""


class AppHistoryTracker:
    def __init__(self) -> None:
        self.records: dict[str, AppHistoryEntry] = {}
        self._last_time = time.monotonic()
        self._last_save = time.monotonic()
        self._load()

    def _load(self) -> None:
        try:
            if HISTORY_FILE.exists():
                raw = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
                for k, v in raw.items():
                    self.records[k] = AppHistoryEntry(**v)
        except Exception:
            self.records = {}

    def save(self) -> None:
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            payload = {k: asdict(v) for k, v in self.records.items()}
            HISTORY_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

    def update(self, snap: ProcessSnapshot) -> None:
        now = time.monotonic()
        dt = max(0.0, min(5.0, now - self._last_time))
        self._last_time = now
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        all_groups = list(snap.apps) + list(snap.background)
        for g in all_groups:
            rec = self.records.get(g.key)
            if rec is None:
                rec = AppHistoryEntry(name=g.display_name, category=g.category)
                self.records[g.key] = rec
            rec.category = g.category
            rec.cpu_time_sec += (g.cpu_percent / 100.0) * dt
            disk_r = sum(p.disk_read_bps for p in g.processes) * dt
            disk_w = sum(p.disk_write_bps for p in g.processes) * dt
            rec.disk_read_bytes += disk_r
            rec.disk_write_bytes += disk_w
            if g.memory_bytes > rec.peak_memory_bytes:
                rec.peak_memory_bytes = g.memory_bytes
            rec.last_seen = stamp

        if now - self._last_save > 15.0:
            self._last_save = now
            self.save()

    def clear(self) -> None:
        self.records.clear()
        self.save()

    def list_entries(self, include_background: bool = False) -> list[AppHistoryEntry]:
        items = list(self.records.values())
        if not include_background:
            items = [e for e in items if e.category == "app"]
        return sorted(items, key=lambda e: e.cpu_time_sec, reverse=True)
