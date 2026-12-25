"""Complete unit test suite ported from EliteForge's EliteKitTests.swift + library tests."""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "py_modules"))

from eliteforge.calibration import CalibrationCommand, CalibrationReading, CalibrationTarget
from eliteforge.controls import (
    Assignment,
    CurvesLayout,
    GamepadButton,
    KeyboardKey,
    MappingLayout,
    ProfilePages,
    RemappableControl,
)
from eliteforge.gip import (
    GIPCommand,
    GIPFrame,
    GIPOptions,
    GIPPackets,
    GIPSequence,
    VendorCommand,
    bytes_from_hex,
)
from eliteforge.input_state import DeviceInfo, InputButton, InputState, TriggerStop
from eliteforge.library import ProfileLibrary
from eliteforge.profile import (
    CurvePoint,
    CurvePreset,
    EliteProfile,
    LightSettings,
    ProfileCodec,
    RGBColor,
    SlotPages,
    StickCurve,
    StickSettings,
    TriggerSettings,
    VibrationSettings,
)
from eliteforge.session import ControllerError, ControllerSession, FrameInbox
from eliteforge.stick_check import Direction, StickCheck, TriggerCheck


class Captured:
    RESTORED_DEFAULT = bytes_from_hex(
        "11 05 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 ff 00 00 00 30 30 00 00 00 00 00"
    )
    RIGHT_STICK_CLICK_TO_B = bytes_from_hex(
        "11 04 06 06 07 04 05 06 04 08 09 0a 0b 0c 0d 0e 05 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 00 f5 e2 03 30 30 00 00 00 00 00"
    )
    RIGHT_STICK_INVERTED = bytes_from_hex(
        "11 2b 2b 7f 7f bf bf 2b 2b 7f 7f bf bf 2b 2b 7f 7f bf bf 2b 2b 7f 7f bf bf 00 00 02 "
        "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"
    )
    PADDLE_SHIFT_NORMAL = bytes_from_hex(
        "11 01 06 06 07 04 05 06 04 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 00 f5 e2 03 30 30 00 00 00 00 00"
    )
    PADDLE_SHIFT_SHIFT = bytes_from_hex(
        "11 01 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 00 f5 e2 03 30 30 00 00 00 00 00"
    )
    RIGHT_TRIGGER_F = bytes_from_hex(
        "11 05 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 09 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 ff 00 00 00 30 30 00 00 00 00 80"
    )
    ORANGE_LIGHT = bytes_from_hex(
        "11 05 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ab 00 ab 00 00 00 ab 00 ab 00 00 00 2d 00 ff 6d 20 1c 15 00 00 00 00 00"
    )
    TRIGGERS_67 = bytes_from_hex(
        "11 05 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ab 00 ab 00 00 00 ab 00 ab 00 00 00 64 ff 00 00 00 30 30 00 00 00 00 00"
    )
    MAC_PROFILE_1 = bytes_from_hex(
        "11 0d 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 00 00 ff 00 30 30 00 00 00 00 00"
    )

    @staticmethod
    def slot(normal: bytes, shift: bytes | None = None, curves: bytes = CurvesLayout.DEFAULT_PAGE) -> SlotPages:
        return SlotPages(
            normal_mapping=normal,
            normal_curves=curves,
            shift_mapping=shift if shift is not None else Captured.RESTORED_DEFAULT,
            shift_curves=CurvesLayout.DEFAULT_PAGE,
        )


class SimulatedController:
    def __init__(self) -> None:
        self.inbox = FrameInbox()
        self.pages: dict[int, bytes] = {}
        self.name = ControllerSession.encode_name("Elite")
        self.sent: list[GIPFrame] = []
        self.unlocked = False
        self.drop_next_replies = 0
        self.delay_next_reply = False
        self._delayed: GIPFrame | None = None
        self.reply_delays: list[float] = []
        self.fail_vendor_send: int | None = None
        self._vendor_sends = 0
        self.corrupt_page: int | None = None
        self.active_slot = 0
        self.calibration: dict[int, list[int]] = {
            0x01: [849, 3233, 883, 3248],
            0x04: [1070, 1353, 1896, 3341],
        }
        self.calibrating = 0
        self.calibration_movement_done = True
        self._seq = GIPSequence(start=0x40)

        for slot in (1, 2, 3):
            addrs = ProfilePages.addresses(slot)
            assert addrs is not None
            self.pages[addrs.normal_mapping] = MappingLayout.DEFAULT_PAGE
            self.pages[addrs.shift_mapping] = MappingLayout.DEFAULT_PAGE
            self.pages[addrs.normal_curves] = CurvesLayout.DEFAULT_PAGE
            self.pages[addrs.shift_curves] = CurvesLayout.DEFAULT_PAGE

    def expect_restart(self) -> None:
        pass

    def send(self, frame: GIPFrame) -> None:
        self.sent.append(frame)
        if self._delayed is not None:
            late = self._delayed
            self._delayed = None
            self.inbox.push(late)

        if frame.command == GIPCommand.SYSTEM and len(frame.payload) >= 2:
            target = frame.payload[1]
            if frame.payload[0] == CalibrationCommand.START:
                self.calibrating |= target
                reply = bytes([0x10, 0x00, target])
            elif frame.payload[0] == CalibrationCommand.READ:
                values = list(self.calibration.get(target, [0, 0, 0, 0]))
                state = self.calibrating
                if self.calibrating & target:
                    if self.calibration_movement_done:
                        self.calibrating &= ~target
                        state = 0x10
                    else:
                        values = [0] * len(values)
                buf = bytearray([0x0F, 0x00, state, target])
                if target & 0x0C:
                    buf.append(len(values))
                for val in values:
                    buf.append(val & 0xFF)
                    buf.append((val >> 8) & 0xFF)
                reply = bytes(buf)
            else:
                return
            self.inbox.push(GIPFrame(GIPCommand.SYSTEM, GIPOptions.NEEDS_ACK, self._seq.next(), reply))
            return

        if frame.command != GIPCommand.VENDOR or not frame.payload:
            return

        self._vendor_sends += 1
        if self._vendor_sends == self.fail_vendor_send:
            raise ControllerError.usb("send failed")
        if self.drop_next_replies > 0:
            self.drop_next_replies -= 1
            return

        p = frame.payload
        sub = p[0]
        if sub == VendorCommand.UNLOCK:
            if self.active_slot != 0:
                addrs = ProfilePages.addresses(self.active_slot)
                assert addrs is not None
                reply = bytes([0x03, 0x80, addrs.normal_mapping])
            else:
                self.unlocked = True
                reply = bytes([0x03, 0x00])
        elif sub == VendorCommand.INIT_EXTENDED:
            reply = bytes([0x07, 0x00])
        elif sub == VendorCommand.READ_PAGE:
            data = bytearray(self.pages.get(p[1], b""))
            if p[1] == self.corrupt_page and data:
                data[0] ^= 0xFF
            addrs = ProfilePages.addresses(self.active_slot)
            active = addrs is not None and p[1] in (
                addrs.normal_mapping,
                addrs.normal_curves,
                addrs.shift_mapping,
                addrs.shift_curves,
            )
            reply = bytes([0x02, 0x80 if active else 0x00, p[1], p[2]]) + bytes(data)
        elif sub == VendorCommand.WRITE_PAGE:
            if not self.unlocked:
                reply = bytes([0x01, 0x05, p[1]])
            else:
                self.pages[p[1]] = bytes(p[3:])
                reply = bytes([0x01, 0x00, p[1]])
        elif sub == VendorCommand.READ_NAME:
            reply = bytes([0x05, 0x00]) + self.name
        elif sub == VendorCommand.WRITE_NAME:
            self.name = bytes(p[1:])
            reply = bytes([0x04, 0x00])
        else:
            return

        reply_frame = GIPFrame(GIPCommand.VENDOR, 0x00, self._seq.next(), reply)
        if self.delay_next_reply:
            self.delay_next_reply = False
            self._delayed = reply_frame
            return
        if self.reply_delays:
            delay = self.reply_delays.pop(0)
            t = threading.Timer(delay, self.inbox.push, args=(reply_frame,))
            t.daemon = True
            t.start()
            return
        self.inbox.push(reply_frame)


