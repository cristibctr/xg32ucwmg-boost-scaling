"""Recompute the Boost findings from the published logs, without serial I/O."""
from collections import defaultdict
from pathlib import Path
import re
from statistics import mean

LOGS = Path(__file__).resolve().parents[1] / "data" / "logs"
BIT = re.compile(r"^T\s*\d+ reg 0x(..) b([0-7]) (..)->(..)  (not held|held)\b", re.M)
CHANGE = re.compile(r"0x(..):(..)->(..)")
VALUE = re.compile(r"^([vh]) (\d+/\d+) (..) held=(\w+) (\S+)$", re.M)
SAMPLE = re.compile(r"^r(\d+) \('([vh])', (\d+), (\d+)\) (\S+) ([\d.]+)$", re.M)
TRAIN = ("120/136", "100/156", "60/196")
EXTRA = ("110/146", "80/176", "40/216", "128/160", "30/90")


def read(name):
    return (LOGS / name).read_text(encoding="utf-8")


def sweep(text):
    """Count unique completed bit rows. Match each end check to its own run."""
    complete, held, late = set(), set(), {}
    for run in text.split("===== soft sweep ")[1:]:
        # Early runs have no base field and used the original block 9 script.
        block = re.search(r"^block 0x(\w+) regs ", run, re.M)
        if block and int(block[1], 16) != 0xCF01F400:
            continue
        tests = {}
        for r, b, old, new, result in BIT.findall(run):
            reg, bit = int(r, 16), int(b)
            if int(old, 16) ^ int(new, 16) != 1 << bit:
                raise ValueError(f"Bad bit flip at {r} bit {b}")
            ok = result == "held"
            complete.add((reg, bit))
            if ok:
                held.add((reg, bit))
            tests[reg, bit] = (int(old, 16), int(new, 16), ok)
        for check in re.findall(r"^end-state check: DIFFERS (.*)$", run, re.M):
            for r, old, end in CHANGE.findall(check):
                reg = int(r, 16)
                if tests.get((reg, 7)) == (int(old, 16), int(end, 16), False):
                    # Only the last bit was left pending in a sequential sweep.
                    late[reg] = sum(1 << b for b in range(8)
                                    if tests.get((reg + 1, b), (0, 0, False))[2])
    return complete, held, late


def values(text):
    out = {}
    for orientation, pair, code, held, value in VALUE.findall(text):
        key = (int(code, 16), pair, orientation)
        if key in out or held != "True" or value == "None":
            raise ValueError(f"Duplicate or invalid sample {key}")
        out[key] = float(value)
    expected = {(v, p, o) for v in range(256) for p in TRAIN for o in "vh"}
    if set(out) != expected:
        raise ValueError("Incomplete 0x20 sweep")
    return out


def comparison(text, date):
    runs = [s for s in text.split("===== cmp ") if s.startswith(date)]
    if len(runs) != 1:
        raise ValueError(f"Expected one comparison for {date}")
    count = int(re.search(r"rounds=(\d+)", runs[0])[1])
    samples = defaultdict(dict)
    for n, o, a, b, cfg, value in SAMPLE.findall(runs[0]):
        series = samples[cfg, f"{a}/{b}", o]
        if int(n) in series:
            raise ValueError("Duplicate comparison row")
        series[int(n)] = float(value)
    for k, series in samples.items():
        if set(series) != set(range(count)):
            raise ValueError(f"Missing rounds for {k}")
    return {k: mean(series.values()) for k, series in samples.items()}


def errors(results, cfg, pairs):
    """Compare orientations and check for displacement of the H control."""
    vh, drift = [], []
    for p in pairs:
        v, h = (results[cfg, p, o] for o in "vh")
        baseline = results["20=80", p, "h"]
        vh.append(abs(v / h - 1))
        drift.append(abs(h / baseline - 1))
    return mean(vh), mean(drift)


def codes(items):
    return " ".join(f"{r:02X}" for r in sorted(items))


def f0_effect(results):
    """Absolute change in V when 20 switches from 80 to 82, in millions."""
    pairs = (*TRAIN, "40/216", "0/255")
    # H is zero for black/white. Use the raw counter and keep the two
    # orientations separate.
    return {p: tuple(abs(results["20=82" + suffix, p, "v"] -
                         results["20=80" + suffix, p, "v"]) / 1e6
                     for suffix in ("", ",F0=01")) for p in pairs}


def sharpness_snapshot(name):
    """Read the three captured states independently of the emulator."""
    text = (LOGS.parent / "register-dumps" / f"banks_{name}.txt").read_text(encoding="utf-8")
    banks = {}
    for section in text.split("== bank 0x")[1:]:
        bank = int(section.split()[0], 16)
        pairs = re.findall(r"\b([0-9A-F]{2}):([0-9A-F]{2})\b", section)
        data = {int(r, 16): int(v, 16) for r, v in pairs}
        if bank in banks or len(data) != 256 or len(pairs) != 256:
            raise ValueError(f"Bad bank {bank:04X} in {name}")
        banks[bank] = data
    return banks


