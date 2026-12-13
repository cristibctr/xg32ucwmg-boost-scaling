"""Apply or undo the XG32UCWMG Boost copy setting on Windows through J29.

Only bit 1 of block 9 register 24h can change. This program
never writes a timing, brightness, firmware or nonvolatile storage address.
The default command is read-only. Requires pyserial.
"""
import argparse
import ctypes as ct
from dataclasses import dataclass
import re
import struct
import sys
import time

BASE = 0xCF01F400
CONTROL = 0x24
ADDRESS = BASE + 4 * CONTROL
BOOST = (1080, 1920, 1080, 3840, 1080, 3840)
NATIVE = (2160, 3840, 2160, 3840, 2160, 3840)
DEFAULT = 0
COPY = 2


class CheckError(RuntimeError):
    pass


@dataclass(frozen=True)
class Display:
    device: str
    model: str
    width: int
    height: int
    hz: int
    x: int = 0
    y: int = 0

    @property
    def boost(self):
        return (self.model == "AUSAA07" and (self.width, self.height) == (1920, 1080)
                and self.hz in (479, 480))

    @property
    def native(self):
        return (self.model == "AUSAA06" and (self.width, self.height) == (3840, 2160)
                and self.hz in (239, 240))


def display():
    """Find one active ASUS by Plug and Play ID, independent of screen order."""
    user = ct.windll.user32

    def device(parent, index):
        # DISPLAY_DEVICEW has no pointer fields on either Windows architecture.
        buf = ct.create_string_buffer(840)
        struct.pack_into("<I", buf, 0, len(buf))
        if not user.EnumDisplayDevicesW(parent, index, buf, 0):
            return None
        name = ct.wstring_at(ct.addressof(buf) + 4)
        flags = struct.unpack_from("<I", buf, 324)[0]
        identifier = ct.wstring_at(ct.addressof(buf) + 328)
        return name, flags, identifier

    matches = []
    for index in range(64):
        parent = device(None, index)
        if parent is None:
            break
        if not parent[1] & 1:
            continue
        for child in range(16):
            panel = device(parent[0], child)
            if panel is None:
                break
            parts = panel[2].upper().split("\\")
            if not panel[1] & 1 or len(parts) < 2 or parts[1] not in ("AUSAA06", "AUSAA07"):
                continue
            mode = ct.create_string_buffer(220)  # DEVMODEW
            struct.pack_into("<H", mode, 68, len(mode))
            if not user.EnumDisplaySettingsW(parent[0], -1, mode):
                raise CheckError("Cannot read the ASUS display mode.")
            width, height, _, hz = struct.unpack_from("<4I", mode, 172)
            x, y = struct.unpack_from("<ii", mode, 76)
            matches.append(Display(parent[0], parts[1], width, height, hz, x, y))
    if len(matches) != 1:
        raise CheckError("Expected one active XG32UCWMG.")
    return matches[0]


def serial_port(name):
    import serial
    from serial.tools import list_ports

    found = [p for p in list_ports.comports() if p.device.upper() == name.upper()]
    if len(found) != 1 or (found[0].vid, found[0].pid) != (0x0403, 0x6001):
        raise CheckError("Expected the tested FTDI adapter on " + name + ".")
    uart = serial.Serial(None, 115200, timeout=0.025, write_timeout=0.7)
    uart.dtr = uart.rts = False
    uart.port = name.upper()
    uart.open()
    return uart


def exchange(uart, command, marker):
    uart.reset_input_buffer()
    data = command.encode("ascii") + b"\r"
    if uart.write(data) != len(data):
        raise CheckError("Incomplete serial command.")
    buf = bytearray()
    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline and len(buf) < 32768:
        buf.extend(uart.read(uart.in_waiting or 1))
        if marker in buf:
            return bytes(buf).split(marker, 1)[0]
    raise CheckError("No complete reply from the scaler.")


def read_half(uart, address):
    if address not in (BASE, BASE + 512):
        raise ValueError("Invalid bank address")
    data = exchange(uart, f"mdw 0x{address:08X} 128", b"mdw OK.")
    result = bytearray()
    for line in data.splitlines():
        m = re.fullmatch(rb"\s*([0-9A-Fa-f]{8})\s*:\s*([0-9A-Fa-f]{8}(?:\s+[0-9A-Fa-f]{8}){3})\s*", line)
        if m is None:
            continue
        if int(m[1], 16) != address + 4 * len(result):
            raise CheckError("Unexpected address in the scaler reply.")
        values = [int(x, 16) for x in m[2].split()]
        if any(v > 255 for v in values):
            raise CheckError("Unexpected scaler register width.")
        result.extend(values)
    if len(result) != 128:
        raise CheckError("Incomplete block 9 snapshot.")
    return bytes(result)