class FrameTests(unittest.TestCase):
    def test_parse_and_serialize(self) -> None:
        raw = bytes_from_hex("4d 10 07 01 05")
        frame = GIPFrame.parse(raw)
        assert frame is not None
        self.assertEqual(frame.command, 0x4D)
        self.assertEqual(frame.sequence, 7)
        self.assertEqual(frame.payload, b"\x05")
        self.assertEqual(frame.to_bytes(), raw)
        self.assertTrue(frame.needs_ack)

    def test_acknowledgement_matches_windows(self) -> None:
        frame = GIPFrame(0x4D, 0x10, 0x5A, bytes(0x3C))
        self.assertEqual(
            frame.acknowledgement().to_bytes(),
            bytes_from_hex("01 20 5a 09 00 4d 00 3c 00 00 00 00 00"),
        )

    def test_init_sequence(self) -> None:
        frames = [f.to_bytes() for f in GIPPackets.init_sequence(GIPSequence(start=1))]
        self.assertEqual(
            frames,
            [
                bytes_from_hex("05 20 01 01 00"),
                bytes_from_hex("05 20 00 0f 06"),
                bytes_from_hex("4d 10 02 02 07 00"),
                bytes_from_hex("0a 20 03 03 00 01 14"),
                bytes_from_hex("06 20 04 02 01 00"),
                bytes_from_hex("0e 00 05 05 01 00 00 00 00"),
            ],
        )
        self.assertEqual(GIPPackets.usb_to_bluetooth(GIPSequence()).to_bytes(), bytes_from_hex("05 20 00 0f 00"))
        self.assertEqual(
            GIPPackets.keepalive(GIPSequence(start=0x1A)).to_bytes(),
            bytes_from_hex("09 00 1a 09 00 0f 00 00 00 00 ff 00 eb"),
        )

    def test_chunked_acknowledgement(self) -> None:
        raw = bytes_from_hex("04 f1 f7 3a b1 01") + bytes([0xAA] * 58)
        frame = GIPFrame.parse(raw)
        assert frame is not None
        self.assertEqual(frame.chunk_offset, 177)
        self.assertEqual(len(frame.payload), 58)
        self.assertEqual(
            frame.acknowledgement().to_bytes(),
            bytes_from_hex("01 21 f7 09 00 04 21 3a 00 00 00 77 00"),
        )
        nxt = GIPFrame.parse(bytes_from_hex("04 b1 f8 3a 3a") + bytes([0xBB] * 58))
        assert nxt is not None
        self.assertEqual(
            nxt.acknowledgement(total_length=177).to_bytes(),
            bytes_from_hex("01 21 f8 09 00 04 21 74 00 00 00 3d 00"),
        )

    def test_rejects_malformed_frames(self) -> None:
        edge = GIPFrame.parse(bytes_from_hex("04 b1 01 01 ff ff 03 aa"))
        assert edge is not None
        self.assertEqual(edge.chunk_offset, 0xFFFF)
        self.assertEqual(edge.acknowledgement().payload[3:5], b"\xff\xff")
        self.assertIsNone(GIPFrame.parse(bytes_from_hex("04 b1 01 01 80 80 04 aa")))
        self.assertIsNone(GIPFrame.parse(bytes_from_hex("4d 00 01 0a 03 00")))
        self.assertIsNone(GIPFrame.parse(bytes_from_hex("4d 00 01")))

    def test_long_length_varint(self) -> None:
        frame = GIPFrame(0x20, 0, 1, bytes([7] * 200))
        self.assertEqual(GIPFrame.parse(frame.to_bytes()), frame)

    def test_hello_parsing(self) -> None:
        hello = GIPFrame.parse(
            bytes_from_hex("02 21 01 1c 7e ed 83 72 15 38 00 00 5e 04 02 0b 05 00 16 00 10 00 00 00 05 06 01 00 01 00 01 00")
        )
        assert hello is not None
        info = DeviceInfo.from_hello(hello.payload)
        assert info is not None
        self.assertEqual(info.vendor_id, 0x045E)
        self.assertEqual(info.product_id, 0x0B02)
        self.assertEqual(info.firmware, "5.22.16.0")

    def test_input_report(self) -> None:
        state = InputState()
        state.apply_input(bytes_from_hex("10 10 00 02 00 00 ff 7f 00 00 00 00 00 00 04"))
        self.assertEqual(state.buttons, {InputButton.A, InputButton.LEFT_BUMPER, InputButton.PADDLE_UPPER_LEFT})
        self.assertEqual(state.left_trigger, 512)
        self.assertEqual(state.left_stick_x, 32767)
        state.apply_guide(b"\x01")
        self.assertIn(InputButton.GUIDE, state.buttons)

    def test_elite_report_and_raw_axes(self) -> None:
        state = InputState()
        state.apply_elite(bytes(15) + bytes([0x00, 0x06]))
        self.assertEqual(state.active_slot, 0)
        self.assertEqual(state.left_trigger_stop, TriggerStop.SHORT)
        self.assertEqual(state.right_trigger_stop, TriggerStop.MID)

        raw_state = InputState()
        raw_state.apply_elite(bytes_from_hex("00 00 3f 01 00 00 8a fd 96 01 84 05 21 fe 00 03 00"))
        self.assertEqual(raw_state.raw_left_trigger, 319)
        self.assertEqual(raw_state.raw_right_trigger, 0)
        self.assertEqual(raw_state.raw_left_stick_x, -630)
        self.assertEqual(raw_state.raw_left_stick_y, 406)
        self.assertEqual(raw_state.raw_right_stick_x, 1412)
        self.assertEqual(raw_state.raw_right_stick_y, -479)
        self.assertEqual(raw_state.active_slot, 3)
        self.assertEqual(raw_state.left_trigger, 0)


