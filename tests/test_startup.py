"""Startup, recovery, and dashboard lifecycle regressions.

Run with: python -m unittest discover -s tests -v
The loader and event tests use the real Endstone API when installed.
"""

import importlib
import importlib.util
import json
import socket
import sys
import tempfile
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch


SOURCE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE))
package = types.ModuleType("_daily_tests")
package.__path__ = [str(SOURCE / "endstone_daily_login")]
sys.modules[package.__name__] = package
database_module = importlib.import_module("_daily_tests.database")
web_module = importlib.import_module("_daily_tests.web_server")
Database = database_module.Database
WebServer = web_module.WebServer


class DatabaseStartupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="daily-login-test-")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / "data.json"
        self.logger = Mock()
        self.db = Database(self.folder, logger=self.logger)

    def test_first_start_creates_data_directory(self):
        db = Database(self.folder / "new" / "nested")
        self.assertTrue((self.folder / "new" / "nested").is_dir())
        self.assertEqual(db.entries(), [])

    def test_windows_editor_encodings_load_existing_data(self):
        for encoding in ("utf-8-sig", "utf-16", "utf-32"):
            with self.subTest(encoding=encoding):
                self.path.write_bytes(json.dumps({"Player": {"streak": 7}}).encode(encoding))
                self.assertEqual(Database(self.folder).get("Player")["streak"], 7)

    def test_restart_preserves_complete_save(self):
        self.db.set("Player", {"streak": 7, "lastClaim": 1234})
        self.assertEqual(Database(self.folder).get("Player"), {"streak": 7, "lastClaim": 1234})

    def test_interrupted_main_save_preserves_disk_and_memory(self):
        self.db.set("Player", {"streak": 7})
        before = self.path.read_bytes()
        replace = database_module.os.replace

        def fail_main(source, destination):
            if Path(destination) == self.path:
                raise OSError("simulated interrupted save")
            return replace(source, destination)

        with patch.object(database_module.os, "replace", side_effect=fail_main):
            with self.assertRaises(OSError):
                self.db.set("Player", {"streak": 8})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.db.get("Player"), {"streak": 7})
        self.assertEqual(Database(self.folder).get("Player"), {"streak": 7})
        self.assertFalse(list(self.folder.glob("*.tmp")))

    def test_failed_backup_preserves_main_and_memory(self):
        self.db.set("Player", {"streak": 7})
        before = self.path.read_bytes()
        with patch.object(database_module.os, "replace", side_effect=PermissionError("file locked")):
            with self.assertRaises(PermissionError):
                self.db.set("Player", {"streak": 8})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.db.get("Player"), {"streak": 7})

    def test_serialization_failure_does_not_truncate_saved_data(self):
        self.db.set("Player", {"streak": 7})
        before = self.path.read_bytes()
        with self.assertRaises(TypeError):
            self.db.set("Invalid", object())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.db.has("Invalid"))

    def test_corrupt_main_recovers_backup(self):
        self.db.set("Player", {"streak": 7})
        self.db.set("Player", {"streak": 8})
        self.path.write_text('{"Player":', encoding="utf-8")
        recovered = Database(self.folder, logger=self.logger)
        self.assertEqual(recovered.get("Player"), {"streak": 7})
        self.logger.warning.assert_called_once()
        recovered.set("Other", {"streak": 1})
        self.assertEqual(Database(self.folder).get("Player"), {"streak": 7})
        self.assertEqual(json.loads(self.path.with_suffix(".json.bak").read_bytes())["Player"], {"streak": 7})

    def test_missing_main_recovers_existing_backup(self):
        self.db.set("Player", {"streak": 7})
        self.db.set("Player", {"streak": 8})
        self.path.unlink()
        self.assertEqual(Database(self.folder, logger=self.logger).get("Player"), {"streak": 7})

    def test_invalid_encoding_recovers_backup_without_decode_crash(self):
        self.db.set("Player", {"streak": 7})
        self.db.set("Player", {"streak": 8})
        self.path.write_bytes(b"\xffbroken")
        self.assertEqual(Database(self.folder, logger=self.logger).get("Player"), {"streak": 7})

    def test_unrecoverable_file_is_preserved_with_actionable_error(self):
        for content in (b"\xffbroken", b'{"Player":', b"[]", b"null", b"42"):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaisesRegex(RuntimeError, "Existing data was preserved"):
                    Database(self.folder)
                self.assertEqual(self.path.read_bytes(), content)

    def test_failed_reload_does_not_clear_live_data(self):
        self.db.set("Player", {"streak": 7})
        self.path.write_text("broken", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.db._load()
        self.assertEqual(self.db.get("Player"), {"streak": 7})

    def test_unsaved_changes_cannot_mutate_cached_data(self):
        value = {"streak": 7}
        self.db.set("Player", value)
        value["streak"] = 99
        self.db.get("Player")["streak"] = 100
        self.db.entries()[0][1]["streak"] = 101
        self.assertEqual(self.db.get("Player"), {"streak": 7})

    def test_concurrent_writers_and_reloads_preserve_all_records(self):
        def write(index):
            self.db.set(f"Player{index}", {"streak": index})
            self.db._load()

        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(write, range(12)))
        restarted = Database(self.folder)
        self.assertEqual(restarted.size, 12)
        for index in range(12):
            self.assertEqual(restarted.get(f"Player{index}")["streak"], index)

    def test_deletion_and_clear_persist(self):
        self.db.set("Player", {"streak": 7})
        self.assertTrue(self.db.delete("Player"))
        self.assertFalse(Database(self.folder).has("Player"))
        self.db.set("Other", {"streak": 1})
        self.db.clear()
        self.assertEqual(Database(self.folder).entries(), [])


