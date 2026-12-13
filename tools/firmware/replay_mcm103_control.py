"""Offline MCM103 control loop comparison. Requires qemu-system-sparc.
Guest memory supplies missing hardware. This cannot test flash, power-up,
a DisplayPort link, refresh lock, pixel output, or recovery. No monitor access.
"""

import shutil
import subprocess
import tempfile
import threading
import time
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
TOOLS = HERE
sys.path.insert(0, str(TOOLS))
import boost_firmware as bf
import build_osd as osd
from nvtsc_img import NvtscImage
import replay_leon2 as q
from replay_leon2 import put, load, ins, SPIN, NOP, RETL

if not __debug__:
    raise RuntimeError("Run with assertions enabled.")


def mock_memory(files, pages):
    """Simulate a DDR command echo and ready bits. No physical register access."""
    addr, data = files["ddr"]
    data = bytearray(data)

    def patch(a, value):
        put(data, a - 0x9F21C000, [value])

    assert struct.unpack_from(">I", data, 0x6E84)[0] == ins(3, 0, 1, 12, 16)
    patch(0x9F222E84, ins(3, 0, 1, 12, 0))  # synthetic DDR reply echoes command
    files["ddr"] = addr, data

    def reg(a, v):
        files[f"v{a:08x}"] = (
            (pages[a >> 24] << 24) | (a & 0xFFFFFF),
            struct.pack(">I", v),
        )

    reg(0xC0020324, 1)
    reg(0xC0030324, 1)
    reg(0xC0040324, 1)
    reg(0xF8000100, 0x80)
    for index in (2, 3, 4):
        reg(0xC00001BC + (index << 16), 1)
    for index in (2, 3, 4):
        reg(0xC0000004 + (index << 16), 1)
    reg(0xC0190280, 1)


def jump(to):
    return [*load(1, to), ins(2, 0x38, 0, 1, 0), NOP]


def setval(addr, val):
    return [*load(1, addr), *load(2, val), ins(3, 4, 2, 1, 0)]