class CodecTests(unittest.TestCase):
    CAPTURED = (
        Captured.RESTORED_DEFAULT,
        Captured.RIGHT_STICK_CLICK_TO_B,
        Captured.PADDLE_SHIFT_NORMAL,
        Captured.PADDLE_SHIFT_SHIFT,
        Captured.RIGHT_TRIGGER_F,
        Captured.ORANGE_LIGHT,
        Captured.TRIGGERS_67,
        Captured.MAC_PROFILE_1,
    )

    def test_round_trip_preserves_every_captured_byte(self) -> None:
        for page in self.CAPTURED:
            pages = SlotPages(
                normal_mapping=page,
                normal_curves=Captured.RIGHT_STICK_INVERTED,
                shift_mapping=page,
                shift_curves=CurvesLayout.DEFAULT_PAGE,
            )
            profile = ProfileCodec.decode(pages, name="x")
            self.assertEqual(ProfileCodec.encode(profile), pages)

    def test_default_decodes_to_no_changes(self) -> None:
        profile = ProfileCodec.decode(SlotPages.factory_default(), name="x")
        self.assertEqual(profile.buttons, {})
        self.assertEqual(profile.shift_buttons, {})
        self.assertEqual(profile.left_stick.curve.preset, CurvePreset.STANDARD)
        self.assertEqual(profile.left_trigger.range, 0xFF)
        self.assertEqual(profile.vibration, VibrationSettings())
        self.assertEqual(profile.light, LightSettings(brightness=100, color=None))

    def test_decode_remaps(self) -> None:
        profile = ProfileCodec.decode(
            Captured.slot(normal=Captured.RIGHT_STICK_CLICK_TO_B, curves=Captured.RIGHT_STICK_INVERTED),
            name="x",
        )
        self.assertEqual(profile.buttons.get(RemappableControl.Y), Assignment.from_button(GamepadButton.A))
        self.assertEqual(profile.buttons.get(RemappableControl.RIGHT_STICK), Assignment.from_button(GamepadButton.B))
        self.assertNotIn(RemappableControl.A, profile.buttons)
        self.assertTrue(profile.right_stick.invert_y)
        self.assertFalse(profile.left_stick.invert_y)

    def test_decode_shift_and_keyboard(self) -> None:
        shift = ProfileCodec.decode(
            Captured.slot(normal=Captured.PADDLE_SHIFT_NORMAL, shift=Captured.PADDLE_SHIFT_SHIFT),
            name="x",
        )
        self.assertEqual(shift.shift_control, RemappableControl.PADDLE_UPPER_RIGHT)
        self.assertEqual(shift.shift_buttons.get(RemappableControl.PADDLE_UPPER_RIGHT), Assignment.shift())

        key = ProfileCodec.decode(Captured.slot(normal=Captured.RIGHT_TRIGGER_F), name="x")
        self.assertEqual(key.buttons.get(RemappableControl.RIGHT_TRIGGER), Assignment.from_key(KeyboardKey(0x09)))
        self.assertEqual(KeyboardKey(0x09).label, "F")

    def test_decode_trigger_shift_with_keyboard_flag(self) -> None:
        normal = bytearray(Captured.RIGHT_TRIGGER_F)
        normal[RemappableControl.LEFT_TRIGGER.mapping_offset] = MappingLayout.CODE_SHIFT
        shift_page = bytearray(Captured.RESTORED_DEFAULT)
        shift_page[RemappableControl.LEFT_TRIGGER.mapping_offset] = MappingLayout.CODE_SHIFT

        decoded = ProfileCodec.decode(Captured.slot(normal=bytes(normal), shift=bytes(shift_page)), name="x")
        self.assertEqual(decoded.buttons.get(RemappableControl.LEFT_TRIGGER), Assignment.shift())
        self.assertEqual(decoded.buttons.get(RemappableControl.RIGHT_TRIGGER), Assignment.from_key(KeyboardKey(0x09)))
        self.assertEqual(decoded.shift_control, RemappableControl.LEFT_TRIGGER)
        self.assertEqual(ProfileCodec.encode(decoded).normal_mapping, bytes(normal))

    def test_decode_light_and_trigger_range(self) -> None:
        profile = ProfileCodec.decode(Captured.slot(normal=Captured.ORANGE_LIGHT), name="x")
        self.assertEqual(profile.light.brightness, 45)
        self.assertEqual(profile.light.color, RGBColor(0xFF, 0x6D, 0x20))
        self.assertEqual(profile.left_trigger.range_percent, 67)
        self.assertEqual(profile.right_trigger.range_percent, 67)

    def test_edits_produce_accessories_bytes(self) -> None:
        profile = ProfileCodec.decode(SlotPages.factory_default(), name="x")
        profile.set_assignment(Assignment.from_key(KeyboardKey(0x09)), RemappableControl.RIGHT_TRIGGER, shift=False)
        self.assertEqual(ProfileCodec.encode(profile).normal_mapping, Captured.RIGHT_TRIGGER_F)
        self.assertEqual(ProfileCodec.encode(profile).shift_mapping, Captured.RESTORED_DEFAULT)

        profile = ProfileCodec.decode(SlotPages.factory_default(), name="x")
        profile.right_stick.invert_y = True
        self.assertEqual(ProfileCodec.encode(profile).normal_curves, Captured.RIGHT_STICK_INVERTED)

    def test_trigger_keyboard_flags_per_trigger_and_preserve_other_bits(self) -> None:
        profile = ProfileCodec.decode(SlotPages.factory_default(), name="x")
        profile.set_assignment(Assignment.from_key(KeyboardKey(0x09)), RemappableControl.RIGHT_TRIGGER, shift=False)
        rt_only = ProfileCodec.encode(profile).normal_mapping
        self.assertEqual(rt_only[52:56], bytes_from_hex("00 00 00 80"))
        self.assertEqual(rt_only, Captured.RIGHT_TRIGGER_F)

        profile = ProfileCodec.decode(SlotPages.factory_default(), name="x")
        profile.set_assignment(Assignment.from_key(KeyboardKey(0x2C)), RemappableControl.LEFT_TRIGGER, shift=False)
        lt_only = ProfileCodec.encode(profile).normal_mapping
        self.assertEqual(lt_only[17], 0x2C)
        self.assertEqual(lt_only[18], 0x00)
        self.assertEqual(lt_only[52:56], bytes_from_hex("00 00 00 40"))
        decoded_lt = ProfileCodec.decode(Captured.slot(normal=lt_only), name="x")
        self.assertEqual(decoded_lt.buttons, {RemappableControl.LEFT_TRIGGER: Assignment.from_key(KeyboardKey(0x2C))})

        profile.set_assignment(Assignment.from_key(KeyboardKey(0x09)), RemappableControl.RIGHT_TRIGGER, shift=False)
        both = ProfileCodec.encode(profile).normal_mapping
        self.assertEqual(both[17], 0x2C)
        self.assertEqual(both[18], 0x09)
        self.assertEqual(both[52:56], bytes_from_hex("00 00 00 c0"))
        decoded_both = ProfileCodec.decode(Captured.slot(normal=both), name="x")
        self.assertEqual(
            decoded_both.buttons,
            {
                RemappableControl.LEFT_TRIGGER: Assignment.from_key(KeyboardKey(0x2C)),
                RemappableControl.RIGHT_TRIGGER: Assignment.from_key(KeyboardKey(0x09)),
            },
        )

        decoded_both.set_assignment(Assignment.standard(), RemappableControl.LEFT_TRIGGER, shift=False)
        cleared_lt = ProfileCodec.encode(decoded_both).normal_mapping
        self.assertEqual(cleared_lt[17], 0x00)
        self.assertEqual(cleared_lt[18], 0x09)
        self.assertEqual(cleared_lt[52:56], bytes_from_hex("00 00 00 80"))

        decoded_both = ProfileCodec.decode(Captured.slot(normal=both), name="x")
        decoded_both.set_assignment(Assignment.standard(), RemappableControl.RIGHT_TRIGGER, shift=False)
        cleared_rt = ProfileCodec.encode(decoded_both).normal_mapping
        self.assertEqual(cleared_rt[17], 0x2C)
        self.assertEqual(cleared_rt[18], 0x00)
        self.assertEqual(cleared_rt[52:56], bytes_from_hex("00 00 00 40"))

        base = bytearray(Captured.RESTORED_DEFAULT)
        base[52:56] = bytes_from_hex("01 23 45 3f")
        prof = ProfileCodec.decode(Captured.slot(normal=bytes(base)), name="x")
        prof.set_assignment(Assignment.from_key(KeyboardKey(0x2C)), RemappableControl.LEFT_TRIGGER, shift=False)
        self.assertEqual(ProfileCodec.encode(prof).normal_mapping[52:56], bytes_from_hex("01 23 45 7f"))
        prof.set_assignment(Assignment.from_key(KeyboardKey(0x09)), RemappableControl.RIGHT_TRIGGER, shift=False)
        self.assertEqual(ProfileCodec.encode(prof).normal_mapping[52:56], bytes_from_hex("01 23 45 ff"))
        prof.set_assignment(Assignment.standard(), RemappableControl.LEFT_TRIGGER, shift=False)
        self.assertEqual(ProfileCodec.encode(prof).normal_mapping[52:56], bytes_from_hex("01 23 45 bf"))
        prof.set_assignment(Assignment.standard(), RemappableControl.RIGHT_TRIGGER, shift=False)
        self.assertEqual(ProfileCodec.encode(prof).normal_mapping[52:56], bytes_from_hex("01 23 45 3f"))

    def test_legacy_lt_page_with_only_rt_flag_and_saved_library_base_pages(self) -> None:
        legacy_space = bytearray(Captured.RESTORED_DEFAULT)
        legacy_space[17] = 0x2C
        legacy_space[55] = 0x80
        decoded_space = ProfileCodec.decode(Captured.slot(normal=bytes(legacy_space)), name="x")
        self.assertEqual(
            decoded_space.buttons,
            {RemappableControl.LEFT_TRIGGER: Assignment.from_key(KeyboardKey(0x2C))},
        )
        reencoded_space = ProfileCodec.encode(decoded_space).normal_mapping
        self.assertEqual(reencoded_space[17], 0x2C)
        self.assertEqual(reencoded_space[18], 0x00)
        self.assertEqual(reencoded_space[52:56], bytes_from_hex("00 00 00 40"))

        legacy_overlap = bytearray(Captured.RESTORED_DEFAULT)
        legacy_overlap[17] = 0x09
        legacy_overlap[55] = 0x80
        decoded_overlap = ProfileCodec.decode(Captured.slot(normal=bytes(legacy_overlap)), name="x")
        self.assertEqual(
            decoded_overlap.buttons,
            {RemappableControl.LEFT_TRIGGER: Assignment.from_button(GamepadButton.DPAD_DOWN)},
        )
        reencoded_overlap = ProfileCodec.encode(decoded_overlap).normal_mapping
        self.assertEqual(reencoded_overlap[17], 0x09)
        self.assertEqual(reencoded_overlap[18], 0x00)
        self.assertEqual(reencoded_overlap[52:56], bytes_from_hex("00 00 00 00"))

        saved_dict = decoded_space.to_dict()
        reloaded = EliteProfile.from_dict(json.loads(json.dumps(saved_dict)))
        encoded_lib = ProfileCodec.encode(reloaded).normal_mapping
        self.assertEqual(encoded_lib[17], 0x2C)
        self.assertEqual(encoded_lib[18], 0x00)
        self.assertEqual(encoded_lib[52:56], bytes_from_hex("00 00 00 40"))

    def test_trigger_edits_preserve_stick_ranges(self) -> None:
        normal = bytearray(Captured.TRIGGERS_67)
        shift = bytearray(Captured.RESTORED_DEFAULT)
        normal[34], normal[40] = 0x60, 0x90
        shift[34], shift[40] = 0x70, 0xA0
        base = Captured.slot(normal=bytes(normal), shift=bytes(shift))
        profile = ProfileCodec.decode(base, name="x")
        profile.left_trigger.range = 0x80
        profile.right_trigger.range = 0x40
        encoded = ProfileCodec.encode(profile)
        for orig, updated in ((normal, encoded.normal_mapping), (shift, encoded.shift_mapping)):
            expected = bytearray(orig)
            expected[32], expected[33] = 0x80, 0
            expected[38], expected[39] = 0x40, 0
            self.assertEqual(updated, bytes(expected))
        self.assertEqual(encoded.normal_curves, base.normal_curves)
        self.assertEqual(encoded.shift_curves, base.shift_curves)

    def test_shift_is_exclusive_and_in_both_layers(self) -> None:
        profile = EliteProfile.factory_default()
        profile.set_assignment(Assignment.shift(), RemappableControl.PADDLE_LOWER_LEFT, shift=False)
        profile.set_assignment(Assignment.shift(), RemappableControl.LEFT_BUMPER, shift=True)
        self.assertEqual(profile.shift_control, RemappableControl.LEFT_BUMPER)
        self.assertNotIn(RemappableControl.PADDLE_LOWER_LEFT, profile.buttons)
        self.assertEqual(profile.shift_buttons.get(RemappableControl.LEFT_BUMPER), Assignment.shift())
        pages = ProfileCodec.encode(profile)
        self.assertEqual(pages.normal_mapping[RemappableControl.LEFT_BUMPER.mapping_offset], MappingLayout.CODE_SHIFT)
        self.assertEqual(pages.shift_mapping[RemappableControl.LEFT_BUMPER.mapping_offset], MappingLayout.CODE_SHIFT)

        profile.set_assignment(Assignment.standard(), RemappableControl.LEFT_BUMPER, shift=False)
        self.assertIsNone(profile.shift_control)
        self.assertNotIn(RemappableControl.LEFT_BUMPER, profile.shift_buttons)

    def test_defaults_use_recommended_dead_zone(self) -> None:
        profile = EliteProfile.factory_default(name="x")
        self.assertEqual(profile.left_stick.dead_zone_percent, 11)
        self.assertEqual(profile.right_stick.dead_zone_percent, 11)
        self.assertEqual(profile.left_stick.preset, CurvePreset.STANDARD)
        self.assertTrue(profile.has_default_settings)
        pages = ProfileCodec.encode(profile)
        self.assertEqual(pages.normal_curves[1:3], bytes([28, 0]))
        self.assertEqual(pages.normal_curves[13:15], bytes([28, 0]))
        self.assertTrue(ProfileCodec.decode(pages, name="x").has_default_settings)
        self.assertFalse(ProfileCodec.decode(SlotPages.factory_default(), name="x").has_default_settings)

    def test_name_keeps_whole_characters(self) -> None:
        raw = ControllerSession.encode_name("ABCDEFGHIJKLMN😀")
        self.assertEqual(ControllerSession.decode_name(raw), "ABCDEFGHIJKLMN")
        self.assertEqual(ControllerSession.decode_name(ControllerSession.encode_name("Pad 😀")), "Pad 😀")

    def test_trigger_range(self) -> None:
        self.assertEqual(TriggerSettings.range_for_percent(67), 0xAB)
        self.assertEqual(TriggerSettings.range_for_percent(100), 0xFF)
        half = TriggerSettings(range=TriggerSettings.range_for_percent(50))
        self.assertAlmostEqual(half.output(0.25), 0.5, delta=0.01)
        self.assertEqual(half.output(0.75), 1.0)
        self.assertEqual(TriggerSettings(range=0).output(0.01), 1.0)

    def test_rejects_curve_with_wrong_point_count(self) -> None:
        with self.assertRaises(ValueError):
            StickCurve.from_dict({"points": [{"x": 10, "y": 10}]})

    def test_independent_y_curve_survives_unrelated_edit(self) -> None:
        curves = bytearray(CurvesLayout.DEFAULT_PAGE)
        y_curve = bytes([0x40, 0x20, 0x80, 0x60, 0xC0, 0xB0])
        curves[7:13] = y_curve
        pages = SlotPages(MappingLayout.DEFAULT_PAGE, bytes(curves), MappingLayout.DEFAULT_PAGE, bytes(curves))
        profile = ProfileCodec.decode(pages, name="x")
        profile.set_assignment(Assignment.from_button(GamepadButton.B), RemappableControl.A, shift=False)
        encoded = ProfileCodec.encode(profile)
        self.assertEqual(encoded.normal_curves[7:13], y_curve)
        self.assertEqual(encoded.shift_curves[7:13], y_curve)

        profile.left_stick.curve = CurvePreset.AGGRESSIVE.curve
        edited = ProfileCodec.encode(profile)
        self.assertEqual(edited.normal_curves[1:7], edited.normal_curves[7:13])

    def test_saving_blank_slot_marks_pages_saved(self) -> None:
        def blank(p: bytes) -> bytes:
            b = bytearray(p)
            b[0] = 0x10
            return bytes(b)

        pages = SlotPages(
            blank(MappingLayout.DEFAULT_PAGE),
            blank(CurvesLayout.DEFAULT_PAGE),
            blank(MappingLayout.DEFAULT_PAGE),
            blank(CurvesLayout.DEFAULT_PAGE),
        )
        profile = ProfileCodec.decode(pages, name="x")
        profile.set_assignment(Assignment.from_button(GamepadButton.A), RemappableControl.Y, shift=False)
        encoded = ProfileCodec.encode(profile)
        self.assertEqual(
            [encoded.normal_mapping[0], encoded.normal_curves[0], encoded.shift_mapping[0], encoded.shift_curves[0]],
            [0x11, 0x11, 0x11, 0x11],
        )

    def test_dead_zone_lives_in_first_curve_point(self) -> None:
        stick = StickSettings()
        self.assertEqual(stick.dead_zone, 0)
        stick.dead_zone = 38
        self.assertEqual(stick.curve.points[0], CurvePoint(38, 0))
        self.assertAlmostEqual(stick.curve.output(0.1), 0.0, delta=0.001)
        self.assertGreater(stick.curve.output(0.5), 0.3)

        stick.dead_zone = 255
        self.assertEqual(stick.dead_zone, StickSettings.MAX_DEAD_ZONE)
        self.assertLess(stick.curve.points[0].x, stick.curve.points[1].x)
        self.assertLess(stick.curve.points[1].x, stick.curve.points[2].x)

        stick.dead_zone = 0
        self.assertEqual(stick.dead_zone, 0)
        self.assertGreater(stick.curve.points[0].y, 0)

        tuned = StickSettings()
        tuned.dead_zone = 28
        tuned.apply_preset(CurvePreset.INSTANT)
        self.assertEqual(tuned.dead_zone, 28)
        self.assertEqual(tuned.preset, CurvePreset.INSTANT)
        tuned.dead_zone = 40
        self.assertEqual(tuned.preset, CurvePreset.INSTANT)
        tuned.dead_zone = 0
        self.assertEqual(tuned.curve, CurvePreset.INSTANT.curve)

        imported = StickSettings(curve=StickCurve((CurvePoint(43, 43), CurvePoint(255, 200), CurvePoint(191, 191))))
        imported.dead_zone = 30
        self.assertLess(imported.curve.points[0].x, imported.curve.points[1].x)
        self.assertLess(imported.curve.points[1].x, imported.curve.points[2].x)

        profile = ProfileCodec.decode(SlotPages.factory_default(), name="x")
        profile.left_stick.dead_zone = 38
        pages = ProfileCodec.encode(profile)
        self.assertEqual(pages.normal_curves[1:3], bytes([38, 0]))
        self.assertEqual(pages.normal_curves[7:9], bytes([38, 0]))
        self.assertEqual(ProfileCodec.decode(pages, name="x").left_stick.dead_zone, 38)

    def test_profile_json_round_trip_and_swift_import(self) -> None:
        profile = EliteProfile.factory_default(name="FPS")
        profile.set_assignment(Assignment.from_button(GamepadButton.Y), RemappableControl.PADDLE_LOWER_RIGHT, shift=False)
        profile.set_assignment(Assignment.from_key(KeyboardKey(0x2C)), RemappableControl.LEFT_TRIGGER, shift=True)
        profile.light.color = RGBColor(1, 2, 3)
        raw = json.dumps(profile.to_dict())
        decoded = EliteProfile.from_dict(json.loads(raw))
        self.assertEqual(decoded.buttons, profile.buttons)
        self.assertEqual(decoded.shift_buttons, profile.shift_buttons)
        self.assertEqual(decoded.light, profile.light)

        # Verify Swift Codable format from macOS EliteForge imports cleanly
        swift_style = {
            "name": "Mac Export",
            "buttons": {"paddleUpperRight": {"button": {"_0": 0x0D}}, "paddleLowerLeft": {"disabled": {}}},
            "shiftButtons": {"leftTrigger": {"key": {"_0": {"usage": 0x09}}}},
            "leftStick": {"curve": {"points": [{"x": 28, "y": 0}, {"x": 127, "y": 127}, {"x": 191, "y": 191}]}, "invertY": False},
            "rightStick": {"curve": {"points": [{"x": 43, "y": 43}, {"x": 127, "y": 127}, {"x": 191, "y": 191}]}, "invertY": True},
            "leftTrigger": {"range": 171},
            "rightTrigger": {"range": 255},
            "vibration": {"leftGrip": 50, "rightGrip": 50, "leftTrigger": 25, "rightTrigger": 25},
            "light": {"brightness": 80, "color": {"red": 0, "green": 255, "blue": 0}},
        }
        imp = EliteProfile.from_dict(swift_style)
        self.assertEqual(imp.buttons[RemappableControl.PADDLE_UPPER_RIGHT], Assignment.from_button(GamepadButton.RIGHT_BUMPER))
        self.assertEqual(imp.buttons[RemappableControl.PADDLE_LOWER_LEFT], Assignment.disabled())
        self.assertEqual(imp.shift_buttons[RemappableControl.LEFT_TRIGGER], Assignment.from_key(KeyboardKey(0x09)))
        self.assertTrue(imp.right_stick.invert_y)

    def test_saved_disabled_trigger_loads_as_default(self) -> None:
        raw = {
            "name": "Legacy Disabled Trigger",
            "buttons": {
                "leftTrigger": {"kind": "disabled"},
                "paddleLowerLeft": {"kind": "disabled"},
            },
            "shiftButtons": {
                "rightTrigger": {"disabled": {}},
            },
        }
        loaded = EliteProfile.from_dict(raw)
        self.assertNotIn(RemappableControl.LEFT_TRIGGER, loaded.buttons)
        self.assertNotIn(RemappableControl.RIGHT_TRIGGER, loaded.shift_buttons)
        self.assertEqual(loaded.assignment(RemappableControl.LEFT_TRIGGER), Assignment.standard())
        self.assertEqual(loaded.assignment(RemappableControl.RIGHT_TRIGGER, shift=True), Assignment.standard())
        self.assertEqual(loaded.buttons.get(RemappableControl.PADDLE_LOWER_LEFT), Assignment.disabled())

        pages = ProfileCodec.encode(loaded)
        self.assertEqual(pages.normal_mapping[17], 0x00)
        self.assertEqual(pages.shift_mapping[18], 0x00)

        loaded.set_assignment(Assignment.disabled(), RemappableControl.LEFT_TRIGGER, shift=False)
        self.assertNotIn(RemappableControl.LEFT_TRIGGER, loaded.buttons)

    def test_encode_and_strict_parse_reject_disabled_trigger(self) -> None:
        from eliteforge.profile import CodecError

        prof = EliteProfile(
            name="Bad Trigger",
            buttons={RemappableControl.LEFT_TRIGGER: Assignment.disabled()},
        )
        with self.assertRaises(CodecError):
            ProfileCodec.encode(prof)

        prof_shift = EliteProfile(
            name="Bad Shift Trigger",
            shift_buttons={RemappableControl.RIGHT_TRIGGER: Assignment.disabled()},
        )
        with self.assertRaises(CodecError):
            ProfileCodec.encode(prof_shift)

        with self.assertRaises(CodecError):
            EliteProfile.from_dict(
                {"name": "Bad", "buttons": {"leftTrigger": {"kind": "disabled"}}},
                allow_legacy_disabled_triggers=False,
            )
        with self.assertRaises(CodecError):
            EliteProfile.from_dict(
                {"name": "Bad", "shiftButtons": {"rightTrigger": {"kind": "disabled"}}},
                allow_legacy_disabled_triggers=False,
            )


