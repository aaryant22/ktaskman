#!/usr/bin/env python3
"""Launch Windows 11 style Task Manager for Kubuntu."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from win_tm import __app_name__
from win_tm.main_window import TaskManagerWindow
from win_tm.settings import AppSettings


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setDesktopFileName("ktaskman")
    settings = AppSettings.load()
    window = TaskManagerWindow(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
