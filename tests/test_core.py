"""Unit tests for KTaskMan core helpers, settings, and startup parsing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from win_tm import __app_name__, __version__
from win_tm.collectors.processes import _friendly_name, _group_key, _map_status
from win_tm.collectors.startup import StartupApp, _estimate_impact, _parse_desktop, set_startup_enabled
from win_tm.formatters import (
    format_bytes,
    format_cpu_time,
    format_disk_rate_auto,
    format_freq_ghz,
    format_net_rate,
    format_uptime,
)
from win_tm.settings import AppSettings
from win_tm.theme import DARK_PALETTE, LIGHT_PALETTE, heatmap_color


class TestMetadata(unittest.TestCase):
    def test_app_identity(self) -> None:
        self.assertEqual(__app_name__, "KTaskMan")
        self.assertTrue(__version__.startswith("0.1"))


class TestFormatters(unittest.TestCase):
    def test_format_bytes(self) -> None:
        self.assertEqual(format_bytes(0), "0 B")
        self.assertEqual(format_bytes(-5), "0 B")
        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(1024), "1.0 KB")
        self.assertEqual(format_bytes(1024 ** 3), "1.0 GB")

    def test_format_rates(self) -> None:
        self.assertEqual(format_disk_rate_auto(500), "500 B/s")
        self.assertEqual(format_disk_rate_auto(2048), "2 KB/s")
        self.assertEqual(format_net_rate(125_000, "Mbps"), "1.0 Mbps")
        self.assertEqual(format_net_rate(1024 * 1024, "MB/s"), "1.0 MB/s")

    def test_format_durations_and_freq(self) -> None:
        self.assertEqual(format_uptime(90061), "1:01:01:01")
        self.assertEqual(format_cpu_time(3665), "1:01:05")
        self.assertEqual(format_freq_ghz(0), "—")
        self.assertEqual(format_freq_ghz(3500), "3.50 GHz")


class TestSettingsAndTheme(unittest.TestCase):
    def test_interval_mapping(self) -> None:
        self.assertEqual(AppSettings(update_speed="high").interval_ms(), 500)
        self.assertEqual(AppSettings(update_speed="normal").interval_ms(), 1000)
        self.assertEqual(AppSettings(update_speed="low").interval_ms(), 2000)
        self.assertEqual(AppSettings(update_speed="paused").interval_ms(), 0)

    def test_heatmap_bounds(self) -> None:
        self.assertEqual(heatmap_color(0.0, DARK_PALETTE).alpha(), 0)
        self.assertGreater(heatmap_color(80.0, DARK_PALETTE).alpha(), 0)
        self.assertGreater(heatmap_color(80.0, LIGHT_PALETTE).alpha(), 0)


class TestProcessHelpers(unittest.TestCase):
    def test_friendly_names_and_groups(self) -> None:
        self.assertEqual(_friendly_name("chrome", "/opt/google/chrome/chrome"), "Google Chrome")
        self.assertEqual(_friendly_name("firefox", ""), "Firefox")
        self.assertEqual(_group_key("chrome-sandbox", ""), "google chrome")
        self.assertEqual(_map_status("stopped"), "Suspended")
        self.assertEqual(_map_status("running"), "Running")


class TestStartupHelpers(unittest.TestCase):
    def test_parse_desktop_and_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            user_dir = Path(td) / "user_autostart"
            sys_dir = Path(td) / "sys_autostart"
            sys_dir.mkdir()
            src = sys_dir / "example.desktop"
            src.write_text("[Desktop Entry]\nType=Application\nName=Example\nExec=/bin/true\n", encoding="utf-8")

            parsed = _parse_desktop(src)
            self.assertEqual(parsed["Name"], "Example")
            self.assertEqual(_estimate_impact("/usr/bin/chrome"), "High")

            app = StartupApp(
                id_filename="example.desktop",
                name="Example",
                publisher="Test",
                command="/bin/true",
                enabled=True,
                impact="Low",
                source_path=src,
                is_user_override=False,
            )
            with mock.patch("win_tm.collectors.startup.USER_AUTOSTART", user_dir), \
                 mock.patch("win_tm.collectors.startup.SYS_AUTOSTART", sys_dir):
                ok, _ = set_startup_enabled(app, False)
                self.assertTrue(ok)
                override = user_dir / "example.desktop"
                self.assertTrue(override.exists())
                ov_data = _parse_desktop(override)
                self.assertEqual(ov_data["Hidden"], "true")
                self.assertEqual(ov_data["X-GNOME-Autostart-enabled"], "false")

                ok2, _ = set_startup_enabled(app, True)
                self.assertTrue(ok2)
                ov_data2 = _parse_desktop(override)
                self.assertEqual(ov_data2["Hidden"], "false")
                self.assertEqual(ov_data2["X-GNOME-Autostart-enabled"], "true")


if __name__ == "__main__":
    unittest.main()
