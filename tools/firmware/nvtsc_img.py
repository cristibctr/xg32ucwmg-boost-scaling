#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
nvtsc_img.py -- parser / patcher library + CLI for the Novatek "NVTSC_IMG"
USB-stick update container used by the ASUS XG32UCWMG (Novatek NT68575, Leon2M).

Run with:  py -I nvtsc_img.py <cmd> ...

GROUND TRUTH established against the real MCM105 files (this repo):
  * Container magic (16 bytes): 7f 4e 56 54 53 43 5f 49 4d 47 10 ff fe fd 00 00
    Byte 10 gives the chunk count (0x10 in MCM105, 0x0F in MCM103).
      = "\\x7fNVTSC_IMG\\x10\\xff\\xfe\\xfd\\x00\\x00"
  * Bytes 0x10..0x1F are 0xFF filler.
  * First chunk header at offset 0x20. Headers are 0x20 bytes:
        +0x00  u32 BE  flash_addr
        +0x04  u32 BE  size (payload length)
        +0x08  u32 BE  csum   == (sum(payload bytes) & 0xFFFF)   [confirmed all 16 chunks]
        +0x0C  u32 BE  flags  (== 0x04000000 for every chunk in our image)
        +0x10 .. 0x1F  reserved (all zero in our image)
      payload (size bytes) follows immediately; next header follows the payload.
  * The chunk chain ends EXACTLY at end-of-file for the shipping stick image
    (XG32UCWMG.bin, 0x331B80). The "unpacked" V105.bin is the same 16 chunks
    padded with 0xFF to 0x340000.
  * This parser checks per-chunk sums. It cannot verify updater policy or recovery.

LEON2M CODE MAPPING (important -- differs from the single-chunk assumption):
  The extracted Leon2M runtime (outputs/code-trace/MCM105-main-runtime.bin,
  len 0x205580, base-0 so VA == file offset) is NOT one chunk. It is the
  concatenation of two adjacent-in-flash chunks in MCM105:
        chunk @ flash_addr 0x246000  size 0x1F0000   -> runtime VA 0x000000..0x1EFFFF
        chunk @ flash_addr 0x436000  size 0x015580   -> runtime VA 0x1F0000..0x20557F
  So:  flash_addr(VA) = LEON2M_FLASH_BASE + VA,  LEON2M_FLASH_BASE = 0x246000.
  MCM103 has a single 0x1FF720-byte runtime chunk at the same base.
  (The small chunk at flash_addr 0x108000, size 0x1960, is NOT the Leon2M code;
   that earlier assumption was wrong for this image.)
