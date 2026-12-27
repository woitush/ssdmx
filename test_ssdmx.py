"""Against a stand-in for Windows and the USB interface: no real one is ever opened here.

    python -m unittest
"""
import ctypes
import io
from contextlib import redirect_stdout
import unittest
from unittest import mock

import ssdmx

PATH = r"\\?\usb#vid_15e4&pid_0053#made-up-serial#{a5dcbf10-6530-11d2-901f-00c04fb951ed}"
OTHER_ID = PATH.replace("0053", "005a")
NOT_OURS = [PATH.replace("15e4", "1234"), PATH.replace("0053", "0054"), r"\\?\usb#root_hub30#4&1&0#{x}"]


class Line:
    """What was written, and when it breaks."""

    def __init__(self, breaks_at=None):
        self.sent, self.closed, self.breaks_at = [], 0, breaks_at

    def write(self, data):
        if self.breaks_at is not None and len(self.sent) >= self.breaks_at:
            raise RuntimeError("cable pulled out")
        self.sent.append(data)

    def close(self):
        self.closed += 1


class Case(unittest.TestCase):
    def setUp(self):
        self.now, self.line, self.opened = 0.0, Line(), []
        for target, new in (("time.sleep", self.sleep), ("time.perf_counter", lambda: self.now), ("soundswitch_running", lambda: False),
                            ("_usb_paths", lambda: [*NOT_OURS, OTHER_ID, PATH]), ("_WinUsb", self.open)):
            patch = mock.patch(f"ssdmx.{target}", new)
            patch.start()
            self.addCleanup(patch.stop)

    def sleep(self, seconds):
        self.now += seconds

    def open(self, path):
        self.opened.append(path)
        return self.line


class Finding(Case):
    def test_only_the_tested_interface_is_found_unless_asked(self):
        self.assertEqual(ssdmx.find(), [PATH])
        self.assertEqual(ssdmx.find(untested=True), [OTHER_ID, PATH])

    def test_the_list_opens_nothing_and_keeps_the_serial_number_to_itself(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ssdmx.main(), 0)
        self.assertEqual(self.opened, [])
        self.assertIn("15E4:0053", out.getvalue())
        self.assertIn("15E4:005A (not tested", out.getvalue())
        self.assertNotIn("serial", out.getvalue())

    def test_nothing_plugged_in(self):
        with mock.patch("ssdmx._usb_paths", lambda: NOT_OURS):
            with self.assertRaisesRegex(RuntimeError, "plugged in"), ssdmx.Micro():
                pass
        self.assertEqual(self.opened, [])


