"""Trace register arguments at direct SPARC scaler calls. Read-only, no device access."""
import argparse
from collections import defaultdict
import hashlib
from pathlib import Path
import struct

from compare_scalers import load


# File offsets in the original MPG 321URX releases. Exclude modified images.
MSI = {
    "bea014e37c76f5e49b3b1ea623dd7492f028be4d9d553efbe7485665e8311821": ("012", 0x199238),
    "ccb92cd4fa7278104c05d7d12d9a3b102373b2957f27811e98f913df7202d595": ("016", 0x19A1CC),
    "532d59d03773dba3a6125cd62be974ce753974dcfa891de327eb4690ce831845": ("020", 0x19A288),
    "4934abd71dff21492dda3b2dd630f3539ba1d6639de88f2f3684fd03d59f019e": ("021", 0x19A488),
}
READERS = {
    "wide": (-0x24C, 0x1A8, 0x2D4, 0x5F8),
    "xg27": (-0x234, 0x170, 0x280, 0x4D4),
    "msi": (-0x234, 0x170, 0x280, 0x54C),
}


def addresses(base, layout):
    table = {base: "w16", base - 0x1F0: "w8", base - 0x15C: "mask"}
    for offset, name in zip(READERS[layout], ("r8", "r16", "r16_alt", "r24")):
        table[base + offset] = name
    return table


def branch(w):
    return w & 0xC1C00000 == 0x00800000


def restore(w):
    return w & 0xC1F80000 == 0x81E80000


def flow(program, helpers):
    """SPARC V8, ordinary direct CALLs and integer branches. Indices count words."""
    words = struct.unpack(f">{len(program)//4}I", program)
    edges = defaultdict(list)
    calls = {}
    for i, w in enumerate(words):
        if w >> 30 == 1:
            dst = (i*4 + w*4) & 0xffffffff
            if dst in helpers:
                calls[i] = helpers[dst]
        elif branch(w) and (w >> 25) & 15:
            target = i + ((w & 0x3fffff) ^ 0x200000) - 0x200000
            edges[target].append(i)
    return words, edges, calls


def definition(w, reg):
    """One step backwards. Return a literal, a source register, or unknown."""
    op, dst, op3 = w >> 30, (w >> 25) & 31, (w >> 19) & 63
    if op == 3 and op3 & 4:
        return None, reg  # store
    if op == 2 and op3 == 0x3C:
        return None, None  # window boundary
    if dst != reg:
        return None, reg
    if op == 0 and (w >> 22) & 7 == 4:
        return 0, None  # low byte of SETHI
    if op == 2 and op3 in (0, 2, 0x3D) and (w >> 14) & 31 == 0:
        if w & 0x2000:
            return w & 255, None
        return (None, w & 31) if w & 31 else (0, None)
    if op == 2 and op3 == 1 and w & 0x3fff == 0x20ff:
        return None, (w >> 14) & 31
    return None, None


def resolve(words, edges, site, argument=1):
    """Trace a register argument's low byte, including the CALL delay slot."""
    if not 0 <= argument <= 5:
        raise ValueError("Expected a SPARC register argument (0..5)")
    dest = 8 + argument
    slot = words[site+1]
    value, reg = definition(slot, dest)
    if reg is None:
        return {value}
    if restore(slot) and (slot >> 25) & 31 != dest:
        reg += 16  # restored %oN is the previous %iN
    pending = [(site, reg)]
    seen = set()
    result = set()

    def step(pc, register, delay=None):
        if delay is None:
            pending.append((pc, register))
            return
        literal, src = definition(words[delay], register)
        if src is None:
            result.add(literal)
        else:
            pending.append((pc, src))

    while pending:
        i, reg = pending.pop()
        if (i, reg) in seen:
            continue
        seen.add((i, reg))
        if i < 2 or len(seen) > 1024:
            result.add(None)
            break
        for src in edges.get(i, ()):
            # An unconditional annulled branch always skips the slot.
            step(src, reg, None if words[src] >> 22 == 0xC2 else src+1)
        w, prev = words[i-1], words[i-2]
        if i-1 in edges and (branch(prev) or prev >> 30 == 1 or prev & 0xC1F80000 == 0x81c00000):
            # Another branch can enter the slot of an annulled jump as code.
            step(i-1, reg, i-1)
        if branch(w) or w >> 30 == 1 or w & 0xC1F80000 == 0x81c00000:
            continue
        if branch(prev):
            if (prev >> 25) & 15 != 8:
                step(i-2, reg, None if prev & (1 << 29) else i-1)
        elif prev >> 30 == 1:
            if not restore(w):
                if reg < 16:
                    result.add(None)
                else:
                    step(i-2, reg, i-1)
        elif prev & 0xC1F80000 != 0x81c00000:
            step(i-1, reg, i-1)
    return result or {None}


def inspect(path):
    raw = path.read_bytes()
    msi = MSI.get(hashlib.sha256(raw).hexdigest())
    if msi:
        version, base = msi
        name, program, layout = "MPG321URX " + version, raw, "msi"
    else:
        build, program, _ = load(raw)
        name, base = build.name, build.word_writer
        layout = "xg27" if name.startswith("XG27") else "wide"
    helpers = addresses(base, layout)
    if program[base:base+16] != bytes.fromhex("9DE3BF98 B00E20FF 9E10001A 80A62008"):
        raise ValueError(f"Unexpected word writer for {name}")
    words, edges, calls = flow(program, helpers)
    if set(calls.values()) != set(helpers.values()):
        raise ValueError(f"Missing helper for {name}")
    rows = [(i*4, kind, resolve(words, edges, i)) for i, kind in calls.items()]
    return name, rows


def report(path):
    name, rows = inspect(path)
    reads = sum(kind.startswith("r") for pc, kind, regs in rows)
    print(f"{name}: {reads} read calls, {len(rows)-reads} write calls")
    for pc, kind, regs in rows:
        if None in regs or len(regs) > 1:
            print(f"  {pc:06X} {kind}", ["?" if v is None else f"{v:02X}" for v in regs])
    # Also flag a multi-byte access starting just below F0.
    high = set()
    for pc, kind, regs in rows:
        width = {"w16": 2, "r16": 2, "r16_alt": 2, "r24": 3}.get(kind, 1)
        for reg in regs - {None}:
            if reg >= 0xD0:
                high.add(f"{kind}@{reg:02X}")
            if reg <= 0xFB and reg + width > 0xF0:
                print(f"  F0..FB overlap at {pc:06X} {kind} {reg:02X}")
    print("  Starts at D0 or above:", " ".join(sorted(high)) or "none")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs="+", help="Stock ASUS USB or MSI MPG 321URX images")
    for image in parser.parse_args().images:
        report(image)
