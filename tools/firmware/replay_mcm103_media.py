"""Run MCM103 FAT32 enumeration and checksum tests in memory.

Use the stock 8051 firmware with synthetic sectors. Validate the returned name,
file size and loaded bytes. Supply the same data to the stock LEON2 check via
simulated mailbox replies. No raw device, real USB drive, monitor or ISP code.
"""

import re
import subprocess
import tempfile
from zipfile import ZipFile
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
from boost_firmware import CHECK
from replay_standby import EMU

if not __debug__:
    raise RuntimeError("Run with assertions enabled.")


def require(condition, text):
    if not condition:
        raise ValueError(text)


def preflight(file, titles, short=False, port=0, known=None):
    """Feed the stock name and sum routines with emulated USB replies."""
    program = original.runtime()
    if known is None:
        known = file
    from unicorn import (
        Uc,
        UC_ARCH_SPARC,
        UC_MODE_SPARC32,
        UC_MODE_BIG_ENDIAN,
        UC_HOOK_CODE,
        UC_HOOK_MEM_READ,
        UC_HOOK_MEM_WRITE,
        sparc_const as reg,
    )

    start = 0x14A128
    command = 0xCF03C660
    end, stack = 0x300000, 0xA80FF000
    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, end)
    cpu.mem_write(0, program)
    cpu.mem_map(0xA8000000, 0x100000)
    cpu.mem_map(0xCF03C000, 0x1000)
    cpu.mem_write(0xA8024000, original.chunks[4].payload)
    cpu.reg_write(reg.UC_SPARC_REG_O0, 0xA8024000)
    cpu.mem_map(0xA0028000, 0x10000)
    cpu.mem_write(0xA002DBC0, bytes.fromhex("81c3e00801000000"))
    cpu.mem_write(0xA8036305, bytes([port]))
    state = 0xCF03C640 + port * 8
    cpu.mem_write(state, struct.pack(">I", 0x96))
    choice, requested = [], []

    def status(uc, kind, address, size, value, _):
        request = uc.mem_read(state + 7, 1)[0]
        if request == 0:
            return
        requested.append(request)
        require(len(requested) < 20, "endless loop")
        if request == 0x47:
            result = 0x96 if len(choice) < len(titles) else 0x9B
            if result == 0x96:
                choice.append(titles[len(choice)].encode().ljust(48, b"\0"))
        else:
            require(request == 0x46, "unknown request")
            result = 0x9C if short else 0x97
        uc.mem_write(state, struct.pack(">II", result, 0))

    cpu.hook_add(UC_HOOK_MEM_READ, status, begin=state + 4, end=state + 7)
    cpu.reg_write(reg.UC_SPARC_REG_SP, stack)
    cpu.reg_write(reg.UC_SPARC_REG_O7, end - 8)

    # The scaler sees reversed bytes in each word from the transfer buffer.
    # Run both the 32-byte sum loop and the separate CHK lookup in firmware.
    require(len(file) % 32 == 0, "Unaligned file length")
    staged = bytearray(len(file))
    for i in range(4):
        staged[i::4] = file[3 - i :: 4]
    staged = bytes(staged)
    log, events, lookups = [], [], []
    sequential = 0

    def read_block(uc, pc, size, _):
        nonlocal sequential
        dst = uc.reg_read(reg.UC_SPARC_REG_O0)
        block = uc.reg_read(reg.UC_SPARC_REG_O1)
        require(
            uc.reg_read(reg.UC_SPARC_REG_O2) == 1
            and uc.reg_read(reg.UC_SPARC_REG_O3) == 0,
            "Unexpected read parameters",
        )
        offset = 32 * block
        require(offset <= len(staged) - 32, "Read beyond the simulated file")
        if sequential < len(staged):
            require(offset == sequential, "Skipped or repeated data block")
            sequential += 32
        else:
            lookups.append(offset)
        uc.mem_write(dst, staged[offset : offset + 32])

    def show(uc, pc, size, _):
        text = bytes(uc.mem_read(uc.reg_read(reg.UC_SPARC_REG_O0), 40)).split(b"\0")[0]
        log.append((text.decode("ascii").strip(), uc.reg_read(reg.UC_SPARC_REG_O1)))

    def signal(uc, kind, address, size, value, _):
        events.append(value)

    def reply(uc, kind, address, size, value, _):
        request = uc.mem_read(command + 3, 1)[0]
        if request == 0:
            return
        if 0x52 <= request <= 0x59:
            offset = (request - 0x52) * 6
            uc.mem_write(
                command + 8, struct.pack(">6I", *choice[-1][offset : offset + 6])
            )
            uc.mem_write(command, b"\0" * 4)
            return
        require(request in (0x5A, 0x5B), "Unexpected USB request")
        # Host returns the file size and the base of the staged data.
        result = len(file) if request == 0x5A else 0
        for i in range(4):
            uc.mem_write(
                command + 12 + i * 4, struct.pack(">I", result >> (8 * i) & 255)
            )
        uc.mem_write(command, b"\0" * 4)

    cpu.hook_add(UC_HOOK_MEM_WRITE, signal, begin=command, end=command + 3)
    cpu.hook_add(UC_HOOK_MEM_READ, reply, begin=command, end=command + 3)
    # Replace only the emulator's transfer, logging, bus setup and wait helpers.
    # Input bytes and both comparison routines stay intact.
    for address, callback in [
        (0x111D24, read_block),
        (0xE07B8, show),
        (0x1124F4, None),
        (0xDF990, None),
    ]:
        cpu.mem_write(address, bytes.fromhex("81c3e00801000000"))  # retl, nop
        if callback:
            cpu.hook_add(UC_HOOK_CODE, callback, begin=address, end=address)
    cpu.emu_start(start, end, timeout=30_000_000)
    require(
        cpu.reg_read(reg.UC_SPARC_REG_SP) == stack, "Checksum function did not return"
    )
    if not sequential:
        return (requested, events, log, 0, cpu.reg_read(reg.UC_SPARC_REG_O0))
    require(events[-2:] == [0x5A, 0x5B] and sequential == len(file), "partial")
    image = NvtscImage(known)
    expected = [c.hdr_off for c in image.chunks[:5]]
    expected.append(image.chunks[5].payload_off + (CHECK & ~31))
    require(lookups == expected, "Unexpected path to CHK")
    log = log[-4:]
    require(
        len(log) == 4
        and [m for m, n in log[1:3]] == ["checksum = %x", "checkcountbyIMG = %x"],
        "Unexpected diagnostics",
    )
    actual, saved = log[1][1], log[2][1]
    require(actual == sum(file) & 65535, "Firmware sum disagrees with host")
    require(
        saved == int.from_bytes(image.read_va(CHECK, 2), "little"), "Wrong CHK value"
    )
    return requested, events, actual, saved, cpu.reg_read(reg.UC_SPARC_REG_O0)


