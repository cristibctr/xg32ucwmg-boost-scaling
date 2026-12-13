"""Replay the Boost measurements. Use --live for a read-only full-screen check."""
import argparse
import csv
import ctypes as ct
from pathlib import Path
import random
import re
from statistics import median
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boost_copy as bc

LOG = Path(__file__).resolve().parents[1] / "data" / "logs" / "copy_20261213.csv"
WIDTH, HEIGHT = 1920, 1080
BINARY = ("v", "v2", "v6", "random", "i8", "i32", "s100", "s959", "s960")
SEQUENCE = ("gray", "black", *BINARY, "gray")


def pixels(name):
    if name in ("black", "gray"):
        return bytes([128 if name == "gray" else 0]) * WIDTH
    if name == "random":
        rng = random.Random(40803)
        return bytes(rng.choice((0, 255)) for _ in range(WIDTH))
    if name not in BINARY:
        raise ValueError(name)
    n = int(name[1:] or "1")
    if name.startswith("s"):
        return bytes(n) + b"\xff" + bytes(WIDTH - n - 1)
    if name.startswith("i"):
        return (b"\xff" + bytes(n - 1)) * (WIDTH // n)
    return (bytes(n) + b"\xff" * n) * (WIDTH // (2 * n))


def expected(name):
    """Count black/white transitions inside the measured left half, per row."""
    half = pixels(name)[:WIDTH // 2]
    return sum(a != b for a, b in zip(half, half[1:]))


def matches(name, sample):
    if name == "gray":
        return sample[0] > 100_000_000 and sample[1] > 0 and sample[2] > 0
    return sample == (0, 0, HEIGHT * expected(name))


def samples(record):
    return tuple(median(int(record[f"{key}_{i}"]) for i in range(1, 4)
                        if record[f"{key}_{i}"] != "")
                 for key in ("sum40", "sum44", "sumD0"))


def column_scan(rows):
    """Check every raw sample. A gray response above white is an empirical observation."""
    controls = 0
    positions = {}
    retries = {}
    for record in rows:
        counts = (int(record["sumD0_1"]), int(record["sumD0_2"]))
        level = int(record["level"])
        attempt = record["attempt"]
        if attempt == "control":
            if record["x"] != "" or level != 0 or counts != (0, 0):
                raise ValueError("Invalid black control.")
            controls += 1
            continue
        x = int(record["x"])
        if attempt not in ("initial", "retry"):
            raise ValueError("Unknown attempt.")
        pair = (positions if attempt == "initial" else retries).setdefault(x, {})
        if level not in (128, 255) or level in pair:
            raise ValueError(f"Unexpected level at {x}.")
        pair[level] = counts
    outside = (960, 961, 1152, 1408, 1664, 1919)
    if controls != 17 + len(retries) or set(positions) != set(range(960)).union(outside):
        raise ValueError("Incomplete column scan.")
    # Use a repeat only when the initial pair contains an impossible edge count.
    # Preserve the raw 32-bit samples. Do not mask the high bit.
    for x, repeat in retries.items():
        first = positions.get(x, {})
        if set(first) != {128, 255} or max(map(max, first.values())) <= (WIDTH - 1) * HEIGHT:
            raise ValueError(f"Unjustified retry at {x}.")
        positions[x] = repeat
    differences = []
    for x, pair in positions.items():
        edges = 0 if x >= 960 else 1 if x in (0, 959) else 2
        expected_sum = HEIGHT * edges
        if pair.get(255) != (expected_sum, expected_sum) or 128 not in pair:
            raise ValueError(f"Invalid white control or missing gray line at {x}.")
        for gray in pair[128]:
            extra = gray - expected_sum
            if (edges and not 0 < extra <= HEIGHT) or (not edges and extra != 0):
                raise ValueError(f"Unexpected gray response at {x}.")
            if edges:
                differences.append(extra)
    return len(positions) - len(outside), min(differences), max(differences)


def replay():
    with LOG.open(encoding="ascii", newline="") as file:
        data = list(csv.DictReader(file))
    print("Saved readings only. No monitor access.")
    print("Run      Stage        24   Exact binary patterns")
    for run in dict.fromkeys(r["run"] for r in data if r["test"] == "480"):
        batch = [r for r in data if r["run"] == run]
        first = batch[0]
        results = [matches(r["pattern"], samples(r)) for r in batch
                   if r["pattern"] in BINARY and (r["a"], r["b"]) == ("0", "255")]
        print(f"{run}   {first['stage']:12} {first['reg24']}   {sum(results)}/{len(results)}")
    phase = [r for r in data if r["test"] == "fine" and r["reg24"] == "02"]
    print("Largest change across each recorded boundary (decimal delta)")
    for pair in dict.fromkeys((r["a"], r["b"]) for r in phase):
        curve = sorted((int(r["delta"]), samples(r)[2 if pair == ("0", "255") else 0])
                       for r in phase if (r["a"], r["b"]) == pair)
        a, b = max(zip(curve, curve[1:]), key=lambda p: abs(p[0][1] - p[1][1]))
        print(f"{'/'.join(pair):24} {a[0]} -> {b[0]}")

    with LOG.with_name("columns_20261213.csv").open(encoding="ascii", newline="") as file:
        count, low, high = column_scan(csv.DictReader(file))
    print(f"Single-line scan: {count} source columns. Gray minus white ranged from {low} to {high}.")


def counters(uart):
    values = []
    for address, count in ((0xD0040040, 2), (0xD00400D0, 1)):
        reply = bc.exchange(uart, f"mdw 0x{address:08X} {count}", b"mdw OK.")
        pattern = f"{address:08X}".encode() + rb"\s*:" + rb"\s+([0-9A-F]{8})" * count
        found = [m for line in reply.splitlines()
                 if (m := re.fullmatch(pattern, line.strip(), re.IGNORECASE))]
        if len(found) != 1:
            raise bc.CheckError("Incomplete or ambiguous counter reading.")
        values.extend(int(word, 16) for word in found[0].groups())
    return tuple(values)


def measure(uart, panel):
    import tkinter as tk

    user = ct.windll.user32
    window = tk.Tk()
    cancelled = False

    def cancel(event=None):
        nonlocal cancelled
        cancelled = True

    def check():
        window.update()
        if cancelled or user.GetAsyncKeyState(27) & 0x8000:
            raise bc.CheckError("Cancelled.")
        if (canvas.winfo_rootx(), canvas.winfo_rooty(), canvas.winfo_width(),
                canvas.winfo_height()) != (panel.x, panel.y, WIDTH, HEIGHT):
            raise bc.CheckError("The test window does not cover the ASUS.")

    try:
        window.withdraw()
        window.overrideredirect(True)
        window.configure(cursor="none")
        window.bind("<Escape>", cancel)
        window.protocol("WM_DELETE_WINDOW", cancel)
        window.wm_attributes("-topmost", True)
        canvas = tk.Canvas(window, width=WIDTH, height=HEIGHT, highlightthickness=0,
                           bd=0, bg="#808080", cursor="none")
        canvas.pack()
        window.geometry(f"{WIDTH}x{HEIGHT}+0+0")
        window.update_idletasks()
        user.GetAncestor.restype = ct.c_void_p
        handle = ct.c_void_p(user.GetAncestor(ct.c_void_p(window.winfo_id()), 2))
        for _ in range(2):
            if not user.SetWindowPos(handle, ct.c_void_p(-1), panel.x, panel.y, WIDTH, HEIGHT, 0x10):
                raise bc.CheckError("Could not position the test window.")
            window.deiconify()
            window.update()
        results = []
        row = tk.PhotoImage(master=window, width=WIDTH, height=1)
        for name in SEQUENCE:
            check()
            if bc.display() != panel:
                raise bc.CheckError("Display mode changed.")
            row.put("{" + " ".join(f"#{v:02x}{v:02x}{v:02x}" for v in pixels(name)) + "}")
            image = row.zoom(1, HEIGHT)
            canvas.delete("all")
            canvas.create_image(0, 0, anchor="nw", image=image)
            check()
            ct.windll.dwmapi.DwmFlush()
            for _ in range(12):
                time.sleep(0.022)
                check()
            readings = []
            for _ in range(3):
                time.sleep(0.025)
                check()
                readings.append(counters(uart))
            sample = tuple(map(median, zip(*readings)))
            if name in ("gray", "black") and not matches(name, sample):
                raise bc.CheckError(f"Bad {name} reference. Check for sleep or an overlay.")
            results.append((name, sample))
        return results
    finally:
        window.destroy()


def live(port):
    if sys.platform != "win32" or not re.fullmatch("COM[1-9][0-9]*", port.upper()):
        raise bc.CheckError("Use a Windows COM port.")
    ct.windll.user32.SetProcessDpiAwarenessContext(ct.c_void_p(-4))
    panel = bc.display()
    if not panel.boost:
        raise bc.CheckError("Select 1920 x 1080 at 480 Hz with Boost on.")
    with bc.serial_port(port) as uart:
        before = bc.snapshot(uart)
        setting = bc.validate(panel, before, True)
        print(f"1920 x 1080 at {panel.hz} Hz. Block 9 24={setting:02X}. Esc cancels.", flush=True)
        from tkinter import TclError
        try:
            results = measure(uart, panel)
        except TclError as exc:
            raise bc.CheckError(f"Display test interrupted. {exc}") from exc
        after = bc.snapshot(uart)
        if (panel != bc.display() or bc.validate(panel, after, True) != setting or
                bc.settings(before) != bc.settings(after)):
            raise bc.CheckError("Display or scaler settings changed.")
    passed = 0
    print("Pattern    Expected    Measured per row    Sums 40 / 44")
    for name, sample in results:
        if name in BINARY:
            print(f"{name:10} {expected(name):8} {sample[2] / HEIGHT:19.3f}    {sample[0]} / {sample[1]}")
            passed += matches(name, sample)
    if setting == bc.DEFAULT:
        raise bc.CheckError("Factory interpolation is active. Run Enable for pixel copying.")
    if passed != len(BINARY):
        raise bc.CheckError(f"{passed}/{len(BINARY)} matched. Close overlays and retry with a stable signal.")
    print(f"PASS. All {passed} binary patterns and the gray and black references matched.")
    print("Digital check of the left half only. No monitor settings changed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="show patterns and read the ASUS counters")
    parser.add_argument("--port", default="COM4")
    args = parser.parse_args()
    if not args.live:
        replay()
        return 0
    try:
        live(args.port)
    except (OSError, RuntimeError, ImportError) as exc:
        print(f"Check stopped. {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
