"""XDG Autostart scanner and safe user-level enable/disable manager."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

USER_AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart"
SYS_AUTOSTART = Path("/etc/xdg/autostart")


@dataclass
class StartupApp:
    id_filename: str
    name: str
    publisher: str
    command: str
    enabled: bool
    impact: str  # "Low", "Medium", "High", "Not measured"
    source_path: Path
    is_user_override: bool


def _parse_desktop(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    in_entry = False
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("["):
                in_entry = s == "[Desktop Entry]"
                continue
            if in_entry and "=" in s:
                k, v = s.split("=", 1)
                data[k.strip()] = v.strip()
    except OSError:
        pass
    return data


def _estimate_impact(cmd: str) -> str:
    if not cmd:
        return "Not measured"
    low = cmd.lower()
    heavy = ("chrome", "firefox", "slack", "discord", "steam", "spotify", "plasmashell", "discover", "electron", "code")
    medium = ("kdeconnect", "baloo", "akonadi", "powerdevil", "nvidia", "tracker", "backup", "kup")
    if any(k in low for k in heavy):
        return "High"
    if any(k in low for k in medium):
        return "Medium"
    bin_token = cmd.split()[0]
    exe = shutil.which(bin_token) or (bin_token if os.path.exists(bin_token) else "")
    if exe and os.path.isfile(exe):
        try:
            size_mb = os.path.getsize(exe) / (1024 * 1024)
            if size_mb > 30:
                return "High"
            if size_mb > 5:
                return "Medium"
        except OSError:
            pass
    return "Low"


def list_startup_apps() -> list[StartupApp]:
    entries: dict[str, StartupApp] = {}

    # 1. System autostart first
    if SYS_AUTOSTART.is_dir():
        for f in sorted(SYS_AUTOSTART.glob("*.desktop")):
            meta = _parse_desktop(f)
            if meta.get("Type") not in (None, "Application"):
                continue
            name = meta.get("Name") or f.stem
            hidden = meta.get("Hidden", "false").lower() == "true"
            gnome_en = meta.get("X-GNOME-Autostart-enabled", "true").lower() != "false"
            enabled = (not hidden) and gnome_en
            cmd = meta.get("Exec", "")
            pub = meta.get("Comment") or meta.get("X-KDE-autostart-phase") or "System"
            entries[f.name] = StartupApp(
                id_filename=f.name,
                name=name,
                publisher=pub,
                command=cmd,
                enabled=enabled,
                impact=_estimate_impact(cmd),
                source_path=f,
                is_user_override=False,
            )

    # 2. User overrides / user autostart entries
    if USER_AUTOSTART.is_dir():
        for f in sorted(USER_AUTOSTART.glob("*.desktop")):
            meta = _parse_desktop(f)
            hidden = meta.get("Hidden", "false").lower() == "true"
            gnome_en = meta.get("X-GNOME-Autostart-enabled", "true").lower() != "false"
            enabled = (not hidden) and gnome_en
            existing = entries.get(f.name)
            if existing:
                existing.enabled = enabled
                existing.is_user_override = True
                existing.source_path = f
                if meta.get("Name"):
                    existing.name = meta["Name"]
                if meta.get("Exec"):
                    existing.command = meta["Exec"]
            else:
                name = meta.get("Name") or f.stem
                cmd = meta.get("Exec", "")
                entries[f.name] = StartupApp(
                    id_filename=f.name,
                    name=name,
                    publisher=meta.get("Comment") or "User",
                    command=cmd,
                    enabled=enabled,
                    impact=_estimate_impact(cmd),
                    source_path=f,
                    is_user_override=True,
                )

    return sorted(entries.values(), key=lambda a: a.name.lower())


def set_startup_enabled(app: StartupApp, enabled: bool) -> tuple[bool, str]:
    """Safely enable or disable an autostart app via ~/.config/autostart override."""
    try:
        USER_AUTOSTART.mkdir(parents=True, exist_ok=True)
        dest = USER_AUTOSTART / app.id_filename
        if not dest.exists():
            sys_src = SYS_AUTOSTART / app.id_filename
            if sys_src.exists():
                content = sys_src.read_text(encoding="utf-8", errors="ignore")
            else:
                content = f"[Desktop Entry]\nType=Application\nName={app.name}\nExec={app.command}\n"
        else:
            content = dest.read_text(encoding="utf-8", errors="ignore")

        lines = content.splitlines()
        out_lines: list[str] = []
        seen_hidden = False
        seen_gnome = False
        in_entry = False
        for line in lines:
            s = line.strip()
            if s.startswith("["):
                if in_entry:
                    if not seen_hidden:
                        out_lines.append(f"Hidden={'false' if enabled else 'true'}")
                        seen_hidden = True
                    if not seen_gnome:
                        out_lines.append(f"X-GNOME-Autostart-enabled={'true' if enabled else 'false'}")
                        seen_gnome = True
                in_entry = s == "[Desktop Entry]"
                out_lines.append(line)
            elif in_entry and s.startswith("Hidden="):
                out_lines.append(f"Hidden={'false' if enabled else 'true'}")
                seen_hidden = True
            elif in_entry and s.startswith("X-GNOME-Autostart-enabled="):
                out_lines.append(f"X-GNOME-Autostart-enabled={'true' if enabled else 'false'}")
                seen_gnome = True
            else:
                out_lines.append(line)

        if in_entry:
            if not seen_hidden:
                out_lines.append(f"Hidden={'false' if enabled else 'true'}")
            if not seen_gnome:
                out_lines.append(f"X-GNOME-Autostart-enabled={'true' if enabled else 'false'}")

        dest.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
        return True, f"{app.name} {'enabled' if enabled else 'disabled'} at startup."
    except Exception as exc:
        return False, str(exc)


def open_startup_location(app: StartupApp) -> tuple[bool, str]:
    folder = str(app.source_path.parent)
    try:
        subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, f"Opened {folder}"
    except Exception as exc:
        return False, str(exc)