"""
import struct, sys, os

MAGIC = bytes.fromhex("7f4e565453435f494d4710fffefd0000")
MAGIC_103 = bytes.fromhex("7f4e565453435f494d470ffffefd0000")
FIRST_CHUNK_OFF = 0x20
HDR_SIZE = 0x20
LEON2M_FLASH_BASE = 0x246000     # runtime VA 0 maps to this flash address


class Chunk:
    __slots__ = ("index", "hdr_off", "flash_addr", "size", "csum", "flags",
                 "reserved", "payload")

    def __init__(self, index, hdr_off, flash_addr, size, csum, flags, reserved, payload):
        self.index = index
        self.hdr_off = hdr_off
        self.flash_addr = flash_addr
        self.size = size
        self.csum = csum
        self.flags = flags
        self.reserved = reserved      # 16 bytes
        self.payload = payload        # bytes (size long)

    @property
    def payload_off(self):
        return self.hdr_off + HDR_SIZE

    @property
    def computed_csum(self):
        return sum(self.payload) & 0xFFFF

    def header_bytes(self):
        return (struct.pack(">IIII", self.flash_addr, self.size,
                            self.computed_csum, self.flags) + self.reserved)


class NvtscImage:
    def __init__(self, data):
        self.raw = bytearray(data)
        self.chunks = []
        self.trailer = b""           # bytes after the last chunk (0xFF padding in V105)
        self._parse()

    def _parse(self):
        d = self.raw
        if d[:16] not in (MAGIC_103, MAGIC):
            raise ValueError("bad magic: %s" % d[:16].hex(" "))
        off = FIRST_CHUNK_OFF
        idx = 0
        while off + HDR_SIZE <= len(d):
            fa, size, csum, flags = struct.unpack(">IIII", d[off:off + 16])
            if fa == 0xFFFFFFFF or size == 0 or off + HDR_SIZE + size > len(d):
                break
            reserved = bytes(d[off + 16:off + 32])
            payload = bytes(d[off + HDR_SIZE:off + HDR_SIZE + size])
            self.chunks.append(Chunk(idx, off, fa, size, csum, flags, reserved, payload))
            off = off + HDR_SIZE + size
            idx += 1
        self.chain_end = off
        self.trailer = bytes(d[off:])
        if len(self.chunks) != d[10]:
            raise ValueError(f"expected {d[10]} chunks, parsed {len(self.chunks)}")

    def runtime(self):
        """Return the one or two contiguous Leon2M chunks for these releases."""
        lengths = (0x1FF720,) if self.raw[:16] == MAGIC_103 else (0x1F0000, 0x15580)
        addr = LEON2M_FLASH_BASE
        parts = []
        for size in lengths:
            c = self.chunk_for_flash(addr)
            if c is None or c.flash_addr != addr or c.size != size or c.computed_csum != c.csum:
                raise ValueError(f"missing or invalid Leon2M chunk at {addr:#x}")
            parts.append(c.payload)
            addr += size
        return b"".join(parts)

    # ---- integrity ----
    def chunk_errors(self):
        errs = []
        for c in self.chunks:
            if c.csum != c.computed_csum:
                errs.append("chunk %d fa=0x%06x stored csum 0x%04x != computed 0x%04x"
                            % (c.index, c.flash_addr, c.csum, c.computed_csum))
        return errs

    def chain_is_exact(self):
        """True if the chunk chain ends exactly at EOF (shipping stick image)."""
        return self.chain_end == len(self.raw)

    # ---- serialization ----
    def serialize(self):
        out = bytearray(self.raw[:FIRST_CHUNK_OFF])    # magic + 0x10..0x1F filler, preserved
        for c in self.chunks:
            out += c.header_bytes()
            out += c.payload
        out += self.trailer
        return bytes(out)

    def whole_file_sum16(self, data=None):
        if data is None:
            data = self.serialize()
        m = (len(data) // 32) * 32
        return sum(data[:m]) & 0xFFFF

    # ---- VA / flash mapping ----
    def chunk_for_flash(self, flash_addr):
        for c in self.chunks:
            if c.flash_addr <= flash_addr < c.flash_addr + c.size:
                return c
        return None

    def va_to_flash(self, va):
        return LEON2M_FLASH_BASE + va

    def read_va(self, va, n):
        """Read n bytes of Leon2M address space starting at VA (may span chunks)."""
        out = bytearray()
        f = self.va_to_flash(va)
        while n > 0:
            c = self.chunk_for_flash(f)
            if c is None:
                raise ValueError("VA 0x%x (flash 0x%x) not mapped by any chunk" % (va, f))
            o = f - c.flash_addr
            take = min(n, c.size - o)
            out += c.payload[o:o + take]
            f += take
            n -= take
        return bytes(out)

    def write_va(self, va, blob):
        """Write bytes into Leon2M address space at VA (may span chunks). Marks chunk csum dirty via recompute-on-serialize."""
        f = self.va_to_flash(va)
        i = 0
        touched = set()
        while i < len(blob):
            c = self.chunk_for_flash(f)
            if c is None:
                raise ValueError("VA 0x%x (flash 0x%x) not mapped by any chunk" % (va + i, f))
            o = f - c.flash_addr
            take = min(len(blob) - i, c.size - o)
            pb = bytearray(c.payload)
            pb[o:o + take] = blob[i:i + take]
            c.payload = bytes(pb)
            touched.add(c.index)
            f += take
            i += take
        return touched      # header_bytes() recomputes csum automatically on serialize

    # ---- reporting ----
    def print_map(self, runtime=None):
        print("NVTSC_IMG  file_len=0x%x  chunks=%d  chain_end=0x%x  exact=%s"
              % (len(self.raw), len(self.chunks), self.chain_end, self.chain_is_exact()))
        print(" idx  hdr_off   flash_addr    size      stored     computed  flags")
        for c in self.chunks:
            ok = "OK" if c.csum == c.computed_csum else "**DIFF**"
            tag = ""
            if c.flash_addr == LEON2M_FLASH_BASE:
                tag = f"  <- Leon2M (VA 0..0x{c.size - 1:X})"
            elif c.flash_addr == 0x436000:
                tag = "  <- Leon2M hi (VA 0x1F0000..)"
            elif c.flash_addr == 0x0:
                tag = "  <- 8051 STBC"
            print("  %2d  0x%06x  0x%08x  0x%07x  0x%04x %s  0x%04x    0x%08x%s"
                  % (c.index, c.hdr_off, c.flash_addr, c.size, c.csum, ok,
                     c.computed_csum, c.flags, tag))
        if runtime is not None:
            joined = self.runtime()
            print("  Leon2M len=0x%x == runtime len=0x%x : %s"
                  % (len(joined), len(runtime), joined == runtime))


def load(path):
    return NvtscImage(open(path, "rb").read())


# ----------------------------- CLI -----------------------------
def _cmd_map(args):
    img = load(args[0])
    rt = open(args[1], "rb").read() if len(args) > 1 else None
    img.print_map(rt)
    errs = img.chunk_errors()
    print("chunk csum errors:", errs if errs else "none")


def _cmd_verify(args):
    """Round-trip identity: parse -> serialize -> must equal input byte-for-byte."""
    path = args[0]
    orig = open(path, "rb").read()
    img = NvtscImage(orig)
    re = img.serialize()
    identical = (re == orig)
    errs = img.chunk_errors()
    wfs = img.whole_file_sum16(orig)
    print("file               : %s" % path)
    print("len                : 0x%x" % len(orig))
    print("chunks             : %d" % len(img.chunks))
    print("chain exact (==EOF): %s  (chain_end=0x%x, trailer=%d bytes)"
          % (img.chain_is_exact(), img.chain_end, len(img.trailer)))
    print("per-chunk csum     : %s" % ("ALL OK" if not errs else errs))
    print("whole-file sum16   : 0x%04x (over floor(len/32)*32)" % wfs)
    print("ROUND-TRIP IDENTITY: %s" % ("PASS" if identical else "FAIL"))
    if not identical:
        for i in range(min(len(orig), len(re))):
            if orig[i] != re[i]:
                print("  first diff @0x%x: orig 0x%02x re 0x%02x" % (i, orig[i], re[i]))
                break
    return 0 if (identical and not errs) else 1


def _cmd_readva(args):
    img = load(args[0])
    va = int(args[1], 0); n = int(args[2], 0) if len(args) > 2 else 32
    print("VA 0x%06x (flash 0x%x):" % (va, img.va_to_flash(va)), img.read_va(va, n).hex(" "))


def _cmd_extract_runtime(args):
    """Write the Leon2M main runtime (base 0, VA == file offset) -- the image analysed with capstone/Ghidra."""
    img = load(args[0])
    data = img.runtime()
    open(args[1], "wb").write(data)
    print("wrote %s (0x%x bytes)" % (args[1], len(data)))


def _cmd_flash_image(args):
    """Lay every chunk at its flash address in a 0xFF-filled image (flash-layout view; Ghidra prep reads
    the Leon2M shared-service runtime from flash 0x206000 of this file)."""
    img = load(args[0])
    end = max(c.flash_addr + c.size for c in img.chunks)
    out = bytearray(b"\xff" * end)
    for c in img.chunks:
        out[c.flash_addr:c.flash_addr + c.size] = c.payload
    open(args[1], "wb").write(out)
    print("wrote %s (0x%x bytes)" % (args[1], len(out)))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        print("commands: map <container> [runtime] | verify <container> | readva <container> <va> [n]"
              " | extract-runtime <container> <out.bin> | flash-image <container> <out.bin>")
        return 2
    cmd = argv[1]
    rest = argv[2:]
    if cmd == "map":
        return _cmd_map(rest)
    if cmd == "verify":
        return _cmd_verify(rest)
    if cmd == "readva":
        return _cmd_readva(rest)
    if cmd == "extract-runtime":
        return _cmd_extract_runtime(rest)
    if cmd == "flash-image":
        return _cmd_flash_image(rest)
    print("unknown command:", cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv) or 0)
