# ssdmx

A small Python driver for the **SoundSwitch DMX Micro Interface** (USB `15E4:0053`) on Windows. One file, no dependencies: only `ctypes` and WinUSB, which is part of Windows. It sends one DMX universe, 512 channels.

[Opis po polsku](README.pl.md)

> **Unofficial.** Not made, approved or supported by SoundSwitch. The name is used only to say which device this works with.

The idea and the testing are mine; AI wrote the code.

```python
import ssdmx

with ssdmx.Micro() as dmx:         # sends 0 to all 512 channels for about 1.5 s
    frame = bytearray(512)         # frame[0] is DMX address 1
    frame[0] = 255
    dmx.hold(bytes(frame), 2.0)    # repeats the frame 40 times a second
                                   # leaving the block: 0 to all channels again
```

## Before you start

- **Opening the interface already sends something:** 0 on all 512 channels. Lamps go dark. Check that 0 is safe on every channel of everything on your DMX line.
- **Close SoundSwitch.** Only one program can hold the interface. The driver refuses to start while SoundSwitch runs.
- **Be careful with lasers, smoke, flames and strobes.** This file sends whatever you give it and has no safety limits.
- If the program is killed instead of closed, nothing sends the final 0. What the interface does when frames stop has not been measured, so keep a power switch within reach.

## What you need

- Windows and Python 3.10 or newer (tested on 3.13).
- The interface bound to the **WinUSB** driver. On the author's computer it is, with SoundSwitch installed. Other setups were not checked. If opening fails at `WinUsb_Initialize`, the device probably uses another driver.

Copy `ssdmx.py` next to your program. To see whether the interface is found, without opening it or sending anything:

```
python ssdmx.py
```

`python example.py 1 80` fades channel 1 up to 80 and back. That one is real light.

If writes time out, close the program, unplug the interface, plug it in again and start over.

## What was tested

| | |
|---|---|
| `15E4:0053`, Windows 10, Python 3.13 | sending: used on real lamps in one room, with an earlier version of this file that had the device path written in |
| This version, which finds the interface by its USB id | **not confirmed.** Finding and opening worked, but its first try on the real interface ended with a write time-out (Windows error 121) and no lamp lit. The cause is not known yet |
| `15E4:005A` | **not tested.** Another project reports the same protocol; `ssdmx.Micro(untested=True)` looks for it too |
| Control One (`15E4:0054`), Linux, macOS | not supported |

Tests use a stand-in for the USB device and need no hardware: `python -m unittest`.

## API

- `find(untested=False)`: paths of the interfaces plugged in. Opens nothing. A path contains the serial number of the device, so do not paste it into bug reports.
- `Micro(path=None, untested=False)`: context manager. `path` picks one of several interfaces.
- `send(slots)`: one frame of exactly 512 bytes. Keep sending, about 40 a second.
- `hold(slots, seconds)`: repeats a frame.

Problems are reported as `RuntimeError` with Windows' own explanation.

## Where the protocol comes from

The start packets, the frame header and the output pipe were taken from [QLC+ SoundSwitch Integration](https://github.com/jloops412/qlcplus-soundswitch-integration), Copyright (c) 2026 QLC+ SoundSwitch Integration contributors, Apache License 2.0, and rewritten in Python. See [NOTICE](NOTICE) and [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).

Other drivers for these devices: [PanoramicData.Dmx](https://github.com/panoramicdata/PanoramicData.Dmx) (.NET).

## Licence

**Free for any noncommercial use** under the [PolyForm Noncommercial License 1.0.0](LICENSE): private use, hobby projects, study, charities, schools. You may change it and share it on the same terms, keeping the `Required Notice` line from [NOTICE](NOTICE).

**Want to earn money with it?** Selling it, putting it into a paid product or using it in paid work needs a separate agreement. Open an issue and ask.

This is a source-available licence, not an open source one. The protocol constants keep their own licence (Apache 2.0, see above).