class SessionTests(unittest.TestCase):
    def make_session(self, sim: SimulatedController) -> ControllerSession:
        return ControllerSession(link=sim, inbox=sim.inbox, timeout=0.05)

    def test_write_slot_follows_accessories_sequence(self) -> None:
        sim = SimulatedController()
        session = self.make_session(sim)
        profile = EliteProfile.factory_default()
        profile.set_assignment(Assignment.from_button(GamepadButton.A), RemappableControl.Y, shift=False)
        pages = ProfileCodec.encode(profile)
        session.write_slot(2, pages)

        self.assertEqual(session.read_slot(2), pages)
        self.assertEqual(sim.pages[0x22], pages.normal_mapping)
        self.assertEqual(sim.pages[0x20], MappingLayout.DEFAULT_PAGE)

        vendor_subs = [f.payload[0] for f in sim.sent if f.command == GIPCommand.VENDOR]
        self.assertEqual(vendor_subs[:9], [0x07, 0x03, 0x03, 0x01, 0x01, 0x01, 0x01, 0x07, 0x03])
        power_frames = [f for f in sim.sent if f.command == GIPCommand.POWER]
        self.assertEqual(power_frames[-1].payload, b"\x05")

    def test_late_duplicate_reply_does_not_break_verification(self) -> None:
        sim = SimulatedController()
        session = self.make_session(sim)
        sim.delay_next_reply = True
        session.read_slot(1)
        profile = EliteProfile.factory_default()
        profile.set_assignment(Assignment.from_button(GamepadButton.B), RemappableControl.A, shift=False)
        pages = ProfileCodec.encode(profile)
        session.write_slot(1, pages)
        self.assertEqual(sim.pages[0x20], pages.normal_mapping)

    def test_very_late_retry_reply_does_not_break_verification(self) -> None:
        sim = SimulatedController()
        session = self.make_session(sim)
        sim.reply_delays = [0.07, 0.3]
        session.read_slot(1)
        profile = EliteProfile.factory_default()
        profile.set_assignment(Assignment.from_button(GamepadButton.X), RemappableControl.A, shift=False)
        pages = ProfileCodec.encode(profile)
        session.write_slot(1, pages)
        self.assertEqual(session.read_slot(1), pages)

    def test_owed_answer_recorded_when_retry_send_fails(self) -> None:
        sim = SimulatedController()
        session = self.make_session(sim)
        page = 0x20
        sim.reply_delays = [0.07, 0.04]
        sim.fail_vendor_send = 2
        with self.assertRaises(ControllerError):
            session.read_page(page, MappingLayout.SIZE)
        updated = bytearray(MappingLayout.DEFAULT_PAGE)
        updated[5] = 0x05
        sim.pages[page] = bytes(updated)
        self.assertEqual(session.read_page(page, MappingLayout.SIZE), bytes(updated))

    def test_custom_profile_active(self) -> None:
        sim = SimulatedController()
        sim.active_slot = 1
        session = self.make_session(sim)
        self.assertEqual(session.read_slot(1), SlotPages.factory_default())
        with self.assertRaises(ControllerError) as ctx:
            session.write_slot(2, SlotPages.factory_default())
        self.assertEqual(ctx.exception.code, "customProfileActive")
        sim.active_slot = 0
        session.write_slot(2, SlotPages.factory_default())

    def test_probe_active_slot(self) -> None:
        sim = SimulatedController()
        session = self.make_session(sim)
        for slot in (0, 1, 2, 3):
            sim.active_slot = slot
            self.assertEqual(session.probe_active_slot(), slot)

    def test_verify_failure_and_retries(self) -> None:
        sim = SimulatedController()
        sim.corrupt_page = 0x24
        with self.assertRaises(ControllerError) as ctx:
            self.make_session(sim).write_slot(3, SlotPages.factory_default())
        self.assertEqual(ctx.exception.code, "verifyFailed")
        self.assertEqual(ctx.exception.page, 0x24)

        sim2 = SimulatedController()
        sim2.drop_next_replies = 2
        self.assertEqual(self.make_session(sim2).read_name(), "Elite")

    def test_name_round_trip(self) -> None:
        sim = SimulatedController()
        session = self.make_session(sim)
        self.assertEqual(session.write_name("Himothy's Elite 2 long"), "Himothy's Elite")
        reply = bytes_from_hex("48 00 69 00 6d 00 6f 00 74 00 68 00 79 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00")
        self.assertEqual(ControllerSession.decode_name(reply), "Himothy")