def disk(source=None, name="XG32UCWMG.bin", spc=8, first=7, loc=0, last=0, vol=None):
    source = source or candidate_path
    args = [
        str(sim / "preflight.exe"),
        str(sim / "usb.raw"),
        str(source),
        str(spc),
        str(first),
        str(loc),
        str(last),
        name,
    ]
    if vol:
        args.extend(map(str, vol))
    p = subprocess.run(args, capture_output=True, text=True, timeout=10)
    if p.returncode:
        raise ValueError(
            f"{args[3:]}, {p.returncode}: {p.stdout[-140:]} {p.stderr[-140:]}"
        )
    s = p.stdout
    read_name = re.search("status 96 name (.*)\n", s).group(1)
    assert read_name == name, (read_name, name)
    actual = (
        bytes.fromhex(re.search("\\n([a-f0-9]{84})\\n", s).group(1))
        .split(b"\0")[0]
        .decode("ascii")
    )
    assert "status 97" in s and actual == name, actual
    nfull = int(re.search("equal through ([0-9]+)", s).group(1))
    v = int(re.search("sum ([a-f0-9]{4})", s).group(1), 16)
    n = int(re.search("5a ([a-f0-9]{8}) 5b 00000000", s).group(1), 16)
    content = source.read_bytes()
    assert n == len(content)
    data = content[:nfull].ljust(n, b"\xff")
    assert sum(data) & 65535 == v
    return data, read_name, n - nfull


def placements(auto):
    for origin, sectors, spc in [
        (32, 240328672, 64),
        (2048, 33554432, 16),
        (2048, 16777216, 8),
        (32, 240328672, 8),
    ]:
        fat = (sectors - 32 + 130 * spc + 1) // (128 * spc + 2)
        top = (sectors - 32 - fat * 2) // spc + 1
        count = (len(auto) + 512 * spc - 1) // (512 * spc)
        print(
            "virtual FAT32",
            origin,
            sectors,
            spc,
            "fat",
            fat,
            "last",
            top,
            "count",
            count,
        )
        for first in (3, 7, 127, 128, 65534, 65536, top - count - 1):
            for loc in [0, 15, 16]:
                f, t, loss = disk(spc=spc, first=first, loc=loc, vol=(origin, sectors))
                assert (f, t, loss) == (auto, "XG32UCWMG.bin", 0)
        print("21/21 virtual placements matched")


