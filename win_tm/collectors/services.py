"""Systemd services collector and safe control actions."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ServiceEntry:
    name: str
    pid: int
    status: str  # "Running", "Stopped", "Failed", "Exited", "Inactive", "Unit file"
    sub_state: str
    description: str
    scope: str  # "system" or "user"
    boot_state: str  # "enabled", "disabled", "static", "masked", "unknown"


def _run(cmd: list[str], timeout: float = 3.0) -> tuple[int, str, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return r.returncode, r.stdout or "", r.stderr or ""
    except Exception as exc:
        return 1, "", str(exc)


def _fetch_boot_states(scope: str) -> dict[str, str]:
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd += ["list-unit-files", "--type=service", "--no-pager", "--plain", "--no-legend"]
    rc, out, _ = _run(cmd)
    states: dict[str, str] = {}
    if rc == 0:
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                states[parts[0]] = parts[1]
    return states


def _fetch_main_pids(scope: str, names: list[str]) -> dict[str, int]:
    pids: dict[str, int] = {}
    if not names:
        return pids
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd += ["show", "--property=Id,MainPID", "--no-pager"] + names[:250]
    rc, out, _ = _run(cmd, timeout=4.0)
    if rc != 0:
        return pids
    cur_id = ""
    for line in out.splitlines():
        if line.startswith("Id="):
            cur_id = line[3:].strip()
        elif line.startswith("MainPID=") and cur_id:
            val = line[8:].strip()
            if val.isdigit():
                pids[cur_id] = int(val)
    return pids


def _fallback_unit_files() -> list[ServiceEntry]:
    """Read unit files directly when systemd bus isn't reachable (e.g., containers)."""
    entries: list[ServiceEntry] = []
    seen: set[str] = set()
    dirs = [
        ("/etc/systemd/system", "system"),
        ("/lib/systemd/system", "system"),
        (str(Path.home() / ".config/systemd/user"), "user"),
    ]
    for d, scope in dirs:
        p = Path(d)
        if not p.is_dir():
            continue
        for f in sorted(p.glob("*.service")):
            if f.name in seen or f.name.endswith("@.service"):
                continue
            seen.add(f.name)
            desc = ""
            try:
                for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.startswith("Description="):
                        desc = line.split("=", 1)[1].strip()
                        break
            except OSError:
                pass
            entries.append(
                ServiceEntry(
                    name=f.name.removesuffix(".service"),
                    pid=0,
                    status="Unavailable",
                    sub_state="no-systemd-bus",
                    description=desc or "Systemd service unit",
                    scope=scope,
                    boot_state="unknown",
                )
            )
    return entries[:300]


def list_services(include_user: bool = True) -> tuple[list[ServiceEntry], str]:
    """Return (services, warning_message)."""
    entries: list[ServiceEntry] = []
    warning = ""

    scopes = ["system", "user"] if include_user else ["system"]
    any_ok = False
    for scope in scopes:
        cmd = ["systemctl"]
        if scope == "user":
            cmd.append("--user")
        cmd += ["list-units", "--type=service", "--all", "--no-pager", "--plain", "--no-legend"]
        rc, out, _ = _run(cmd, timeout=3.5)
        if rc != 0:
            continue
        any_ok = True
        boot_states = _fetch_boot_states(scope)
        active_names: list[str] = []
        raw_rows: list[tuple[str, str, str, str]] = []
        for line in out.splitlines():
            parts = line.split(None, 4)
            if len(parts) < 4:
                continue
            unit, _load, active, sub = parts[0], parts[1], parts[2], parts[3]
            desc = parts[4] if len(parts) > 4 else ""
            raw_rows.append((unit, active, sub, desc))
            if active == "active" and sub == "running":
                active_names.append(unit)
        pid_map = _fetch_main_pids(scope, active_names)
        for unit, active, sub, desc in raw_rows:
            if active == "active" and sub == "running":
                status = "Running"
            elif active == "active" and sub == "exited":
                status = "Exited"
            elif active == "failed":
                status = "Failed"
            elif active == "inactive":
                status = "Stopped"
            else:
                status = active.capitalize()
            entries.append(
                ServiceEntry(
                    name=unit.removesuffix(".service"),
                    pid=pid_map.get(unit, 0),
                    status=status,
                    sub_state=sub,
                    description=desc,
                    scope=scope,
                    boot_state=boot_states.get(unit, "unknown"),
                )
            )

    if not any_ok:
        entries = _fallback_unit_files()
        warning = "Systemd D-Bus is unavailable in this environment; showing discovered unit files."

    return entries, warning


def get_service_details(name: str, scope: str) -> str:
    unit = name if name.endswith(".service") else f"{name}.service"
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd += ["status", unit, "--no-pager", "-n", "20"]
    _rc, out, err = _run(cmd, timeout=3.0)
    jcmd = ["journalctl"]
    if scope == "user":
        jcmd.append("--user")
    jcmd += ["-u", unit, "-n", "40", "--no-pager"]
    _jrc, jout, jerr = _run(jcmd, timeout=3.0)
    parts = [
        f"=== systemctl status {unit} ({scope}) ===",
        (out or err or "No status available.").strip(),
        "",
        f"=== Recent Journal Logs ===",
        (jout or jerr or "No logs available.").strip(),
    ]
    return "\n".join(parts)


def control_service(name: str, scope: str, action: str) -> tuple[bool, str]:
    """Perform start, stop, or restart on a systemd service."""
    if action not in ("start", "stop", "restart", "enable", "disable"):
        return False, f"Unsupported action: {action}"
    unit = name if name.endswith(".service") else f"{name}.service"
    if scope == "user":
        cmd = ["systemctl", "--user", action, unit]
    else:
        cmd = ["pkexec", "systemctl", action, unit]
    rc, out, err = _run(cmd, timeout=20.0)
    if rc == 0:
        return True, f"Service {unit} {action} succeeded."
    return False, (err or out or f"Failed to {action} {unit}.").strip()
