"""Logged-in users and per-user resource usage aggregator."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import psutil

from win_tm.collectors.processes import ProcessEntry, ProcessSnapshot


@dataclass
class UserSessionInfo:
    username: str
    status: str  # "Active" / "System"
    session_info: str
    cpu_percent: float = 0.0
    memory_bytes: int = 0
    memory_percent: float = 0.0
    disk_bps: float = 0.0
    gpu_percent: float = 0.0
    processes: list[ProcessEntry] = field(default_factory=list)


def aggregate_users(snap: ProcessSnapshot) -> list[UserSessionInfo]:
    sessions: dict[str, UserSessionInfo] = {}

    try:
        for u in psutil.users():
            if u.name not in sessions:
                host = f" ({u.host})" if u.host else ""
                sessions[u.name] = UserSessionInfo(
                    username=u.name,
                    status="Active",
                    session_info=f"{u.terminal or 'session'}{host}",
                )
    except Exception:
        pass

    current_user = os.environ.get("USER", "")
    if current_user and current_user not in sessions:
        sessions[current_user] = UserSessionInfo(
            username=current_user,
            status="Active",
            session_info="Desktop session",
        )

    for p in snap.processes:
        uname = p.username
        info = sessions.get(uname)
        if info is None:
            # Include other interactive/human users (skip pure service accounts unless they're active)
            if uname == "root":
                continue
            continue
        info.cpu_percent += p.cpu_percent
        info.memory_bytes += p.memory_bytes
        info.memory_percent += p.memory_percent
        info.disk_bps += p.disk_read_bps + p.disk_write_bps
        info.gpu_percent += p.gpu_percent
        info.processes.append(p)

    # Sort each user's processes by CPU + Memory
    for s in sessions.values():
        s.processes.sort(key=lambda e: (e.cpu_percent, e.memory_bytes), reverse=True)

    return sorted(sessions.values(), key=lambda s: (s.username != current_user, s.username))