class DashboardStartupTests(unittest.TestCase):
    def setUp(self):
        self.password = patch.object(web_module, "WEB_PASSWORD", "test-only")
        self.password.start()
        self.addCleanup(self.password.stop)
        self.plugin = types.SimpleNamespace(logger=Mock(), db=Mock())
        self.plugin.db.get.return_value = None
        self.web = WebServer(self.plugin, port=0)
        self.addCleanup(self.web.stop)

    def test_unconfigured_optional_dashboard_is_not_a_startup_error(self):
        with patch.object(web_module, "WEB_PASSWORD", ""):
            self.assertFalse(self.web.start())
        self.assertIsNone(self.web.server)
        self.plugin.logger.error.assert_not_called()
        self.plugin.logger.warning.assert_not_called()

    def test_start_stop_releases_socket_and_thread_before_restart(self):
        self.assertTrue(self.web.start())
        listener, thread = self.web.server, self.web.thread
        self.web.port = listener.server_port
        self.web.stop()
        self.assertEqual(listener.fileno(), -1)
        self.assertFalse(thread.is_alive())
        self.assertIsNone(self.web.server)
        self.assertIsNone(self.web.thread)
        self.assertTrue(self.web.start())

    def test_start_is_idempotent(self):
        self.assertTrue(self.web.start())
        listener, thread = self.web.server, self.web.thread
        self.assertTrue(self.web.start())
        self.assertIs(self.web.server, listener)
        self.assertIs(self.web.thread, thread)

    def test_occupied_port_is_nonfatal_and_logs_reason(self):
        with socket.socket() as blocker:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                blocker.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            blocker.bind(("0.0.0.0", 0))
            blocker.listen()
            self.web.port = blocker.getsockname()[1]
            self.assertFalse(self.web.start())
        self.assertIsNone(self.web.server)
        self.assertIsNone(self.web.thread)
        self.plugin.logger.error.assert_not_called()
        self.assertIn("Daily rewards remain enabled", self.plugin.logger.warning.call_args.args[0])
        self.assertTrue(self.web.start())

    def test_thread_start_failure_closes_bound_socket(self):
        with patch.object(web_module.threading.Thread, "start", side_effect=RuntimeError("cannot start thread")):
            self.assertFalse(self.web.start())
        self.assertIsNone(self.web.server)
        self.assertIsNone(self.web.thread)
        self.web.stop()  # Must not hang trying to shut down a thread that never ran.
        self.assertTrue(self.web.start())

    def test_another_instance_does_not_replace_request_handler_plugin(self):
        other = types.SimpleNamespace(logger=Mock())
        WebServer(other, port=0)
        self.assertTrue(self.web.start())
        connection = HTTPConnection("127.0.0.1", self.web.server.server_port, timeout=3)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/config", headers={"Authorization": "Bearer test-only"})
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertIn("money", json.loads(response.read()))
        self.plugin.db.get.assert_called()


