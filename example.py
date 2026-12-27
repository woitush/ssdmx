"""Fades one DMX channel up and down once. Real light: look at the lamp's manual first.

    python example.py CHANNEL [HIGHEST 1-255]        for example:  python example.py 1 80

Opening the interface sends 0 to all 512 channels, and so does leaving it, also after Ctrl+C.
Never point this at a laser or at a smoke or flame machine.
"""

import math
import sys

import ssdmx


def main() -> None:
    try:
        channel, highest = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 80
    except (IndexError, ValueError):
        raise SystemExit(__doc__)
    if not 1 <= channel <= 512 or not 1 <= highest <= 255:
        raise SystemExit(__doc__)
    with ssdmx.Micro() as dmx:
        for step in range(120):                                   # three seconds
            frame = bytearray(512)
            frame[channel - 1] = round(highest * math.sin(math.pi * step / 119))
            dmx.hold(bytes(frame), ssdmx.FRAME_INTERVAL)


if __name__ == "__main__":
    main()