def exercise(stock, auto):
    # The C probe fills unread bytes with FF. Try both FF and 00 for each missing end.
    placements(auto)
    name = "XG32UCWMG.bin"
    for path, filename, port, expected in [
        (candidate_path, name, 0, 2),
        (candidate_path, name, 1, 2),
        (stock, name, 0, 3),
        (candidate_path, name + ".old", 0, 2),
        (candidate_path, "XG32UCWMG.txt", 0, 2),
        (candidate_path, name.lower(), 0, 4),
        (candidate_path, "XG32UCWMG-copy.bin", 0, 4),
    ]:
        file, title, missing = disk(path, filename)
        assert not missing
        commands, _, actual, saved, result = preflight(file, [title], port=port)
        assert result == expected, (filename, actual, saved, result)
        assert commands == ([0x47, 0x47] if result == 4 else [0x47, 0x46])
        sums = f"{actual:04X} vs {saved:04X}" if result != 4 else "skipped"
        print(
            "PASS.",
            "stock" if path == stock else "candidate",
            filename,
            "port",
            port,
            "sum",
            sums,
            "result",
            result,
        )
    assert preflight(auto, ["XG32UCWMG.bin.old", name])[0] == [0x47, 0x46]
    assert preflight(auto, ["README.TXT", name])[0] == [0x47, 0x47, 0x46]
    assert preflight(auto, [name], short=True)[-1] == 3
    print(
        "PASS. First matching name can win. Host error 9C stopped the simulated update."
    )
    for spc in (1, 2, 4, 8, 16, 32, 64):
        clean, _, loss = disk(spc=spc)
        assert not loss and clean == auto
        incomplete, title, missing = disk(spc=spc, last=1)
        assert missing == (len(auto) - 1) % (spc * 512) + 1
        sums = []
        for fill in (0x00, 0xFF):
            f = incomplete[:-missing] + bytes([fill]) * missing
            commands, _, actual, saved, result = preflight(f, [title], known=auto)
            assert result == 3 and actual != saved and commands == [0x47, 0x46]
            sums.append(f"{actual:04X}")
        print(
            "PASS.",
            spc * 512,
            "byte clusters. Missing",
            missing,
            "bytes. Rejected both 00 and FF fills.",
            *sums,
        )
    print(
        "No physical media, programming or recovery test. Return code 2 is the software comparison only."
    )


def stock_return(stock, modified, package, label):
    """Compare both normal, operational updaters with the original ASUS files."""
    global original
    assert (
        sha256(package.read_bytes()).hexdigest()
        == "5e413af3c4b1238f7317db6924b830a923e2ad3264c3cc9f645db24f61af31b0"
    )
    with ZipFile(package) as z:
        assert z.testzip() is None
        (member,) = [
            x for x in z.namelist() if x.endswith("USBFlashDriveUpdate/XG32UCWMG.bin")
        ]
        data = z.read(member)
    assert (
        sha256(data).hexdigest()
        == "7173f87be6504ded275a1c6bcfe906a78c0da4a211351604f1eca48114a4d13f"
    )
    stock105 = sim / "stock105.dat"
    stock105.write_bytes(data)
    for build, program in [("ASUS", stock.read_bytes()), (label, modified)]:
        original = NvtscImage(program)
        assert original.chunks[2].payload == (sim / "usb.raw").read_bytes()
        for path, release, expected in [
            (stock, 103, (0x0E67, 0xD2E7, 3)),
            (stock105, 105, (0xB734, 0xB734, 2)),
        ]:
            f, title, loss = disk(path, spc=64, vol=(32, 240328672))
            assert loss == 0
            for port in (0, 1):
                cmd, _, a, b, res = preflight(f, [title], port=port)
                assert (a, b, res) == expected and cmd == [0x47, 0x46]
                print(
                    f"PASS. {build} 103 code, ASUS {release}, port {port}. Sum {a:04X} vs {b:04X}. Result {res}."
                )
    print(
        "Requires working updater. No physical rollback, boot or emergency restore was attempted."
    )


def main():
    global original, sim, candidate_path
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path)
    p.add_argument("emu8051", type=Path)
    p.add_argument(
        "--candidate",
        type=Path,
        help="verify a prerelease or rebuild from stock",
    )
    p.add_argument("--osd", action="store_true", help="test the manual switch")
    p.add_argument(
        "--asus105",
        type=Path,
        help="include the original MCM105 ZIP as a normal update control",
    )
    args = p.parse_args()
    stock = args.stock.resolve(strict=True)
    data = stock.read_bytes()
    build, label = (osd.make, "OSD") if args.osd else (bf.build, "automatic")
    modified = args.candidate.read_bytes() if args.candidate else build(data)
    if args.osd:
        osd.verify(data, modified)
    else:
        assert bf.verify(data, modified) == bf.MCM103
    print(f"MCM103 {label} build SHA-256", sha256(modified).hexdigest())
    original = NvtscImage(data)
    emu = args.emu8051.resolve(strict=True)
    for name, digest in EMU.items():
        assert (
            sha256((emu / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            == digest
        )
    with tempfile.TemporaryDirectory() as tmp:
        sim = Path(tmp)
        candidate_path = sim / f"{label}.candidate"
        candidate_path.write_bytes(modified)
        (sim / "usb.raw").write_bytes(original.chunks[2].payload)
        subprocess.run(
            [
                "gcc",
                "-O1",
                "-I",
                str(emu),
                "-I",
                str(TOOLS),
                str(HERE / "fat32_probe.c"),
                "core.c",
                "opcodes.c",
                "disasm.c",
                "-o",
                str(sim / "preflight.exe"),
            ],
            cwd=emu,
            check=True,
        )
        exercise(stock, modified)
        if args.osd:
            original = NvtscImage(modified)
            for port in (0, 1):
                result = preflight(modified, ["XG32UCWMG.bin"], port=port)
                assert result[2:] == (0xD150, 0xD150, 2)
                print(f"PASS. OSD checker, OSD file, port {port}. Sum D150. Result 2.")
        if args.asus105:
            stock_return(stock, modified, args.asus105, label)


if __name__ == "__main__":
    main()