@unittest.skipUnless(importlib.util.find_spec("endstone"), "Endstone API is not installed")
class EndstoneStartupTests(unittest.TestCase):
    def setUp(self):
        from endstone_daily_login.daily_login import DailyLoginPlugin
        from endstone.plugin import PluginDescription

        class Harness(DailyLoginPlugin):
            @property
            def logger(self):
                return self.test_logger

            @property
            def server(self):
                return self.test_server

            @property
            def data_folder(self):
                return self.test_folder

            @property
            def is_enabled(self):
                return True

            @property
            def plugin_loader(self):
                # There is no native server/loader in this test process.
                return None

        self.plugin_class = DailyLoginPlugin
        self.plugin = Harness()
        temporary = tempfile.TemporaryDirectory(prefix="daily-endstone-startup-")
        self.addCleanup(temporary.cleanup)
        self.plugin.test_folder = Path(temporary.name)
        self.plugin.test_logger = types.SimpleNamespace(info=Mock(), warning=Mock(), error=Mock())
        self.plugin.test_server = types.SimpleNamespace(plugin_manager=Mock())
        self.plugin._description = PluginDescription(name="daily_login", version=DailyLoginPlugin.version, api_version="0.11")

    def test_real_api_metadata_commands_and_permissions_are_valid(self):
        from endstone.plugin import PluginDescription
        from endstone.plugin.plugin_loader import _build_commands, _build_permissions

        attributes = dict(self.plugin_class.__dict__)
        description = PluginDescription(
            name="daily_login", version=attributes.pop("version"),
            commands=_build_commands(deepcopy(attributes.pop("commands"))),
            permissions=_build_permissions(deepcopy(attributes.pop("permissions")), attributes.get("default_permission")),
            **attributes,
        )
        self.assertEqual(description.name, "daily_login")

    def test_enable_registers_real_events_when_dashboard_is_disabled(self):
        import endstone_daily_login.web_server as actual_web

        with patch.object(actual_web, "WEB_PASSWORD", ""):
            self.plugin.on_enable()
        self.addCleanup(self.plugin.on_disable)
        self.assertIsNotNone(self.plugin.db)
        registrations = self.plugin.server.plugin_manager.register_event.call_args_list
        self.assertEqual(len(registrations), 5)
        self.plugin.logger.error.assert_not_called()

    def test_dashboard_failure_does_not_prevent_core_startup(self):
        with patch("endstone_daily_login.web_server.WebServer", side_effect=OSError("port unavailable")):
            self.plugin.on_enable()
        self.addCleanup(self.plugin.on_disable)
        self.assertIsNotNone(self.plugin.db)
        self.plugin.logger.error.assert_not_called()
        self.plugin.logger.warning.assert_called_once()

    def test_corrupt_data_recovers_before_events_are_registered(self):
        db = Database(self.plugin.data_folder, "daily_login_data.json")
        db.set("Player", {"streak": 7})
        db.set("Player", {"streak": 8})
        (self.plugin.data_folder / "daily_login_data.json").write_bytes(b"\xffbroken")
        with patch("endstone_daily_login.web_server.WebServer"):
            self.plugin.on_enable()
        self.addCleanup(self.plugin.on_disable)
        self.assertEqual(self.plugin.db.get("Player"), {"streak": 7})
        self.assertEqual(self.plugin.server.plugin_manager.register_event.call_count, 5)

    def test_unrecoverable_data_never_enables_events_or_starts_dashboard(self):
        path = self.plugin.data_folder / "daily_login_data.json"
        path.write_bytes(b"\xffbroken")
        with patch("endstone_daily_login.web_server.WebServer") as web:
            with self.assertRaisesRegex(RuntimeError, "Existing data was preserved"):
                self.plugin.on_enable()
        self.plugin.server.plugin_manager.register_event.assert_not_called()
        web.assert_not_called()
        self.assertEqual(path.read_bytes(), b"\xffbroken")


if __name__ == "__main__":
    unittest.main()