def paired_trials(run):
    """Recover immediate hold masks and high-byte readings from one sweep."""
    masks = {}
    for r, b, _, _, status in BIT.findall(run):
        reg = int(r, 16)
        if 0xF0 <= reg <= 0xFB:
            masks[reg] = masks.get(reg, 0) | ((status == "held") << int(b))
    high = [float(v) for v in re.findall(
        r"^T\s*\d+ reg 0xF[3579B] b\d ..->..  held  metric=\s*([\d.]+)M", run, re.M)]
    return masks, high


def main():
    raw = read("b9soft_log.txt")
    complete, held, late = sweep(raw)
    coverage = {r: sum(1 << b for b in range(8) if (r, b) in complete) for r in range(256)}
    print(f"Soft sweep: {len(complete)}/2048 completed bit positions, {len(held)} held at least once.")
    print("No completed bit row:", codes(r for r, mask in coverage.items() if not mask))
    print("Partial registers (completed mask):",
          " ".join(f"{r:02X}={mask:02X}" for r, mask in coverage.items() if 0 < mask < 255))
    print("Immediate hold masks:", " ".join(
        f"{r:02X}={sum(1 << b for b in range(8) if (r, b) in held):02X}"
        for r in (0x25, 0x27, *range(0xD0, 0xD8))))
    print(f"{len(late)} unheld b7 writes match later end-state changes.")
    for mask in sorted(set(late.values())):
        print(f"  Next register held mask {mask:02X}:", codes(r for r in late if late[r] == mask))

    tail = raw.split("===== soft sweep 2026-12-07 00:52:56 ")[1].split("===== soft sweep")[0]
    later = read("wonly_log.txt").split("01:00:26 baseline")[1]
    post = {int(r, 16): int(v, 16) for r, v in re.findall(r"^reg 0x(..)=(..) b0:", later, re.M)}
    matched = [int(r, 16) for r, _, end in CHANGE.findall(tail) if post.get(int(r, 16)) == int(end, 16)]
    print("Changed bytes still present at the next probe:", codes(matched))
    first = re.search(r"reg 0xF0 b0 .*?metric=\s*([\d.]+)M.*?H:[\d.]+->([\d.]+)M", tail)
    cmp = read("cmp_log.txt")
    f0 = comparison(cmp, "2026-12-07 00:58:50")
    v, h = (f0["20=82,F0=01", "120/136", o] / 1e6 for o in "vh")
    print(f"F0=01 V,H (millions) before F2 sweep: {first[1]}, {first[2]}. After: {v:.1f}, {h:.1f}.")
    masks, high = paired_trials(tail)
    print("Hold masks F0..FB:", bytes(masks[r] for r in range(0xF0, 0xFC)).hex(" ").upper())
    print(f"High bytes F3..FB, {len(high)} readings, V {min(high):.1f}..{max(high):.1f} M")
    effect = f0_effect(f0)
    print("Absolute change in V for 20=80 vs 82 (M), F0=00 and F0=01")
    for pair, (off, on) in effect.items():
        print(f"  {pair:>7} {off:7.3f} {on:7.3f}")
    a, b = map(mean, zip(*effect.values()))
    print(f"  mean    {a:7.3f} {b:7.3f}  reduction {1 - b/a:.2%}")
    for name in ("sharp0", "boost", "sharp100"):
        banks = sharpness_snapshot(name)
        print(f"  {name} bank:20h", " ".join(f"{k:04X}:{v[0x20]:02X}" for k, v in banks.items()))

    table = values(read("val20_log.txt"))
    print(f"0x20 sweep: {len(table)} readings including {sum(x == 0 for x in table.values())} zeros.")
    for pair in TRAIN:
        group = [i for i in range(256) if i & 0x60 == 0x60]
        v = [table[i, pair, "v"] / 1e6 for i in group]
        print(f"  60..7F/E0..FF {pair} V {min(v):.1f}..{max(v):.1f} M, A0 {table[0xA0, pair, 'v']/1e6:.1f} M")

    results = comparison(cmp, "2026-12-06 23:36:54")
    print("0x20   |V/H-1| first 3   |V/H-1| other 5   |H/H_stock-1| other 5   |V/H-1| all 8   penalized other 5")
    for code in ("80", "82", "9E", "99", "69"):
        cfg = "20=" + code
        fit, _ = errors(results, cfg, TRAIN)
        extra, drift = errors(results, cfg, EXTRA)
        overall, _ = errors(results, cfg, TRAIN + EXTRA)
        penalty = mean(abs(results[cfg, p, "h"] / results["20=82", p, "h"] - 1) for p in EXTRA)
        print(f"  {code}   {fit:14.2%}   {extra:16.2%}   {drift:20.2%}"
              f"   {overall:13.2%}   {extra+penalty:17.3f}")


if __name__ == "__main__":
    main()