def snapshot(uart):
    return read_half(uart, BASE) + read_half(uart, BASE + 512)


def validate(panel, state, enable):
    if len(state) != 256:
        raise CheckError("Bad snapshot length.")
    shape = tuple(int.from_bytes(state[i:i+2], "little")
                  for i in (0x18, 0x1A, 0x64, 0x68, 0x71, 0x75))
    if not ((panel.boost and shape == BOOST) or
            (not enable and panel.native and shape == NATIVE)):
        raise CheckError("Check the ASUS mode. Enable requires 1920 x 1080 at 480 Hz with Boost on.")
    if state[0x25:0x28] != bytes.fromhex("3A 00 33") or state[0xD0:0xD8] != bytes.fromhex("30 00 01 C0 00 30 00 C0"):
        raise CheckError("Unexpected scaler signature.")
    if state[CONTROL] not in (DEFAULT, COPY):
        raise CheckError("Unknown interpolation setting.")
    if enable:
        if state[0x20:0x24] != b"\x80\0\0\0" or any(state[0xF0:0xFC]):
            raise CheckError("Other image controls differ from the tested baseline.")
        if state[0x8E] != 0x0C:
            raise CheckError("Unexpected FIFO status. Wait for a stable 480 Hz signal and retry.")
    return state[CONTROL]


def write_control(uart, value):
    if value not in (DEFAULT, COPY):
        raise ValueError("Unsupported setting")
    exchange(uart, f"wmem 0x{ADDRESS:08X} 0x{value:02X}", b"wmem OK.")


def settings(state):
    # Exclude live counters. Include both width pairs, sharpness and manual mapping.
    return (state[0x18:0x1C], state[0x20:CONTROL], state[0x25:0x30],
            state[0x62:0x77], state[0xD0:0xD8], state[0xF0:0xFC])


def configure(uart, action, read_display=display, pause=time.sleep):
    if action not in ("status", "enable", "restore"):
        raise ValueError("Unknown action")
    panel = read_display()
    enabling = action == "enable"

    def read():
        data = snapshot(uart)
        if read_display() != panel:
            raise CheckError("The display mode changed during the check.")
        validate(panel, data, enabling)
        return data

    before = read()
    prev = before[CONTROL]
    if action == "status":
        return panel, before, False
    goal = COPY if enabling else DEFAULT
    repeat = read()
    if settings(before) != settings(repeat) or repeat[CONTROL] != prev:
        raise CheckError("Unstable controls. Nothing changed.")
    if prev == goal:
        return panel, repeat, False
    try:
        write_control(uart, goal)
        for delay in (0.12, 0.3):
            pause(delay)
            current = read()
            if settings(before) != settings(current) or current[CONTROL] != goal:
                raise CheckError("The scaler did not hold the change.")
    except BaseException as exc:
        # A missing acknowledgement can follow a successful write.
        # Never put copy mode back after an explicit restore request.
        for _ in range(3):
            try:
                seen = snapshot(uart)
                if seen[CONTROL] == DEFAULT:
                    break
                if seen[CONTROL] != COPY or seen[0x25:0x28] != before[0x25:0x28]:
                    continue
                write_control(uart, DEFAULT)
                if snapshot(uart)[CONTROL] == DEFAULT:
                    break
            except Exception:
                continue
        else:
            raise CheckError("Could not verify recovery. Check COM4 and run Restore.") from exc
        raise CheckError(f"Factory setting confirmed after an error. {exc}") from exc
    return panel, current, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "enable", "restore"), nargs="?", default="status")
    parser.add_argument("--port", default="COM4")
    args = parser.parse_args()
    if sys.platform != "win32" or not re.fullmatch("COM[1-9][0-9]*", args.port.upper()):
        parser.error("Use a Windows COM port.")
    try:
        current = display()
        if not current.boost and not (current.native and args.action != "enable"):
            raise CheckError("Use 1920 x 1080 at 480 Hz with Frame Rate Boost on.")
        with serial_port(args.port) as uart:
            panel, state, changed = configure(uart, args.action)
    except (OSError, RuntimeError, ImportError) as exc:
        print(f"Stopped. {exc}", file=sys.stderr)
        return 1
    print(f"XG32UCWMG   {panel.width} x {panel.height}   {panel.hz} Hz   {args.port}")
    print("Copy setting" if state[CONTROL] == COPY else "Factory interpolation",
          "applied." if changed else "verified.")
    print(f"Block 9   24={state[CONTROL]:02X}   20={state[0x20]:02X}   FIFO={state[0x8E]:02X}")
    if state[CONTROL] == COPY:
        print("Live setting only. Run Enable again if the monitor resets.")
    if state[0x8E] != 0x0C:
        print("The scaler reports a buffer flag. Check the signal.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
