"""DMX output for the SoundSwitch DMX Micro Interface (USB 15E4:0053) on Windows, in plain Python.

    import ssdmx
    with ssdmx.Micro() as dmx:            # every channel goes to 0 for about a second and a half
        frame = bytearray(512)            # frame[0] is DMX address 1
        frame[0] = 255
        dmx.hold(bytes(frame), 2.0)       # 40 frames a second
                                          # leaving the block: every channel to 0 again

    python ssdmx.py                       # lists the interfaces that are plugged in; opens nothing, sends nothing

Only ctypes and Windows' own WinUSB are used. One program can hold the interface at a time: close SoundSwitch first.
Unofficial: not made, approved or supported by SoundSwitch.

The protocol constants (start packets, frame header, pipe) come from the QLC+ SoundSwitch Integration project,
https://github.com/jloops412/qlcplus-soundswitch-integration (qlcplus/plugins/soundswitch/soundswitchprotocol.h, .cpp),
Copyright (c) 2026 QLC+ SoundSwitch Integration contributors, Apache License 2.0; rewritten here in Python.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import re
import subprocess
import sys
import time

VENDOR = 0x15E4
TESTED = (0x0053,)
UNTESTED = (0x005A,)            # said to speak the same protocol; never tried with this file
SLOTS = 512
PIPE_OUT = 0x01
TIMEOUT_MS = 500
START_PACKETS = (bytes.fromhex("73 54 52 74 02 00 04 00 00 00 01 00"),
                 bytes.fromhex("73 54 52 74 02 00 04 00 01 00 FF FF"))
FRAME_HEADER = bytes.fromhex("73 54 52 74 01 00 02 02 00 00")
FRAME_INTERVAL = 0.025          # seconds: 40 frames a second
WARMUP_FRAMES = 50
DARK = bytes(SLOTS)

_USB_DEVICES = "{A5DCBF10-6530-11D2-901F-00C04FB951ED}"           # Windows' class of all USB devices, the same everywhere
_PRESENT, _INTERFACES = 0x02, 0x10
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class _Guid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class _Interface(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("guid", _Guid), ("flags", wintypes.DWORD), ("reserved", ctypes.c_void_p)]


def _functions(library, table: dict):
    for name, (result, *arguments) in table.items():
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
    return library


def _library(name: str, table: dict):
    if sys.platform != "win32":
        raise RuntimeError("this driver works on Windows only")
    return _functions(ctypes.WinDLL(name, use_last_error=True), table)


def _setupapi():
    handle, pointer = ctypes.c_void_p, ctypes.c_void_p
    return _library("setupapi", {
        "SetupDiGetClassDevsW": (handle, ctypes.POINTER(_Guid), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD),
        "SetupDiEnumDeviceInterfaces": (wintypes.BOOL, handle, pointer, ctypes.POINTER(_Guid), wintypes.DWORD, ctypes.POINTER(_Interface)),
        "SetupDiGetDeviceInterfaceDetailW": (wintypes.BOOL, handle, ctypes.POINTER(_Interface), pointer, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD), pointer),
        "SetupDiDestroyDeviceInfoList": (wintypes.BOOL, handle)})


def _usb_paths() -> list[str]:
    """The Windows paths of every USB device plugged in now (a question to Windows, not to the devices)."""
    api, guid, paths = _setupapi(), _Guid(), []
    ctypes.OleDLL("ole32").CLSIDFromString(_USB_DEVICES, ctypes.byref(guid))
    devices = api.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, _PRESENT | _INTERFACES)
    if devices in (None, _INVALID_HANDLE):
        raise _failed("SetupDiGetClassDevs")
    try:
        found = _Interface(size=ctypes.sizeof(_Interface))
        while api.SetupDiEnumDeviceInterfaces(devices, None, ctypes.byref(guid), len(paths), ctypes.byref(found)):
            need = wintypes.DWORD(0)
            api.SetupDiGetDeviceInterfaceDetailW(devices, ctypes.byref(found), None, 0, ctypes.byref(need), None)
            detail = ctypes.create_string_buffer(max(need.value, 8))
            # The structure is a 4-byte size and then the text; Windows wants the size of its fixed part there.
            wintypes.DWORD.from_buffer(detail).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not api.SetupDiGetDeviceInterfaceDetailW(devices, ctypes.byref(found), detail, len(detail), None, None):
                raise _failed("SetupDiGetDeviceInterfaceDetail")
            paths.append(ctypes.wstring_at(ctypes.addressof(detail) + 4))
    finally:
        api.SetupDiDestroyDeviceInfoList(devices)
    return paths


def product(path: str) -> int | None:
    """The product id in the path of one of the maker's devices; None for anybody else's."""
    found = re.search(r"vid_([0-9a-f]{4})&pid_([0-9a-f]{4})", path, re.IGNORECASE)
    return int(found[2], 16) if found and int(found[1], 16) == VENDOR else None


def find(untested: bool = False) -> list[str]:
    """The paths of the interfaces plugged in now. Nothing is opened. A path holds the serial number of the device."""
    wanted = TESTED + (UNTESTED if untested else ())
    return [path for path in _usb_paths() if product(path) in wanted]


def soundswitch_running() -> bool:
    listing = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", check=True).stdout
    return "soundswitch" in listing.lower()


def _failed(step: str) -> RuntimeError:
    code = ctypes.get_last_error()
    return RuntimeError(f"{step} failed: Windows error {code} ({ctypes.FormatError(code).strip()})")


class _WinUsb:
    """One open device: writes to its output pipe."""

    def __init__(self, path: str):
        handle, ulong = ctypes.c_void_p, wintypes.ULONG
        self._kernel32 = _library("kernel32", {
            "CreateFileW": (handle, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, handle),
            "CloseHandle": (wintypes.BOOL, handle)})
        self._winusb = _library("winusb", {
            "WinUsb_Initialize": (wintypes.BOOL, handle, ctypes.POINTER(handle)), "WinUsb_Free": (wintypes.BOOL, handle),
            "WinUsb_SetPipePolicy": (wintypes.BOOL, handle, ctypes.c_ubyte, ulong, ulong, ctypes.c_void_p),
            "WinUsb_WritePipe": (wintypes.BOOL, handle, ctypes.c_ubyte, ctypes.c_char_p, ulong, ctypes.POINTER(ulong), ctypes.c_void_p)})
        # read and write, shared, only if it exists, overlapped (WinUSB asks for it)
        self._file = self._kernel32.CreateFileW(path, 0xC0000000, 0x3, None, 3, 0x80 | 0x40000000, None)
        if self._file in (None, _INVALID_HANDLE):
            raise _failed("opening the interface (is another program using it?)")
        self._usb = handle()
        if not self._winusb.WinUsb_Initialize(self._file, ctypes.byref(self._usb)):
            error = _failed("WinUsb_Initialize (does the interface use the WinUSB driver?)")
            self._kernel32.CloseHandle(self._file)
            raise error
        timeout = ulong(TIMEOUT_MS)
        if not self._winusb.WinUsb_SetPipePolicy(self._usb, PIPE_OUT, 0x03, ctypes.sizeof(timeout), ctypes.byref(timeout)):
            error = _failed("WinUsb_SetPipePolicy")
            self.close()
            raise error

    def write(self, data: bytes) -> None:
        sent = wintypes.ULONG(0)
        if not self._winusb.WinUsb_WritePipe(self._usb, PIPE_OUT, data, len(data), ctypes.byref(sent), None):
            raise _failed("WinUsb_WritePipe")
        if sent.value != len(data):
            raise RuntimeError(f"sent {sent.value} of {len(data)} bytes")

    def close(self) -> None:
        self._winusb.WinUsb_Free(self._usb)
        self._kernel32.CloseHandle(self._file)


class Micro:
    """The interface as a context manager: opening it and leaving it both send 0 to all 512 channels.

    path: one of find(), when several are plugged in; the first one otherwise.
    untested: also look for the product ids nobody has tried with this file.
    """

    def __init__(self, path: str | None = None, *, untested: bool = False):
        self._path, self._untested, self._line = path, untested, None

    def __enter__(self) -> "Micro":
        if soundswitch_running():
            raise RuntimeError("SoundSwitch is running; close it first")
        path = self._path or next(iter(find(self._untested)), None)
        if path is None:
            raise RuntimeError("no SoundSwitch DMX Micro Interface is plugged in")
        self._line = _WinUsb(path)
        try:
            for packet in START_PACKETS:
                self._line.write(packet)
            time.sleep(0.2)
            self.hold(DARK, WARMUP_FRAMES * FRAME_INTERVAL)
        except BaseException:
            self._close()
            raise
        return self

    def __exit__(self, kind, *_) -> None:
        try:
            for _ in range(3):
                self.send(DARK)
                time.sleep(FRAME_INTERVAL)
        except RuntimeError:
            if kind is None:            # else: what went wrong first is the thing to report
                raise
        finally:
            self._close()

    def _close(self) -> None:
        line, self._line = self._line, None
        if line is not None:
            line.close()

    def send(self, slots: bytes) -> None:
        """One frame; slots[0] is DMX address 1. Keep sending, about 40 a second."""
        if len(slots) != SLOTS:
            raise ValueError("a frame needs exactly 512 slot values")
        if self._line is None:
            raise RuntimeError("the interface is not open: use it inside `with Micro() as dmx:`")
        self._line.write(FRAME_HEADER + bytes(slots))

    def hold(self, slots: bytes, seconds: float) -> int:
        """Repeats one frame at 40 Hz for the given time; returns how many were sent."""
        frames, end = 0, time.perf_counter() + seconds
        while time.perf_counter() < end:
            before = time.perf_counter()
            self.send(slots)
            frames += 1
            time.sleep(max(0.0, FRAME_INTERVAL - (time.perf_counter() - before)))
        return frames


def main() -> int:
    found = find(untested=True)
    for path in found:                  # the serial number stays out: this output ends up in bug reports
        known = "" if product(path) in TESTED else " (not tested with this driver)"
        print(f"SoundSwitch DMX Micro Interface, USB {VENDOR:04X}:{product(path):04X}{known}")
    print(f"{len(found)} found. Nothing was opened or sent." if found else "No interface is plugged in.")
    return 0 if found else 1


if __name__ == "__main__":
    raise SystemExit(main())