class StickCheckAndCalibrationTests(unittest.TestCase):
    def test_rest_offset_and_circle_reach(self) -> None:
        check = StickCheck()
        self.assertIsNone(check.suggested_dead_zone)
        check.add_rest(300, -200)
        self.assertIsNone(check.suggested_dead_zone)
        check.add_rest(1966, 0)
        self.assertAlmostEqual(check.rest_offset, 1966.0 / 32767.0, places=9)
        self.assertEqual(check.suggested_dead_zone, 8)

        circ = StickCheck()
        for step in range(720):
            angle = step / 720.0 * 2.0 * math.pi
            radius = 0.9 if abs(angle - math.pi / 2.0) < 0.2 else 1.0
            circ.add_motion(int(math.cos(angle) * radius * 32767), int(math.sin(angle) * radius * 32767))
        self.assertEqual(circ.coverage, 1.0)
        self.assertAlmostEqual(circ.minimum_reach or 0.0, 0.9, delta=0.002)
        self.assertEqual(circ.short_directions, [Direction.UP])
        self.assertEqual(StickCheck.sector(0.0, 1.0), 18)
        self.assertEqual(StickCheck.sector(1.0, -0.0001), 71)

        tc = TriggerCheck()
        tc.add_rest(12)
        tc.add_rest(4)
        tc.add_motion(1001)
        tc.add_motion(400)
        self.assertEqual(tc.rest, 12)
        self.assertEqual(tc.peak, 1001)

    def test_calibration_replies_and_sequence(self) -> None:
        stick = CalibrationReading.from_reply(bytes_from_hex("0f 00 00 01 51 03 a1 0c 73 03 b0 0c"))
        self.assertEqual(stick, CalibrationReading(CalibrationTarget.LEFT_STICK, "idle", 0, (849, 3233, 883, 3248)))
        trigger = CalibrationReading.from_reply(bytes_from_hex("0f 00 10 04 04 ed 03 5a 05 84 07 03 0d"))
        self.assertEqual(
            trigger, CalibrationReading(CalibrationTarget.LEFT_TRIGGER, "finished", 0, (1005, 1370, 1924, 3331))
        )
        started = CalibrationReading.from_reply(bytes_from_hex("0f 00 04 04 04 00 00 00 00 00 00 00 00"))
        assert started is not None
        self.assertTrue(started.is_collecting)

        sim = SimulatedController()
        session = ControllerSession(link=sim, inbox=sim.inbox, timeout=0.1)
        self.assertEqual(session.read_calibration(CalibrationTarget.LEFT_STICK).state_kind, "idle")
        sim.calibration_movement_done = False
        session.start_calibration(CalibrationTarget.LEFT_STICK)
        early = session.read_calibration(CalibrationTarget.LEFT_STICK)
        self.assertTrue(early.is_collecting)
        self.assertEqual(early.values, (0, 0, 0, 0))
        sim.calibration_movement_done = True
        finished = session.read_calibration(CalibrationTarget.LEFT_STICK)
        self.assertEqual(finished.state_kind, "finished")
        self.assertEqual(finished.values, (849, 3233, 883, 3248))

    def test_profile_library_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lib = ProfileLibrary(tmp)
            p = lib.create_default("FPS Competitive")
            p.set_assignment(Assignment.from_button(GamepadButton.A), RemappableControl.PADDLE_UPPER_RIGHT)
            lib.upsert(p)
            lib.record_slot_assignment(1, p.id)

            reloaded = ProfileLibrary(tmp)
            self.assertEqual(len(reloaded.profiles), 1)
            self.assertEqual(reloaded.profiles[0].name, "FPS Competitive")
            self.assertEqual(
                reloaded.profiles[0].buttons.get(RemappableControl.PADDLE_UPPER_RIGHT),
                Assignment.from_button(GamepadButton.A),
            )
            self.assertEqual(reloaded.slot_assignments.get(1), p.id)


if __name__ == "__main__":
    unittest.main()