def qboot(image, scripts, iterations, observe=True, ddr=True):
    """Run from the service CPU reset vector through a fixed count of service cycles."""
    injection = 0x1568F8
    # Relocate the DRAM service and CFG2 data. The embedded pointer to LP4C and
    # the direct call to the original logger resolve at these two bases.
    assert image.chunks[12].payload[48:52] == b"LP4C"
    assert image.chunks[13].payload[0x518:0x51C] == b"LP4C"
    assert (
        0x9F21C4F4 + 4 * struct.unpack_from(">I", image.chunks[13].payload, 0x4F4)[0]
    ) & 0xFFFFFFFF == 0xE07B8

    raw = image.runtime()
    rom = bytearray(0x301000)
    rom[: len(raw)] = raw
    svc = bytearray(image.chunks[3].payload)
    put(rom, 0x300000, [(0x300400 >> 4) | 1])
    pages = {
        0: 0,
        0x40: 0x40,
        0xCF: 0x40,
        0xA8: 0x41,
        0xA0: 0x42,
        0xC0: 0x43,
        0x9F: 0x44,
        0xD0: 0x45,
        0xFC: 0x46,
        0x80: 0x47,
        0xF8: 0x48,
        0xC9: 0x49,
        0x84: 0x4A,
        0xE8: 0x4B,
        0x6F: 0x4C,
        0xB7: 0x4D,
    }
    for va, pa in pages.items():
        put(rom, 0x300400 + 4 * va, [(pa << 20) | 0x6E])
    startup = [
        ins(2, 0x32, 0, 0, 0),
        *load(1, 0x30000),
        *load(2, 0x100),
        ins(3, 0x14, 1, 2, 4 << 5, 0),
        *load(1, 1),
        ins(3, 0x14, 1, 0, 4 << 5, 0),
        NOP,
        NOP,
        NOP,
    ]
    init = (
        setval(0xC00B0014, 0x60)
        + setval(0x9F0A01B8, 0x100)
        + setval(0x9F13010C, 0x4000000)
    )
    put(rom, 0, startup + init + jump(0xA0028000))

    # Mock standby FIFO consumption, one zero-length command 33 response,
    # ready flags, a serial port, and timer replies in guest RAM only.
    def cmp1(a):
        return [*load(1, a), ins(2, 0x14, 0, 8, 1, 0)]

    reads = [
        NOP,
        *cmp1(0x9F0A0100),
        0x12800003,
        NOP,
        ins(3, 4, 0, 8, 0),
        *cmp1(0x9F0A01B8),
        0x12800007,
        NOP,
        ins(3, 0, 1, 8, 0),
        ins(2, 1, 1, 1, 1),
        ins(2, 0, 1, 1, 1, 0),
        ins(2, 0, 1, 1, 0x100),
        ins(3, 4, 1, 8, 0),
        RETL,
        ins(3, 0, 8, 8, 0),
    ]

    def force(a, val):
        return [*cmp1(a), 0x12800004, NOP, ins(2, 2, 1, 0, val), ins(3, 4, 1, 8, 0)]

    reads = (
        sum([force(0x9F0A0110 + 20 * i, 0) for i in range(4)], [])
        + force(0x9F130100, 1)
        + reads
    )
    msg = [
        *cmp1(0x9F0A0160),
        0x1280000A,
        NOP,
        ins(3, 0, 1, 8, 0x1FA0),
        ins(2, 1, 1, 1, 255),
        ins(2, 0x14, 0, 1, 0x33),
        0x12800005,
        NOP,
        ins(2, 2, 1, 0, 0x1D),
        ins(3, 4, 1, 8, 0),
        ins(3, 4, 0, 8, 0x1FA0),
    ]
    assert len(msg) + len(reads) < 128
    put(rom, 0x2A0000, msg + reads)
    put(
        svc,
        0xC558 - 0x8000,
        [(1 << 25) | 0x01000000 | (0x2A0000 >> 10), ins(2, 0x38, 0, 1, 0), NOP],
    )
    put(svc, 0xD740 - 0x8000, [ins(3, 4, 0, 17, 0x168)])  # simulated timer tick to zero
    put(
        rom,
        0x2A0240,
        [
            *load(1, 0xA8033972),
            ins(3, 2, 8, 1, 0),
            ins(2, 0, 8, 8, 1),
            RETL,
            ins(3, 6, 8, 1, 0),
        ],
    )
    put(svc, 0x5BC0, [0x03000000 | (0x2A0240 >> 10), ins(2, 0x38, 0, 1, 0x240), NOP])
    elapsed = struct.unpack_from(">6I", svc, 0x5BCC)
    put(
        rom,
        0x2A0200,
        [*elapsed[:2], ins(2, 0, 1, 1, 1), ins(3, 6, 1, 13, 0x172), *elapsed[2:]],
    )
    put(svc, 0x5BCC, jump(0x2A0200))  # time advances at each query
    files = {
        "cfg": (0x441FC000, image.chunks[12].payload),
        "service": (0x42028000, svc),
        "data": (0x41024000, image.chunks[4].payload),
        "ddr": (0x4421C000, image.chunks[13].payload),
    }
    if ddr:
        mock_memory(files, pages)

    def branch(a, b):
        return 0x30800000 | (((b - a) >> 2) & 0x3FFFFF)

    assert 1 <= iterations <= 4095 and all(0 <= n < iterations for n in scripts)
    # A guest-only counter at the service loop's back edge. Use a fresh register window.
    entry = 0xA0038000
    assert struct.unpack_from(">I", svc, 0x15E0)[0] == branch(0xA00295E0, 0xA00295C0)
    put(svc, 0x15E0, [branch(0xA00295E0, entry)])
    code = bytearray(0x7000)
    inst = [
        ins(2, 0x3C, 14, 14, (-96) & 8191),
        *load(16, entry + 0x2000),
        ins(3, 0, 17, 16, 0),
        ins(2, 0, 17, 17, 1),
        ins(3, 4, 17, 16, 0),
        ins(2, 0x14, 0, 17, iterations),
        0x02800004,
        ins(2, 0x3D, 0, 0, 0),
        branch(entry + 36, 0xA00295C0),
        NOP,
        SPIN,
        NOP,
    ]
    assert len(inst) == 13
    # Record the pixel mode at each completed loop, before changing input for the next one.
    journal = [
        *load(18, 0xCF01F490),
        ins(3, 0, 19, 18, 0),
        ins(2, 0x25, 20, 17, 2),
        ins(2, 0, 20, 20, 16, 0),
        ins(3, 4, 19, 20, 0),
    ]
    if scripts:
        saved = inst
        inst = inst[:4]
        for n, writes in scripts.items():
            body = []
            for a, b in writes:
                ix = 0
                while ix < len(b):
                    p = a + ix
                    size = next(s for s in (4, 2, 1) if p % s == 0 and s + ix <= len(b))
                    v = int.from_bytes(b[ix : ix + size], "big")
                    body.extend(
                        [
                            *load(18, p),
                            *load(19, v),
                            ins(3, {4: 4, 2: 6, 1: 5}[size], 19, 18, 0),
                        ]
                    )
                    ix += size
            inst += [ins(2, 0x14, 0, 17, n), 0x12800000 | (2 + len(body)), NOP, *body]
        # Load a receiver report after the firmware has sampled the virtual inputs.
        hook = entry + 0x100
        call = struct.unpack_from(">I", rom, injection)[0]
        assert call >> 30 == 1
        original = (injection + (call << 2)) & 0xFFFFFFFF
        put(rom, injection, [0x40000000 | (((hook - injection) >> 2) & 0x3FFFFFFF)])
        inst.extend([ins(2, 0x3D, 0, 0, 0), *jump(original)])
        assert len(inst) * 4 <= 0x1800
        put(code, 0x100, inst)
        inst = saved
    # Place the journal at the same address for every cycle and repair the back branch.
    inst[6:6] = journal
    inst[-4] = branch(entry + 4 * (len(inst) - 4), 0xA00295C0)
    # Optional call-site observer. Save the input and destination sizes within a local window.
    if observe:
        probe = 0x2A0300
        src, tar = 0x140434, 0xFFFB4
        assert struct.unpack_from(">I", rom, src)[0] == (
            0x40000000 | (((tar - src) >> 2) & 0x3FFFFFFF)
        )
        put(rom, src, [0x40000000 | (((probe - src) >> 2) & 0x3FFFFFFF)])
        readlog = [
            ins(2, 0x3C, 14, 14, (-96) & 8191),
            *load(16, 0xA003E000),
            ins(3, 0, 17, 16, 0),
            ins(2, 0, 18, 17, 1),
            ins(3, 4, 18, 16, 0),
            ins(2, 1, 17, 17, 255),
            ins(2, 0x25, 17, 17, 4),
            ins(2, 0, 16, 16, 17, 0),
            *load(18, 0xA003A000),
            ins(3, 0, 19, 18, 0),
            ins(3, 4, 19, 16, 4),
            ins(3, 4, 24, 16, 8),
        ]
        for idx, (r, off) in enumerate([(26, 12), (26, 14), (27, 4), (27, 12)]):
            readlog.extend([ins(3, 2, 19, r, off), ins(3, 6, 19, 16, 12 + 2 * idx)])
        readlog.extend(
            [ins(2, 0x3D, 0, 0, 0), branch(probe + 4 * (len(readlog) + 1), tar), NOP]
        )
        put(rom, probe, readlog)
    halt = entry + len(inst) * 4 - 8
    put(code, 0, inst)
    files["counter"] = 0x42038000, code
    if not ddr:
        halt = 0x9F21C424
    # Temporary data stays in the test directory. QEMU has no disk or network.
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "cpu-test.rom").write_bytes(rom)
        args = [
            shutil.which("qemu-system-sparc"),
            "-M",
            "leon3_generic",
            "-cpu",
            "LEON2,nwindows=16",
            "-m",
            "224M",
            "-nodefaults",
            "-display",
            "none",
            "-nic",
            "none",
            "-serial",
            "none",
            "-qmp",
            "stdio",
            "-bios",
            "cpu-test.rom",
            "-S",
            "-d",
            "in_asm,int",
            "-D",
            "trace.txt",
            "-no-reboot",
        ]
        for fn, (addr, data) in files.items():
            (path / f"{fn}.raw").write_bytes(data)
            args += ["-device", f"loader,file={fn}.raw,addr={hex(addr)},force-raw=on"]
        state = ""
        with subprocess.Popen(
            args,
            cwd=path,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            limit = threading.Timer(25, proc.kill)
            limit.start()
            try:
                assert "QMP" in proc.stdout.readline()
                q.qmp(proc, "qmp_capabilities")
                q.qmp(proc, "cont")
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline and proc.poll() is None:
                    info = q.qmp(
                        proc,
                        "human-monitor-command",
                        **{"command-line": "info registers"},
                    )
                    if f"pc: {halt:08x}" in info or f"pc: {halt + 4:08x}" in info:
                        break
                    time.sleep(0.045)
                if proc.poll() is not None:
                    raise RuntimeError("Exited " + proc.stderr.read()[:512])
                q.qmp(proc, "stop")
                state = q.qmp(
                    proc, "human-monitor-command", **{"command-line": "info registers"}
                )
                snapshot = {}
                for pa, sz in [
                    (0x4203E000, 4100),
                    (0x4203A000, (iterations + 1) * 4),
                    (0x40000000, 0x50000),
                    (0x41000000, 0x50000),
                    (0x43000000, 0x200000),
                    (0x44000000, 0x240000),
                ]:
                    name = f"ram-{pa:x}.raw"
                    q.qmp(proc, "pmemsave", val=pa, size=sz, filename=name)
                    snapshot[pa] = (path / name).read_bytes()
                    assert len(snapshot[pa]) == sz
                q.qmp(proc, "quit")
                assert proc.wait(timeout=3) == 0
            finally:
                limit.cancel()
                if proc.poll() is None:
                    proc.kill()
        trace = (path / "trace.txt").read_text()
    return trace, state, snapshot


def rxcase(
    phase=5,
    hw=5,
    src=(1920, 1080),
    dst=(3840, 1080),
    freq=(6365, 4800),
    tot=(2080, 1326),
    clear=False,
    control=None,
):
    ch, port, rx = 0xA8036A20, 0xA8036D14, 0xA8036C06

    def ints(*v):
        return struct.pack(">" + str(len(v)) + "H", *v)

    def word(v):
        return struct.pack(">I", v)

    w = [(ch, b"\0" * 116), (port, b"\0" * 32), (rx, b"\0" * 18)] if clear else []
    w += [
        (0xA80354AA, b"\0"),
        (ch, word(0x80500000)),
        (ch + 6, ints(*freq)),
        (ch + 0x12, ints(*src, *src)),
        (ch + 0x4A, ints(dst[0], dst[0], 96, 96, dst[1], dst[1], 10, 10)),
        (ch + 0x70, word(1 << 24)),
        (port + 2, b"\x04"),
        (port + 9, b"\x05\x51"),
        (port + 0x16, ints(*src, *tot)),
        (rx, ints(phase << 12, 0, 0, *tot, *src, 0, 0)),
    ]
    if hw == 5:
        w.extend([(0xCF006810, word(10)), (0xCF006B04, word(0x18))])
    if control is not None:
        w.append((0xCF01F490, word(control)))
    return w


def native(**kw):
    return rxcase(
        src=(3840, 2160), dst=(3840, 2160), freq=(5400, 2400), tot=(4000, 2250), **kw
    )


def standard(**kw):
    return rxcase(
        src=(1920, 1080), dst=(3840, 2160), freq=(675, 600), tot=(2200, 1125), **kw
    )


def change(f, flag=None, **kw):
    writes = f(**kw)
    if flag is not None:
        writes.append((0xA8036D14, bytes([flag])))
    return writes


def summary(raw):
    cycles = struct.unpack_from(">I", raw)[0]
    assert len(raw) == 4 * (cycles + 1)
    words = [x[0] for x in struct.iter_unpack(">I", raw)][1:]
    return [(i + 1, x) for i, x in enumerate(words) if not i or x != words[i - 1]]


def compare(
    original,
    changed,
    title,
    scripts,
    transitions,
    baseline,
    expected_calls,
    cycles=1000,
    observe=True,
    ddr=True,
):
    captures = [qboot(im, scripts, cycles, observe, ddr) for im in (original, changed)]
    (log1, regs1, before), (log2, regs2, after) = captures
    assert regs1 == regs2, "CPU state differs"
    assert all(
        "Fault" not in t and "Illegal" not in t and "0x9f21c4dc:" in t
        for t in (log1, log2)
    )
    if not ddr:
        assert (
            log1 == log2
            and "0x9f21c424:" in log1
            and "0x0010f218:" not in log1
            and before == after
        )
        assert before[0x4203A000][:4] == bytes(4)
        print("PASS. Both DDR timeout controls reached the same wait loop.")
        return
    assert all("0x0010f218:" in t and "0xa00295e0:" in t for t in (log1, log2))
    if not scripts:
        assert log1 == log2
    for snap, expected in [(before, baseline), (after, transitions)]:
        journal = snap[0x4203A000]
        assert int.from_bytes(journal[:4], "big") == cycles
        assert summary(journal) == expected, (title, summary(journal), expected)
        assert snap[0x40000000][0x1F490:0x1F494] == journal[-4:]
        if observe:
            info = snap[0x4203E000]
            assert int.from_bytes(info[:4], "big") == len(expected_calls)
            assert [
                struct.unpack_from(">IIHHHH", info, 4 + 16 * i)
                for i in range(len(expected_calls))
            ] == expected_calls
    for pa, v in before.items():
        w = after[pa]
        if pa == 0x4203A000:
            continue
        if pa == 0x40000000:
            assert v[:0x1F490] == w[:0x1F490] and v[0x1F494:] == w[0x1F494:]
        else:
            assert v == w, ("Unexpected state difference", hex(pa))
    print(
        "PASS.",
        title,
        "| cycles",
        cycles,
        "| control transitions",
        transitions,
        "| trace observer",
        observe,
    )
    return after[0x4203A000]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument(
        "--candidate",
        type=Path,
        help="verify this MCM103 build or rebuild in memory",
    )
    parser.add_argument("--osd", action="store_true", help="test the manual switch")
    args = parser.parse_args()
    stock = args.stock.read_bytes()
    build = osd.make if args.osd else bf.build
    candidate = args.candidate.read_bytes() if args.candidate else build(stock)
    if args.osd:
        osd.verify(stock, candidate)
    else:
        assert bf.verify(stock, candidate) == bf.MCM103
    assert shutil.which("qemu-system-sparc")
    original, changed = NvtscImage(stock), NvtscImage(candidate)
    print("MCM103 SHA-256", sha256(candidate).hexdigest())

    def case(*args, **kwargs):
        return compare(original, changed, *args, **kwargs)

    zero = [(1, 0)]
    case("timeout", {}, zero, zero, [], ddr=False)
    case("no signal", {}, zero, zero, [])
    boost = (0, 1920, 1080, 3840, 1080)
    full = (0, 3840, 2160, 3840, 2160)
    low = (0, 1920, 1080, 3840, 2160)
    steps = [
        (100, rxcase, boost),
        (200, native, full),
        (300, rxcase, boost),
        (400, standard, low),
        (500, rxcase, boost),
        (600, native, full),
    ]

    def schedule(flag):
        return {n: change(fn, flag if n > 100 else None) for n, fn, _ in steps}

    observed = []
    # No joystick input. The manual switch must never turn itself on.
    expected = zero if args.osd else zero + [
        (n + 1, 2 if dims == boost else 0) for n, _, dims in steps
    ]
    for watch in [False, True]:
        observed.append(
            case(
                "fresh receiver reports",
                schedule(0),
                expected,
                zero,
                [(n, *d) for n, _, d in steps],
                observe=watch,
            )
        )
    assert observed[0] == observed[1]
    for status in (None, 16):
        case(
            f"retained receiver state {status}",
            schedule(status),
            zero if args.osd else zero + [(101, 2)],
            zero,
            [(100, *boost)],
        )
    case(
        "start 4K with copy on",
        {100: native(control=2)},
        zero,
        zero + [(101, 2)],
        [(100, *full)],
    )
    case(
        "Boost with copy on",
        {100: rxcase(control=2)},
        zero + [(101, 2)],
        zero + [(101, 2)],
        [(100, *boost)],
    )
    case(
        "unknown control",
        {100: rxcase(control=6)},
        zero + [(101, 6)],
        zero + [(101, 6)],
        [(100, *boost)],
    )
    print(
        "Comparison only. Simulated hardware, no ISP ROM, flash, optical or recovery test."
    )


if __name__ == "__main__":
    main()
