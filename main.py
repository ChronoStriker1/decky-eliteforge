"""Decky Loader backend for EliteForge (Xbox Elite Series 2 configurator for BC-250 / Linux)."""

from __future__ import annotations

import asyncio
import glob
import os
import pwd
import sys
import threading
import time
from typing import Any, Optional

import decky

_PLUGIN_DIR = getattr(decky, "DECKY_PLUGIN_DIR", os.path.dirname(os.path.abspath(__file__)))
_PY_MODULES = os.path.join(_PLUGIN_DIR, "py_modules")
if _PY_MODULES not in sys.path:
    sys.path.insert(0, _PY_MODULES)

from eliteforge.calibration import CalibrationTarget
from eliteforge.gip import GIPCommand, GIPFrame
from eliteforge.input_state import BatteryStatus, DeviceInfo, InputButton, InputState
from eliteforge.library import ProfileLibrary, makedirs_owned
from eliteforge.profile import CodecError, EliteProfile, ProfileCodec, RGBColor, SlotPages
from eliteforge.session import ControllerError
from eliteforge.stick_check import StickCheck, TriggerCheck
from eliteforge.usb_linux import LinuxEliteUSBController, USBDevicePresence, scan_devices


def _ok(data: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": True}
    if data:
        out.update(data)
    return out


def _err(message: str, code: str = "error") -> dict[str, Any]:
    return {"ok": False, "error": message, "code": code}


class Plugin:
    LIVE_WATCHDOG_SECONDS = 300.0
    EXIT_COMBO_HOLD_SECONDS = 1.5

    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._usb_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._live_ctrl: Optional[LinuxEliteUSBController] = None
        self._live_last_ping: float = 0.0
        self._exit_combo_since: Optional[float] = None
        self._last_input_emit: float = 0.0

        self._waiting_default = False
        self._waiting_info: dict[str, Any] = {}
        self._cancel_wait_event = threading.Event()

        self._presence: USBDevicePresence = scan_devices()
        self._device_info: Optional[DeviceInfo] = None
        self._battery: Optional[BatteryStatus] = None
        self._controller_name: str = ""
        self._active_slot: Optional[int] = None
        self._slots: dict[int, EliteProfile] = {}
        self._blank_slots: set[int] = set()
        self._slots_serial: Optional[str] = None
        self._calibrations: dict[str, dict[str, Any]] = {}
        self._input_state = InputState()

        # Stick / trigger health check accumulator
        self._check_phase: str = "idle"  # "idle" | "rest" | "motion"
        self._left_stick_check = StickCheck()
        self._right_stick_check = StickCheck()
        self._left_trigger_check = TriggerCheck()
        self._right_trigger_check = TriggerCheck()

        self._library: Optional[ProfileLibrary] = None
        self._watcher_task: Optional[asyncio.Task] = None
        self._stop_watcher = False

    def _get_library(self) -> ProfileLibrary:
        if self._library is None:
            settings_dir = getattr(decky, "DECKY_PLUGIN_SETTINGS_DIR", os.path.join(_PLUGIN_DIR, "settings"))
            self._library = ProfileLibrary(settings_dir, on_create=self._chown_to_user)
        return self._library

    def _export_dir(self) -> str:
        home = getattr(decky, "DECKY_USER_HOME", os.path.expanduser("~"))
        return os.path.join(home, "EliteForgeProfiles")

    def _picker_start_dir(self) -> str:
        export_dir = self._export_dir()
        if os.path.isdir(export_dir):
            return export_dir
        home = getattr(decky, "DECKY_USER_HOME", os.path.expanduser("~"))
        if os.path.isdir(home):
            return home
        return "/home"

    def _is_in_user_home(self, path: str) -> bool:
        home = getattr(decky, "DECKY_USER_HOME", os.path.expanduser("~"))
        try:
            real_home = os.path.realpath(home)
            real_parent = os.path.realpath(os.path.dirname(os.path.abspath(path)))
            return os.path.commonpath([real_home, real_parent]) == real_home
        except ValueError:
            return False

    def _chown_to_user(self, path: str) -> None:
        if os.geteuid() != 0:
            return
        if not self._is_in_user_home(path):
            return
        uid: Optional[int] = None
        gid: Optional[int] = None
        user = getattr(decky, "DECKY_USER", None)
        if isinstance(user, str) and user:
            try:
                pw = pwd.getpwnam(user)
                uid, gid = pw.pw_uid, pw.pw_gid
            except KeyError:
                pass
        if uid is None or gid is None:
            home = getattr(decky, "DECKY_USER_HOME", os.path.expanduser("~"))
            try:
                st = os.stat(home)
                uid, gid = st.st_uid, st.st_gid
            except OSError:
                return
        if uid != 0 or gid != 0:
            try:
                os.lchown(path, uid, gid)
            except OSError:
                pass

    def _emit_threadsafe(self, event: str, payload: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(decky.emit(event, payload), loop)
        except Exception:
            pass

    # --- Lifecycle ---

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._get_library()
        self._presence = scan_devices()
        self._stop_watcher = False
        self._watcher_task = asyncio.create_task(self._presence_watcher())
        decky.logger.info("EliteForge Decky backend initialized (usb=%s)", self._presence.usb_connected)

    async def _unload(self) -> None:
        self._stop_watcher = True
        self._cancel_wait_event.set()
        try:
            if self._watcher_task is not None:
                self._watcher_task.cancel()
                try:
                    await self._watcher_task
                except (asyncio.CancelledError, Exception):
                    pass
                self._watcher_task = None
        finally:
            await asyncio.to_thread(self._close_live_controller_sync, "unload")
        decky.logger.info("EliteForge Decky backend unloaded")

    async def _presence_watcher(self) -> None:
        while not self._stop_watcher:
            try:
                new_presence = await asyncio.to_thread(scan_devices)
                changed = (
                    new_presence.usb_connected != self._presence.usb_connected
                    or new_presence.bluetooth_connected != self._presence.bluetooth_connected
                    or new_presence.serial != self._presence.serial
                    or new_presence.kernel_driver != self._presence.kernel_driver
                )
                self._presence = new_presence
                if changed:
                    await decky.emit("elite_presence", new_presence.to_dict())
                    if not new_presence.usb_connected:
                        await asyncio.to_thread(self._close_live_controller_sync, "unplugged")

                # Safety watchdog for live capture mode
                if self._live_ctrl is not None and (time.monotonic() - self._live_last_ping) > self.LIVE_WATCHDOG_SECONDS:
                    decky.logger.warning("Live USB capture idle timeout reached; releasing controller back to kernel.")
                    await asyncio.to_thread(self._close_live_controller_sync, "timeout")
                await asyncio.sleep(2.0)
            except asyncio.CancelledError:
                return
            except Exception as err:
                decky.logger.error("Presence watcher error: %s", err)
                try:
                    await asyncio.sleep(2.0)
                except asyncio.CancelledError:
                    return

    # --- Internal USB helpers ---

    def _on_usb_frame(self, frame: GIPFrame) -> None:
        now = time.monotonic()
        trigger_release = False
        emit_snapshot: Optional[dict[str, Any]] = None

        with self._state_lock:
            if frame.command == GIPCommand.HELLO:
                info = DeviceInfo.from_hello(frame.payload)
                if info is not None:
                    self._device_info = info
            elif frame.command == GIPCommand.STATUS:
                bat = BatteryStatus.from_status(frame.payload)
                if bat is not None:
                    self._battery = bat
            elif frame.command == GIPCommand.INPUT:
                self._input_state.apply_input(frame.payload)
                # Hold View + Menu for 1.5s to always allow releasing live capture from the Elite 2 itself!
                if InputButton.VIEW in self._input_state.buttons and InputButton.MENU in self._input_state.buttons:
                    if self._exit_combo_since is None:
                        self._exit_combo_since = now
                    elif now - self._exit_combo_since >= self.EXIT_COMBO_HOLD_SECONDS:
                        self._exit_combo_since = None
                        trigger_release = True
                else:
                    self._exit_combo_since = None
            elif frame.command == GIPCommand.ELITE_INPUT:
                self._input_state.apply_elite(frame.payload)
                if self._input_state.active_slot is not None:
                    self._active_slot = self._input_state.active_slot
                if self._check_phase == "rest":
                    self._left_stick_check.add_rest(
                        self._input_state.raw_left_stick_x, self._input_state.raw_left_stick_y
                    )
                    self._right_stick_check.add_rest(
                        self._input_state.raw_right_stick_x, self._input_state.raw_right_stick_y
                    )
                    self._left_trigger_check.add_rest(self._input_state.raw_left_trigger)
                    self._right_trigger_check.add_rest(self._input_state.raw_right_trigger)
                elif self._check_phase == "motion":
                    self._left_stick_check.add_motion(
                        self._input_state.raw_left_stick_x, self._input_state.raw_left_stick_y
                    )
                    self._right_stick_check.add_motion(
                        self._input_state.raw_right_stick_x, self._input_state.raw_right_stick_y
                    )
                    self._left_trigger_check.add_motion(self._input_state.raw_left_trigger)
                    self._right_trigger_check.add_motion(self._input_state.raw_right_trigger)
            elif frame.command == GIPCommand.GUIDE:
                self._input_state.apply_guide(frame.payload)

            if self._live_ctrl is not None and (now - self._last_input_emit) >= 0.033:
                self._last_input_emit = now
                emit_snapshot = self._input_state.to_dict()

        if emit_snapshot is not None:
            self._emit_threadsafe("elite_input", emit_snapshot)

        if trigger_release:
            decky.logger.info("View+Menu exit combo held; releasing live USB capture.")
            threading.Thread(target=self._close_live_controller_sync, args=("shortcut",), daemon=True).start()

    def _on_live_disconnect(self) -> None:
        self._close_live_controller_sync("unplugged")

    def _close_live_controller_sync(self, reason: str) -> None:
        closed_any = False
        with self._usb_lock:
            if self._live_ctrl is not None:
                ctrl = self._live_ctrl
                self._live_ctrl = None
                ctrl.close()
                closed_any = True
        if closed_any:
            with self._state_lock:
                self._exit_combo_since = None
                self._check_phase = "idle"
            self._presence = scan_devices()
            self._emit_threadsafe("elite_capture_changed", {"capturing": False, "reason": reason})
            self._emit_threadsafe("elite_presence", self._presence.to_dict())

    def _open_temp_or_live(self, expected_serial: Optional[str] = None) -> tuple[LinuxEliteUSBController, bool]:
        """Returns (controller, is_temporary). Must be called with `_usb_lock` held."""
        if self._live_ctrl is not None and self._live_ctrl.is_open:
            if expected_serial and self._live_ctrl.serial_number and self._live_ctrl.serial_number != expected_serial:
                raise ControllerError.different_controller()
            return self._live_ctrl, False

        ctrl = LinuxEliteUSBController(
            expected_serial=expected_serial,
            on_event=self._on_usb_frame,
        )
        ctrl.open()
        if ctrl.device_info is not None:
            with self._state_lock:
                self._device_info = ctrl.device_info
        return ctrl, True

    def _wait_for_default_profile(
        self,
        ctrl: LinuxEliteUSBController,
        target_slot: int,
        timeout_seconds: float = 60.0,
    ) -> None:
        slot = ctrl.session.probe_active_slot()
        with self._state_lock:
            self._active_slot = slot
        if slot == 0:
            return

        self._cancel_wait_event.clear()
        with self._state_lock:
            self._waiting_default = True
            self._waiting_info = {"waiting": True, "activeSlot": slot, "targetSlot": target_slot}
        self._emit_threadsafe("elite_waiting_default", dict(self._waiting_info))

        deadline = time.monotonic() + timeout_seconds
        try:
            while time.monotonic() < deadline:
                if self._cancel_wait_event.is_set():
                    raise ControllerError("cancelled", "Save cancelled while waiting for Profile 0 (Default).")
                if not ctrl.is_open:
                    raise ControllerError.not_connected()
                with self._state_lock:
                    live_slot = self._active_slot
                if live_slot == 0:
                    # Verify via unlock probe before proceeding
                    probed = ctrl.session.probe_active_slot()
                    if probed == 0:
                        return
                else:
                    probed = ctrl.session.probe_active_slot()
                    with self._state_lock:
                        self._active_slot = probed
                    if probed == 0:
                        return
                    if probed != self._waiting_info.get("activeSlot"):
                        with self._state_lock:
                            self._waiting_info = {"waiting": True, "activeSlot": probed, "targetSlot": target_slot}
                        self._emit_threadsafe("elite_waiting_default", dict(self._waiting_info))
                time.sleep(0.35)
            raise ControllerError.custom_profile_active()
        finally:
            with self._state_lock:
                self._waiting_default = False
                self._waiting_info = {"waiting": False}
            self._emit_threadsafe("elite_waiting_default", {"waiting": False})

    # --- Public Decky RPC Methods ---

    async def get_state(self) -> dict[str, Any]:
        presence = await asyncio.to_thread(scan_devices)
        self._presence = presence
        lib = self._get_library()
        with self._state_lock:
            return _ok(
                {
                    "presence": presence.to_dict(),
                    "capturing": self._live_ctrl is not None and self._live_ctrl.is_open,
                    "waitingDefault": dict(self._waiting_info) if self._waiting_default else {"waiting": False},
                    "deviceInfo": self._device_info.to_dict() if self._device_info else None,
                    "battery": self._battery.to_dict() if self._battery else None,
                    "controllerName": self._controller_name,
                    "activeSlot": self._active_slot,
                    "slotsSerial": self._slots_serial,
                    "slots": {str(k): v.to_dict() for k, v in self._slots.items()},
                    "blankSlots": sorted(self._blank_slots),
                    "calibrations": dict(self._calibrations),
                    "input": self._input_state.to_dict(),
                    "library": lib.to_dict(),
                    "exportDir": self._export_dir(),
                }
            )

    async def read_controller(self) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live()
                try:
                    name = ctrl.session.read_name()
                    active = ctrl.session.probe_active_slot()
                    slots: dict[int, EliteProfile] = {}
                    blank: set[int] = set()
                    for slot in (1, 2, 3):
                        pages = ctrl.session.read_slot(slot)
                        if pages.is_blank:
                            blank.add(slot)
                        slots[slot] = ProfileCodec.decode(pages, name=f"Profile {slot}")
                    serial = ctrl.serial_number
                    info = ctrl.device_info
                finally:
                    if is_temp:
                        ctrl.close()

            with self._state_lock:
                self._controller_name = name
                self._active_slot = active
                self._slots = slots
                self._blank_slots = blank
                self._slots_serial = serial
                if info is not None:
                    self._device_info = info

            self._presence = scan_devices()
            return _ok(
                {
                    "presence": self._presence.to_dict(),
                    "deviceInfo": self._device_info.to_dict() if self._device_info else None,
                    "battery": self._battery.to_dict() if self._battery else None,
                    "controllerName": name,
                    "activeSlot": active,
                    "slotsSerial": serial,
                    "slots": {str(k): v.to_dict() for k, v in slots.items()},
                    "blankSlots": sorted(blank),
                }
            )

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("read_controller failed")
            return _err(str(err))

    async def write_slot(
        self,
        slot: int,
        profile_dict: dict[str, Any],
        library_id: Optional[str] = None,
    ) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            slot_num = int(slot)
            if slot_num not in (1, 2, 3):
                raise ControllerError.invalid_slot(slot_num)
            profile = EliteProfile.from_dict(profile_dict, allow_legacy_disabled_triggers=False)
            pages = ProfileCodec.encode(profile)
            expected_serial = self._slots_serial if library_id is None else None

            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live(expected_serial=expected_serial)
                try:
                    self._wait_for_default_profile(ctrl, target_slot=slot_num)
                    ctrl.session.write_slot(slot_num, pages)
                    serial = ctrl.serial_number
                finally:
                    if is_temp:
                        ctrl.close()

            saved_profile = ProfileCodec.decode(pages, name=f"Profile {slot_num}")
            with self._state_lock:
                self._slots[slot_num] = saved_profile
                self._blank_slots.discard(slot_num)
                if serial:
                    self._slots_serial = serial

            lib = self._get_library()
            lib.record_slot_assignment(slot_num, library_id)
            self._presence = scan_devices()
            return _ok(
                {
                    "slot": slot_num,
                    "profile": saved_profile.to_dict(),
                    "blankSlots": sorted(self._blank_slots),
                    "library": lib.to_dict(),
                    "presence": self._presence.to_dict(),
                }
            )

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except CodecError as err:
            return _err(str(err), "unsupportedAssignment")
        except Exception as err:
            decky.logger.exception("write_slot failed")
            return _err(str(err))

    async def cancel_wait_default(self) -> dict[str, Any]:
        self._cancel_wait_event.set()
        return _ok()

    async def reset_slot(self, slot: int, recommended_dead_zone: bool = True) -> dict[str, Any]:
        slot_num = int(slot)
        if slot_num not in (1, 2, 3):
            return _err(f"Invalid slot {slot_num}", "invalidSlot")
        profile = (
            EliteProfile.factory_default(name=f"Profile {slot_num}")
            if recommended_dead_zone
            else ProfileCodec.decode(SlotPages.factory_default(), name=f"Profile {slot_num}")
        )
        return await self.write_slot(slot_num, profile.to_dict(), library_id=None)

    async def reset_all_slots(self, recommended_dead_zone: bool = True) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            expected_serial = self._slots_serial
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live(expected_serial=expected_serial)
                try:
                    self._wait_for_default_profile(ctrl, target_slot=1)
                    updated: dict[int, EliteProfile] = {}
                    for slot_num in (1, 2, 3):
                        profile = (
                            EliteProfile.factory_default(name=f"Profile {slot_num}")
                            if recommended_dead_zone
                            else ProfileCodec.decode(SlotPages.factory_default(), name=f"Profile {slot_num}")
                        )
                        pages = ProfileCodec.encode(profile)
                        ctrl.session.write_slot(slot_num, pages)
                        updated[slot_num] = ProfileCodec.decode(pages, name=f"Profile {slot_num}")
                    serial = ctrl.serial_number
                finally:
                    if is_temp:
                        ctrl.close()

            lib = self._get_library()
            for slot_num in (1, 2, 3):
                lib.record_slot_assignment(slot_num, None)
            with self._state_lock:
                self._slots.update(updated)
                self._blank_slots.clear()
                if serial:
                    self._slots_serial = serial
            self._presence = scan_devices()
            return _ok(
                {
                    "slots": {str(k): v.to_dict() for k, v in self._slots.items()},
                    "slotsSerial": self._slots_serial,
                    "blankSlots": [],
                    "library": lib.to_dict(),
                }
            )

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("reset_all_slots failed")
            return _err(str(err))

    async def write_controller_name(self, name: str) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live()
                try:
                    self._wait_for_default_profile(ctrl, target_slot=0)
                    stored = ctrl.session.write_name(str(name))
                finally:
                    if is_temp:
                        ctrl.close()
            with self._state_lock:
                self._controller_name = stored
            return _ok({"controllerName": stored})

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("write_controller_name failed")
            return _err(str(err))

    async def test_rumble(
        self,
        left_grip: int = 60,
        right_grip: int = 60,
        left_trigger: int = 40,
        right_trigger: int = 40,
        duration_ms: int = 450,
    ) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            dur = max(0.05, min(int(duration_ms), 2500) / 1000.0)
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live()
                try:
                    ctrl.session.rumble(int(left_grip), int(right_grip), int(left_trigger), int(right_trigger))
                    time.sleep(dur)
                    ctrl.session.rumble(0, 0, 0, 0)
                finally:
                    if is_temp:
                        ctrl.close()
            return _ok()

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("test_rumble failed")
            return _err(str(err))

    async def preview_light(
        self,
        color_dict: Optional[dict[str, Any]] = None,
        brightness: int = 100,
        duration_ms: int = 2500,
    ) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            rgb = RGBColor.from_dict(color_dict) if isinstance(color_dict, dict) else RGBColor(255, 255, 255)
            scaled = rgb.scaled(int(brightness))
            dur = max(0.2, min(int(duration_ms), 6000) / 1000.0)
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live()
                try:
                    ctrl.session.preview_light(scaled)
                    if is_temp:
                        time.sleep(dur)
                        ctrl.session.end_light_preview()
                finally:
                    if is_temp:
                        ctrl.close()
            return _ok()

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("preview_light failed")
            return _err(str(err))

    # --- Live Capture Mode ---

    async def start_live_capture(self) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            with self._usb_lock:
                if self._live_ctrl is None or not self._live_ctrl.is_open:
                    ctrl = LinuxEliteUSBController(
                        on_event=self._on_usb_frame,
                        on_disconnect=self._on_live_disconnect,
                    )
                    ctrl.open()
                    self._live_ctrl = ctrl
                    if ctrl.device_info is not None:
                        with self._state_lock:
                            self._device_info = ctrl.device_info
                self._live_last_ping = time.monotonic()
            self._emit_threadsafe("elite_capture_changed", {"capturing": True, "reason": "user"})
            return _ok({"capturing": True})

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("start_live_capture failed")
            return _err(str(err))

    async def stop_live_capture(self) -> dict[str, Any]:
        await asyncio.to_thread(self._close_live_controller_sync, "user")
        return _ok({"capturing": False})

    async def ping_live_capture(self) -> dict[str, Any]:
        self._live_last_ping = time.monotonic()
        return _ok({"capturing": self._live_ctrl is not None and self._live_ctrl.is_open})

    # --- Stick & Trigger Health Check ---

    async def stick_check_reset(self) -> dict[str, Any]:
        with self._state_lock:
            self._check_phase = "idle"
            self._left_stick_check = StickCheck()
            self._right_stick_check = StickCheck()
            self._left_trigger_check = TriggerCheck()
            self._right_trigger_check = TriggerCheck()
        return await self.stick_check_get()

    async def stick_check_set_phase(self, phase: str) -> dict[str, Any]:
        if phase not in ("idle", "rest", "motion"):
            return _err(f"Invalid stick check phase: {phase}")
        with self._state_lock:
            self._check_phase = phase
        return await self.stick_check_get()

    async def stick_check_get(self) -> dict[str, Any]:
        with self._state_lock:
            return _ok(
                {
                    "phase": self._check_phase,
                    "leftStick": self._left_stick_check.to_dict(),
                    "rightStick": self._right_stick_check.to_dict(),
                    "leftTrigger": self._left_trigger_check.to_dict(),
                    "rightTrigger": self._right_trigger_check.to_dict(),
                }
            )

    # --- Hardware Calibration (0x1E) ---

    async def read_calibrations(self) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            readings: dict[str, dict[str, Any]] = {}
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live()
                try:
                    for target in CalibrationTarget:
                        readings[target.key] = ctrl.session.read_calibration(target).to_dict()
                finally:
                    if is_temp:
                        ctrl.close()
            with self._state_lock:
                self._calibrations = readings
            return _ok({"calibrations": readings})

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("read_calibrations failed")
            return _err(str(err))

    async def calibration_read(self, target_key: str) -> dict[str, Any]:
        def _work() -> tuple[str, dict[str, Any]]:
            target = CalibrationTarget.from_key(target_key)
            with self._usb_lock:
                ctrl, is_temp = self._open_temp_or_live()
                try:
                    reading = ctrl.session.read_calibration(target).to_dict()
                finally:
                    if is_temp:
                        ctrl.close()
            with self._state_lock:
                self._calibrations[target.key] = reading
            return target.key, reading

        try:
            key, reading = await asyncio.to_thread(_work)
            await decky.emit("elite_calibration_updated", {"target": key, "reading": reading})
            return _ok({"reading": reading})
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("calibration_read failed")
            return _err(str(err))

    async def calibration_start(self, target_key: str) -> dict[str, Any]:
        def _work() -> dict[str, Any]:
            target = CalibrationTarget.from_key(target_key)
            opened_here = False
            with self._usb_lock:
                if self._live_ctrl is None or not self._live_ctrl.is_open:
                    ctrl = LinuxEliteUSBController(
                        on_event=self._on_usb_frame,
                        on_disconnect=self._on_live_disconnect,
                    )
                    ctrl.open()
                    opened_here = True
                else:
                    ctrl = self._live_ctrl
                try:
                    ctrl.session.start_calibration(target)
                except Exception:
                    if opened_here:
                        ctrl.close()
                    raise
                if opened_here:
                    self._live_ctrl = ctrl
                    self._emit_threadsafe("elite_capture_changed", {"capturing": True, "reason": "calibration"})
                self._live_last_ping = time.monotonic()
            return _ok({"target": target.key})

        try:
            return await asyncio.to_thread(_work)
        except ControllerError as err:
            return _err(err.message, err.code)
        except Exception as err:
            decky.logger.exception("calibration_start failed")
            return _err(str(err))

    async def calibration_pulse(self, strength: int = 10, duration_ms: int = 300) -> dict[str, Any]:
        return await self.test_rumble(strength, strength, strength, strength, duration_ms)

    # --- Profile Library ---

    async def library_list(self) -> dict[str, Any]:
        return _ok({"library": self._get_library().to_dict()})

    async def library_create(self, name: str = "New Profile") -> dict[str, Any]:
        lib = self._get_library()
        created = lib.create_default(name.strip() or "New Profile")
        return _ok({"profile": created.to_dict(), "library": lib.to_dict()})

    async def library_save(self, profile_dict: dict[str, Any]) -> dict[str, Any]:
        try:
            lib = self._get_library()
            profile = EliteProfile.from_dict(profile_dict, allow_legacy_disabled_triggers=False)
            saved = lib.upsert(profile)
            return _ok({"profile": saved.to_dict(), "library": lib.to_dict()})
        except CodecError as err:
            return _err(str(err), "unsupportedAssignment")
        except Exception as err:
            return _err(str(err))

    async def library_duplicate(self, profile_id: str, new_name: Optional[str] = None) -> dict[str, Any]:
        lib = self._get_library()
        cloned = lib.duplicate(profile_id, new_name)
        if cloned is None:
            return _err("Profile not found.", "notFound")
        return _ok({"profile": cloned.to_dict(), "library": lib.to_dict()})

    async def library_rename(self, profile_id: str, new_name: str) -> dict[str, Any]:
        lib = self._get_library()
        renamed = lib.rename(profile_id, new_name)
        if renamed is None:
            return _err("Profile not found.", "notFound")
        return _ok({"profile": renamed.to_dict(), "library": lib.to_dict()})

    async def library_delete(self, profile_id: str) -> dict[str, Any]:
        lib = self._get_library()
        if not lib.delete(profile_id):
            return _err("Profile not found.", "notFound")
        return _ok({"library": lib.to_dict()})

    async def library_export_file(self, profile_dict: dict[str, Any]) -> dict[str, Any]:
        try:
            lib = self._get_library()
            profile = EliteProfile.from_dict(profile_dict)
            export_dir = self._export_dir()
            makedirs_owned(export_dir, self._chown_to_user)
            safe_name = "".join(c if c.isalnum() or c in ("-", "_", " ") else "_" for c in profile.name).strip() or "profile"
            path = os.path.join(export_dir, f"{safe_name}.elitesetup")
            create_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_NOFOLLOW"):
                create_flags |= os.O_NOFOLLOW
            created = False
            try:
                fd = os.open(path, create_flags, 0o644)
                created = True
            except FileExistsError:
                open_flags = os.O_WRONLY | os.O_TRUNC
                if hasattr(os, "O_NOFOLLOW"):
                    open_flags |= os.O_NOFOLLOW
                fd = os.open(path, open_flags)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(lib.export_profile_json(profile))
            if created:
                self._chown_to_user(path)
            return _ok({"path": path})
        except Exception as err:
            return _err(str(err))

    async def list_export_files(self) -> dict[str, Any]:
        export_dir = self._export_dir()
        files: list[dict[str, str]] = []
        if os.path.isdir(export_dir):
            patterns = ("*.elitesetup", "*.eliteprofile", "*.xbe2profile", "*.json")
            seen: set[str] = set()
            for pat in patterns:
                for path in sorted(glob.glob(os.path.join(export_dir, pat))):
                    if path not in seen:
                        seen.add(path)
                        files.append({"name": os.path.basename(path), "path": path})
        return _ok({"exportDir": export_dir, "startDir": self._picker_start_dir(), "files": files})

    async def library_import_file(self, file_path: str) -> dict[str, Any]:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw = f.read()
            lib = self._get_library()
            imported = lib.import_profile_json(raw)
            return _ok({"profile": imported.to_dict(), "library": lib.to_dict()})
        except Exception as err:
            return _err(f"Could not import profile: {err}")