class Sending(Case):
    def test_it_starts_and_ends_in_the_dark(self):
        light = bytes([255]) + bytes(511)
        with ssdmx.Micro() as dmx:
            before = len(self.line.sent)
            dmx.send(light)
        sent, dark = self.line.sent, ssdmx.FRAME_HEADER + bytes(512)
        self.assertEqual(self.opened, [PATH])
        self.assertEqual(sent[0].hex(" "), "73 54 52 74 02 00 04 00 00 00 01 00")
        self.assertEqual(sent[1].hex(" "), "73 54 52 74 02 00 04 00 01 00 ff ff")
        self.assertGreaterEqual(before, 2 + 50)
        self.assertEqual(set(sent[2:before]), {dark})
        self.assertEqual(sent[before], bytes.fromhex("73 54 52 74 01 00 02 02 00 00") + light)
        self.assertEqual(sent[before + 1:], [dark] * 3)
        self.assertEqual({len(frame) for frame in sent[2:]}, {522})
        self.assertEqual(self.line.closed, 1)

    def test_it_goes_dark_after_an_error_and_after_ctrl_c(self):
        for error in (ValueError, KeyboardInterrupt):
            with self.assertRaises(error), ssdmx.Micro() as dmx:
                dmx.send(bytes([9]) * 512)
                raise error
            self.assertEqual(self.line.sent[-3:], [ssdmx.FRAME_HEADER + bytes(512)] * 3)
        self.assertEqual(self.line.closed, 2)

    def test_forty_frames_a_second(self):
        with ssdmx.Micro() as dmx:
            self.assertAlmostEqual(dmx.hold(bytes(512), 2.0), 80, delta=1)

    def test_a_frame_has_512_values_and_needs_an_open_interface(self):
        with ssdmx.Micro() as dmx:
            for wrong in (b"", bytes(511), bytes(513)):
                with self.assertRaises(ValueError):
                    dmx.send(wrong)
        with self.assertRaisesRegex(RuntimeError, "not open"):
            dmx.send(bytes(512))

    def test_soundswitch_must_be_closed(self):
        with mock.patch("ssdmx.soundswitch_running", lambda: True):
            with self.assertRaisesRegex(RuntimeError, "SoundSwitch is running"), ssdmx.Micro():
                pass
        self.assertEqual(self.opened, [])

    def test_a_cable_pulled_out_is_reported_and_the_handle_is_let_go(self):
        self.line.breaks_at = 1                                     # while starting
        with self.assertRaisesRegex(RuntimeError, "cable"), ssdmx.Micro():
            pass
        self.assertEqual(self.line.closed, 1)
        self.line = Line()                                          # in the middle: the first error is the one told
        with self.assertRaisesRegex(KeyError, "mine"), ssdmx.Micro():
            self.line.breaks_at = 0
            raise KeyError("mine")
        self.assertEqual(self.line.closed, 1)
        self.line = Line()                                          # only at the end
        with self.assertRaisesRegex(RuntimeError, "cable"), ssdmx.Micro():
            self.line.breaks_at = 0
        self.assertEqual(self.line.closed, 1)


class Windows(unittest.TestCase):
    """The layer that talks to WinUSB, with Windows' functions replaced."""

    def setUp(self):
        self.calls, self.fails, self.short = [], None, 0
        for name in ("get_last_error", "FormatError"):
            patch = mock.patch.object(ctypes, name, {"get_last_error": lambda: 5, "FormatError": lambda code: "denied"}[name], create=True)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch("ssdmx._library", lambda name, table: mock.Mock(**{f"{f}.side_effect": self.function(f) for f in table}))
        patch.start()
        self.addCleanup(patch.stop)

    def function(self, name):
        def call(*args):
            self.calls.append(name)
            if name == "CreateFileW":
                return ssdmx._INVALID_HANDLE if self.fails == name else 77
            if name == "WinUsb_WritePipe":
                args[4]._obj.value = args[3] - self.short
            return self.fails != name
        return call

    def test_open_write_close(self):
        line = ssdmx._WinUsb(PATH)
        line.write(b"12345")
        line.close()
        self.assertEqual(self.calls, ["CreateFileW", "WinUsb_Initialize", "WinUsb_SetPipePolicy", "WinUsb_WritePipe", "WinUsb_Free", "CloseHandle"])

    def test_whatever_fails_is_named_and_let_go(self):
        for name, after in (("CreateFileW", []), ("WinUsb_Initialize", ["CloseHandle"]), ("WinUsb_SetPipePolicy", ["WinUsb_Free", "CloseHandle"])):
            with self.subTest(name):
                self.calls, self.fails = [], name
                with self.assertRaisesRegex(RuntimeError, "Windows error 5"):
                    ssdmx._WinUsb(PATH)
                self.assertEqual(self.calls[self.calls.index(name) + 1:], after)

    def test_half_a_frame_is_an_error(self):
        line = ssdmx._WinUsb(PATH)
        self.short = 2
        with self.assertRaisesRegex(RuntimeError, "sent 3 of 5"):
            line.write(b"12345")


@unittest.skipUnless(ssdmx.sys.platform == "win32", "asks Windows itself")
class Real(unittest.TestCase):
    def test_windows_can_be_asked_what_is_plugged_in(self):
        """Reading a list only; an interface that happens to be there is not opened."""
        self.assertTrue(all(path.startswith("\\\\?\\") for path in ssdmx._usb_paths()))


if __name__ == "__main__":
    unittest.main()
