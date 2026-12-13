"""Read the Windows allocation map and identify the exact scaling image.

Accepts a path on a mounted drive. No raw disk handle, formatting, file
creation, renaming or monitor access. A pass describes only the file layout.
"""
import argparse
import ctypes
from ctypes import wintypes as wt
from hashlib import sha256
import os
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boost_firmware import RELEASES
from build_osd import EXPECTED as OSD_SHA256

FSCTL_GET_RETRIEVAL_POINTERS = 0x90073


def identify(digest):
    """The MCM103 builds have identical lengths and different hashes."""
    if digest == OSD_SHA256:
        return "MCM103 OSD"
    for release in RELEASES:
        if digest == release.candidate:
            return f"{release.name} Automatic"
    raise ValueError("File does not match a known scaling image")


def runs(data, size, cluster_bytes):
    """Decode RETRIEVAL_POINTERS_BUFFER with a requested starting VCN of zero."""
    if len(data) < 16 or size <= 0 or cluster_bytes <= 0:
        raise ValueError("Invalid allocation query")
    count, start = struct.unpack_from("<I4xq", data)
    if start or not count or len(data) < 16 + 16 * count:
        raise ValueError("Incomplete allocation map")
    expected = (size + cluster_bytes - 1) // cluster_bytes
    lengths = []
    end = None
    for i in range(count):
        following, physical = struct.unpack_from("<qq", data, 16 + i*16)
        if following <= start or physical < 0:
            raise ValueError("Missing or invalid clusters")
        if end != physical:
            lengths.append(0)
        lengths[-1] += following - start
        end = physical + following - start
        start = following
    if start != expected:
        raise ValueError("File size and allocated cluster count disagree")
    return lengths


def volume(root):
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    number = ctypes.POINTER(wt.DWORD)
    name = ctypes.create_unicode_buffer(64)
    get = api.GetVolumeInformationW
    get.argtypes = [wt.LPCWSTR, wt.LPWSTR, wt.DWORD, number, number, number, wt.LPWSTR, wt.DWORD]
    get.restype = wt.BOOL
    if not get(root, None, 0, None, None, None, name, len(name)):
        raise ctypes.WinError(ctypes.get_last_error())
    spc, sector, free, total = (wt.DWORD() for _ in range(4))
    info = api.GetDiskFreeSpaceW
    info.argtypes = [wt.LPCWSTR, number, number, number, number]
    info.restype = wt.BOOL
    if not info(root, spc, sector, free, total):
        raise ctypes.WinError(ctypes.get_last_error())
    return name.value, sector.value, spc.value


def allocation(file, size, cluster_bytes):
    import msvcrt
    control = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
    control.argtypes = [wt.HANDLE, wt.DWORD, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.DWORD,
                        ctypes.POINTER(wt.DWORD), wt.LPVOID]
    control.restype = wt.BOOL
    start, returned = ctypes.c_longlong(0), wt.DWORD()
    # At worst a known 3.4 MB image has one extent per 512-byte cluster.
    buffer = ctypes.create_string_buffer(16 + 16 * ((size + 511) // 512))
    handle = msvcrt.get_osfhandle(file.fileno())
    if not control(handle, FSCTL_GET_RETRIEVAL_POINTERS, ctypes.byref(start), 8, buffer,
                   len(buffer), ctypes.byref(returned), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return runs(buffer.raw[:returned.value], size, cluster_bytes)


def inspect(path):
    if sys.platform != "win32":
        raise ValueError("The live file allocation query needs Windows")
    path = path.resolve(strict=True)
    if len(path.drive) != 2 or not path.is_file():
        raise ValueError("Use a regular file on a local drive letter")
    with path.open("rb") as file:
        # Seek on the open handle. Python 3.12 can return WinError 87 for
        # os.fstat on a valid FAT32 file even when ordinary reads succeed.
        size = file.seek(0, os.SEEK_END)
        file.seek(0)
        if not 3_000_000 <= size <= 3_500_000:
            raise ValueError("Unexpected update file size")
        digest = sha256(file.read(size + 1)).hexdigest()
        match = identify(digest)
        filesystem, sector, spc = volume(path.anchor)
        lengths = allocation(file, size, sector * spc)
        file.seek(0)
        if sha256(file.read(size + 1)).hexdigest() != digest:
            raise ValueError("File changed during the check")
    return match, filesystem, sector, spc, lengths, path.parent == Path(path.anchor)


def problems(filesystem, sector, spc, lengths, at_root):
    errors = []
    if filesystem.upper() != "FAT32":
        errors.append("Expected FAT32")
    if sector != 512 or spc not in (1, 2, 4, 8, 16, 32, 64):
        errors.append("Untested sector or cluster size")
    if not at_root:
        errors.append("The file is outside the root directory")
    if len(lengths) != 1:
        errors.append("The file is fragmented")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    try:
        version, *geometry = inspect(parser.parse_args().file)
        fs, sector, spc, lengths, at_root = geometry
        print(f"{version} hash matches. {fs}, {sector} bytes/sector, {spc} sectors/cluster, "
              f"Runs {len(lengths)}. Last run {lengths[-1]} clusters.")
        errors = problems(*geometry)
        if errors:
            raise ValueError(". ".join(errors))
    except (ValueError, OSError) as exc:
        print(f"STOP. {exc}", file=sys.stderr)
        return 1
    print("PASS for the image and layout only. This does not check the file name or monitor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
