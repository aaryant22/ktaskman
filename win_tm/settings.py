"""Persistent application settings stored in ~/.config/win-task-manager/."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "win-task-manager"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "win-task-manager"
HISTORY_FILE = DATA_DIR / "app_history.json"


@dataclass
class AppSettings:
    theme: str = "system"  # "system", "dark", "light"
    update_speed: str = "normal"  # "high" (0.5s), "normal" (1s), "low" (2s), "paused"
    default_tab: str = "processes"
    always_on_top: bool = False
    minimize_on_use: bool = False
    confirm_end_task: bool = True
    memory_as_percent: bool = False
    network_unit: str = "Mbps"  # "Mbps" or "MB/s"
    heatmap_enabled: bool = True
    show_kernel_times: bool = True
    cpu_graph_mode: str = "overall"  # "overall" or "logical"
    show_full_cmdline: bool = False
    sidebar_expanded: bool = True
    show_all_history: bool = False
    window_width: int = 1180
    window_height: int = 760
    recent_commands: list[str] = field(default_factory=list)

    def interval_ms(self) -> int:
        return {
            "high": 500,
            "normal": 1000,
            "low": 2000,
            "paused": 0,
        }.get(self.update_speed, 1000)

    def save(self) -> None:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError:
            pass

    @classmethod
    def load(cls) -> "AppSettings":
        try:
            if SETTINGS_FILE.exists():
                raw: dict[str, Any] = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
                return cls(**valid)
        except Exception:
            pass
        return cls()
