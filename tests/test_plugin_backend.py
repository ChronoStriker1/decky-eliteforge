"""Backend RPC tests for main.py with a stubbed decky module."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PluginBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.emitted: list[tuple[str, object]] = []

        decky_stub = types.ModuleType("decky")
        decky_stub.DECKY_PLUGIN_DIR = ROOT  # type: ignore[attr-defined]
        decky_stub.DECKY_PLUGIN_SETTINGS_DIR = os.path.join(self.tmp.name, "settings")  # type: ignore[attr-defined]
        decky_stub.DECKY_USER_HOME = self.tmp.name  # type: ignore[attr-defined]
        decky_stub.logger = logging.getLogger("eliteforge-test")  # type: ignore[attr-defined]

        async def _emit(event: str, payload: object) -> None:
            self.emitted.append((event, payload))

        decky_stub.emit = _emit  # type: ignore[attr-defined]
        sys.modules["decky"] = decky_stub
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        if "main" in sys.modules:
            del sys.modules["main"]
        import main

        self.plugin = main.Plugin()

    def tearDown(self) -> None:
        self.tmp.cleanup()
        sys.modules.pop("main", None)
        sys.modules.pop("decky", None)

    def test_state_and_library_crud_and_export_import(self) -> None:
        async def run() -> None:
            state = await self.plugin.get_state()
            self.assertTrue(state["ok"])
            self.assertIn("presence", state)
            self.assertEqual(state["library"]["profiles"], [])

            created = await self.plugin.library_create("Halo Paddles")
            self.assertTrue(created["ok"])
            prof = created["profile"]
            self.assertEqual(prof["name"], "Halo Paddles")

            prof["buttons"]["paddleUpperRight"] = {"kind": "button", "button": "a", "code": 4}
            prof["buttons"]["paddleUpperLeft"] = {"kind": "button", "button": "leftBumper", "code": 12}
            saved = await self.plugin.library_save(prof)
            self.assertTrue(saved["ok"])

            exported = await self.plugin.library_export_file(saved["profile"])
            self.assertTrue(exported["ok"])
            self.assertTrue(os.path.isfile(exported["path"]))

            listed = await self.plugin.list_export_files()
            self.assertTrue(listed["ok"])
            self.assertEqual(len(listed["files"]), 1)

            imported = await self.plugin.library_import_file(exported["path"])
            self.assertTrue(imported["ok"])
            self.assertNotEqual(imported["profile"]["id"], prof["id"])
            self.assertEqual(
                imported["profile"]["buttons"]["paddleUpperRight"]["button"],
                "a",
            )

            dup = await self.plugin.library_duplicate(prof["id"], "Halo v2")
            self.assertTrue(dup["ok"])
            self.assertEqual(dup["profile"]["name"], "Halo v2")

            deleted = await self.plugin.library_delete(prof["id"])
            self.assertTrue(deleted["ok"])
            self.assertEqual(len(deleted["library"]["profiles"]), 2)

        asyncio.run(run())

    def test_stick_check_phase_and_reset(self) -> None:
        async def run() -> None:
            res = await self.plugin.stick_check_set_phase("rest")
            self.assertTrue(res["ok"])
            self.assertEqual(res["phase"], "rest")
            # Feed a raw 0x0C elite frame directly
            from eliteforge.gip import GIPCommand, GIPFrame

            payload = bytes.fromhex("00 00 3f 01 00 00 8a fd 96 01 84 05 21 fe 00 03 00")
            self.plugin._on_usb_frame(GIPFrame(GIPCommand.ELITE_INPUT, 0, 1, payload))
            chk = await self.plugin.stick_check_get()
            self.assertEqual(chk["leftStick"]["restSamples"], 1)
            self.assertEqual(chk["leftTrigger"]["rest"], 319)

            cleared = await self.plugin.stick_check_reset()
            self.assertEqual(cleared["leftStick"]["restSamples"], 0)
            self.assertEqual(cleared["phase"], "idle")

        asyncio.run(run())

    def test_unload_releases_live_controller_when_watcher_sleeping(self) -> None:
        class FakeController:
            def __init__(self) -> None:
                self.is_open = True
                self.closed = False

            def close(self) -> None:
                self.closed = True
                self.is_open = False

        async def run() -> None:
            await self.plugin._main()
            fake = FakeController()
            self.plugin._live_ctrl = fake
            self.plugin._live_last_ping = time.monotonic()
            await asyncio.sleep(0.05)
            self.assertFalse(fake.closed)
            await self.plugin._unload()
            await asyncio.sleep(0.01)
            self.assertTrue(fake.closed)
            self.assertIsNone(self.plugin._live_ctrl)
            self.assertIsNone(self.plugin._watcher_task)
            self.assertIn(("elite_capture_changed", {"capturing": False, "reason": "unload"}), self.emitted)

        asyncio.run(run())

    def test_calibration_start_closes_newly_opened_controller_on_failure(self) -> None:
        import main
        from eliteforge.session import ControllerError

        created: list[object] = []

        class FailingSession:
            def start_calibration(self, target: object) -> None:
                raise ControllerError("timeout", "Calibration timed out")

        class FakeUSBController:
            def __init__(self, **kwargs: object) -> None:
                self.is_open = False
                self.closed = False
                self.session = FailingSession()
                created.append(self)

            def open(self) -> None:
                self.is_open = True

            def close(self) -> None:
                self.closed = True
                self.is_open = False

        async def run() -> None:
            self.plugin._loop = asyncio.get_running_loop()
            with mock.patch.object(main, "LinuxEliteUSBController", FakeUSBController):
                res = await self.plugin.calibration_start("leftStick")
            await asyncio.sleep(0.01)
            self.assertFalse(res["ok"])
            self.assertEqual(len(created), 1)
            ctrl = created[0]
            self.assertTrue(ctrl.closed)
            self.assertIsNone(self.plugin._live_ctrl)
            self.assertNotIn(("elite_capture_changed", {"capturing": True, "reason": "calibration"}), self.emitted)

        asyncio.run(run())

    def test_library_export_file_chowns_dir_and_file_when_root(self) -> None:
        real_stat = os.stat
        chown_calls: list[tuple[str, int, int]] = []

        def fake_stat(path: object, *args: object, **kwargs: object) -> object:
            if path == self.tmp.name:
                return types.SimpleNamespace(st_uid=1000, st_gid=1000)
            return real_stat(path, *args, **kwargs)  # type: ignore[arg-type]

        def fake_lchown(path: str, uid: int, gid: int) -> None:
            chown_calls.append((path, uid, gid))

        async def run() -> None:
            created = await self.plugin.library_create("Export Owner Test")
            self.assertTrue(created["ok"])
            with (
                mock.patch("os.geteuid", return_value=0),
                mock.patch("os.stat", side_effect=fake_stat),
                mock.patch("os.lchown", side_effect=fake_lchown),
            ):
                exported = await self.plugin.library_export_file(created["profile"])
            self.assertTrue(exported["ok"])
            export_dir = os.path.join(self.tmp.name, "EliteForgeProfiles")
            self.assertIn((export_dir, 1000, 1000), chown_calls)
            self.assertIn((exported["path"], 1000, 1000), chown_calls)

        asyncio.run(run())

    def test_ownership_only_for_created_items_and_never_follows_symlinks(self) -> None:
        import decky

        lchown_calls: list[tuple[str, int, int]] = []
        chown_calls: list[tuple[str, int, int]] = []

        def fake_lchown(path: str, uid: int, gid: int) -> None:
            lchown_calls.append((path, uid, gid))

        def fake_chown(path: str, uid: int, gid: int, *args: object, **kwargs: object) -> None:
            chown_calls.append((path, uid, gid))

        decky.DECKY_USER = "deck"  # type: ignore[attr-defined]
        fake_pw = types.SimpleNamespace(pw_uid=1000, pw_gid=1000)

        async def run() -> None:
            with (
                mock.patch("os.geteuid", return_value=0),
                mock.patch("pwd.getpwnam", return_value=fake_pw),
                mock.patch("os.lchown", side_effect=fake_lchown),
                mock.patch("os.chown", side_effect=fake_chown),
            ):
                created = await self.plugin.library_create("Alpha")
                self.assertTrue(created["ok"])
                settings_dir = os.path.join(self.tmp.name, "settings")
                self.assertIn((settings_dir, 1000, 1000), lchown_calls)
                self.assertTrue(any(p.startswith(settings_dir + os.sep) for p, _, _ in lchown_calls))
                self.assertEqual(chown_calls, [])

                lchown_calls.clear()
                created2 = await self.plugin.library_create("Beta")
                self.assertTrue(created2["ok"])
                self.assertNotIn((settings_dir, 1000, 1000), lchown_calls)

                lchown_calls.clear()
                exported = await self.plugin.library_export_file(created["profile"])
                self.assertTrue(exported["ok"])
                export_dir = os.path.join(self.tmp.name, "EliteForgeProfiles")
                self.assertEqual(lchown_calls, [(export_dir, 1000, 1000), (exported["path"], 1000, 1000)])

                lchown_calls.clear()
                reexported = await self.plugin.library_export_file(created["profile"])
                self.assertTrue(reexported["ok"])
                self.assertEqual(lchown_calls, [])

                lchown_calls.clear()
                exported2 = await self.plugin.library_export_file(created2["profile"])
                self.assertTrue(exported2["ok"])
                self.assertEqual(lchown_calls, [(exported2["path"], 1000, 1000)])

                outside = tempfile.TemporaryDirectory()
                try:
                    outside_file = os.path.join(outside.name, "target.txt")
                    with open(outside_file, "w", encoding="utf-8") as f:
                        f.write("keep")
                    symlink_file = os.path.join(export_dir, "Link.elitesetup")
                    os.symlink(outside_file, symlink_file)
                    link_prof = dict(created["profile"])
                    link_prof["name"] = "Link"
                    lchown_calls.clear()
                    res_link = await self.plugin.library_export_file(link_prof)
                    self.assertFalse(res_link["ok"])
                    self.assertEqual(lchown_calls, [])
                    with open(outside_file, "r", encoding="utf-8") as f:
                        self.assertEqual(f.read(), "keep")

                    outside_dir = os.path.join(outside.name, "extdir")
                    os.mkdir(outside_dir)
                    import shutil

                    shutil.rmtree(export_dir)
                    os.symlink(outside_dir, export_dir)
                    lchown_calls.clear()
                    await self.plugin.library_export_file(created["profile"])
                    self.assertEqual(lchown_calls, [])
                finally:
                    outside.cleanup()

        asyncio.run(run())

    def test_disabled_trigger_rejected_on_write_and_save_but_legacy_import_loads(self) -> None:
        async def run() -> None:
            bad = {
                "name": "Disabled LT",
                "buttons": {"leftTrigger": {"kind": "disabled"}},
            }
            res_write = await self.plugin.write_slot(1, bad)
            self.assertFalse(res_write["ok"])
            self.assertIn("trigger", res_write["error"].lower())

            res_save = await self.plugin.library_save(bad)
            self.assertFalse(res_save["ok"])
            self.assertIn("trigger", res_save["error"].lower())

            legacy_path = os.path.join(self.tmp.name, "legacy.elitesetup")
            import json

            with open(legacy_path, "w", encoding="utf-8") as f:
                json.dump(bad, f)
            imported = await self.plugin.library_import_file(legacy_path)
            self.assertTrue(imported["ok"])
            self.assertNotIn("leftTrigger", imported["profile"]["buttons"])

        asyncio.run(run())

    def test_reset_all_slots_refuses_different_controller(self) -> None:
        import main
        from eliteforge.session import ControllerError

        writes: list[int] = []
        seen_expected: list[object] = []

        class FakeSession:
            def probe_active_slot(self) -> int:
                return 0

            def write_slot(self, slot: int, pages: object) -> None:
                writes.append(slot)

        class FakeUSBController:
            def __init__(self, expected_serial: object = None, **kwargs: object) -> None:
                seen_expected.append(expected_serial)
                self.expected_serial = expected_serial
                self.serial_number = "SERIAL-B"
                self.device_info = None
                self.is_open = False
                self.session = FakeSession()

            def open(self) -> None:
                if self.expected_serial and self.serial_number != self.expected_serial:
                    raise ControllerError.different_controller()
                self.is_open = True

            def close(self) -> None:
                self.is_open = False

        async def run() -> None:
            self.plugin._slots_serial = "SERIAL-A"
            with mock.patch.object(main, "LinuxEliteUSBController", FakeUSBController):
                res = await self.plugin.reset_all_slots(True)
            self.assertFalse(res["ok"])
            self.assertEqual(res["code"], "differentController")
            self.assertEqual(seen_expected, ["SERIAL-A"])
            self.assertEqual(writes, [])

            live = FakeUSBController()
            live.is_open = True
            self.plugin._live_ctrl = live
            res_live = await self.plugin.reset_all_slots(True)
            self.assertFalse(res_live["ok"])
            self.assertEqual(res_live["code"], "differentController")
            self.assertEqual(writes, [])

        asyncio.run(run())

    def test_reset_all_slots_updates_slots_serial(self) -> None:
        import main

        class FakeSession:
            def probe_active_slot(self) -> int:
                return 0

            def write_slot(self, slot: int, pages: object) -> None:
                pass

        class FakeUSBController:
            def __init__(self, expected_serial: object = None, **kwargs: object) -> None:
                self.expected_serial = expected_serial
                self.serial_number = "SERIAL-B"
                self.device_info = None
                self.is_open = False
                self.session = FakeSession()

            def open(self) -> None:
                self.is_open = True

            def close(self) -> None:
                self.is_open = False

        async def run() -> None:
            self.assertIsNone(self.plugin._slots_serial)
            with mock.patch.object(main, "LinuxEliteUSBController", FakeUSBController):
                res = await self.plugin.reset_all_slots(True)
            self.assertTrue(res["ok"])
            self.assertEqual(self.plugin._slots_serial, "SERIAL-B")
            self.assertEqual(res.get("slotsSerial"), "SERIAL-B")

        asyncio.run(run())

    def test_unexpected_rpc_errors_log_exception_in_all_usb_rpcs(self) -> None:
        import decky
        import main

        class ExplodingUSBController:
            def __init__(self, **kwargs: object) -> None:
                pass

            def open(self) -> None:
                raise RuntimeError("boom")

        async def run() -> None:
            calls = [
                ("test_rumble", lambda: self.plugin.test_rumble()),
                ("preview_light", lambda: self.plugin.preview_light()),
                ("read_calibrations", lambda: self.plugin.read_calibrations()),
                ("calibration_read", lambda: self.plugin.calibration_read("leftStick")),
                ("calibration_start", lambda: self.plugin.calibration_start("leftStick")),
            ]
            with (
                mock.patch.object(main, "LinuxEliteUSBController", ExplodingUSBController),
                mock.patch.object(decky.logger, "exception") as log_exc,
            ):
                for name, fn in calls:
                    log_exc.reset_mock()
                    res = await fn()
                    self.assertFalse(res["ok"], name)
                    self.assertEqual(res["error"], "boom", name)
                    log_exc.assert_called_once()

        asyncio.run(run())

    def test_calibration_read_emits_updated_reading(self) -> None:
        import main
        from eliteforge.calibration import CalibrationReading, CalibrationTarget

        reading = CalibrationReading(
            target=CalibrationTarget.LEFT_STICK,
            state_kind="finished",
            collecting_mask=0,
            values=(849, 3233, 883, 3248),
        )

        class FakeSession:
            def read_calibration(self, target: object) -> CalibrationReading:
                return reading

        class FakeUSBController:
            def __init__(self, **kwargs: object) -> None:
                self.is_open = False
                self.device_info = None
                self.session = FakeSession()

            def open(self) -> None:
                self.is_open = True

            def close(self) -> None:
                self.is_open = False

        async def run() -> None:
            with mock.patch.object(main, "LinuxEliteUSBController", FakeUSBController):
                res = await self.plugin.calibration_read("leftStick")
            self.assertTrue(res["ok"])
            self.assertIn(
                ("elite_calibration_updated", {"target": "leftStick", "reading": reading.to_dict()}),
                self.emitted,
            )

        asyncio.run(run())

    def test_list_export_files_returns_existing_picker_start_dir(self) -> None:
        async def run() -> None:
            export_dir = os.path.join(self.tmp.name, "EliteForgeProfiles")
            self.assertFalse(os.path.exists(export_dir))

            before = await self.plugin.list_export_files()
            self.assertTrue(before["ok"])
            self.assertEqual(before.get("startDir"), self.tmp.name)

            os.mkdir(export_dir)
            after = await self.plugin.list_export_files()
            self.assertTrue(after["ok"])
            self.assertEqual(after.get("startDir"), export_dir)

        asyncio.run(run())

    def test_missing_decky_settings_dir_raises_instead_of_falling_back(self) -> None:
        import decky

        delattr(decky, "DECKY_PLUGIN_SETTINGS_DIR")
        with self.assertRaises(AttributeError):
            self.plugin._get_library()

    def test_close_logs_warning_when_kernel_driver_reattach_fails(self) -> None:
        import ctypes
        from eliteforge.usb_linux import LIBUSB_ERROR_BUSY, LinuxEliteUSBController

        ctrl = LinuxEliteUSBController()
        fake_lib = mock.Mock()
        fake_lib.libusb_attach_kernel_driver.return_value = LIBUSB_ERROR_BUSY
        fake_usb = mock.Mock(lib=fake_lib)
        fake_usb.err_name.return_value = "LIBUSB_ERROR_BUSY"
        ctrl._usb = fake_usb
        ctrl._handle = ctypes.c_void_p(1)
        ctrl._ctx = ctypes.c_void_p(2)
        ctrl._reattach_driver = True
        ctrl._open = True

        with self.assertLogs("eliteforge.usb_linux", level="WARNING") as logs:
            ctrl.close()
        self.assertTrue(any("LIBUSB_ERROR_BUSY" in msg for msg in logs.output))
        fake_lib.libusb_release_interface.assert_called_once()
        fake_lib.libusb_close.assert_called_once()
        fake_lib.libusb_exit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
