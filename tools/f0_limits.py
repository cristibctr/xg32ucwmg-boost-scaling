"""Separate observations from the paired-write hypothesis in the F0 captures."""
import re
from statistics import mean

from audit_boost import BIT, CHANGE, SAMPLE, TRAIN, comparison, read, values

SWEEP = "===== soft sweep 2026-12-07 00:52:56 "
DATE = "2026-12-07 00:58:50"
SETTINGS = ("20=80", "20=82", "20=80,F0=01", "20=82,F0=01")
PAIRS = (0xF2, 0xF4, 0xF6, 0xF8, 0xFA)


def closest(measured, reference, cfg, pairs=TRAIN):
    """Minimize the largest mismatch across the same pattern and orientation."""
    def error(code):
        return max(abs(measured[cfg, p, o] - reference[code, p, o])
                   for p in pairs for o in "vh") / 1e6
    return min((error(code), code) for code in range(256))


def staged(run):
    """Infer order only. Assume each delayed low byte commits with its neighbour.

    Use the end snapshot to select the candidates. Reproducing those same final
    values is a consistency check, not independent evidence for a latch.
    """
    header = re.search(r"^block 0xCF01F400 regs D0\.\.FF: (.+)$", run, re.M)
    snapshot = bytes.fromhex(header[1])
    if len(snapshot) != 48:
        raise ValueError("Missing initial bytes")
    live = dict(enumerate(snapshot, 0xD0))
    diffs = {int(r, 16): int(v, 16) for r, _, v in CHANGE.findall(run)}
    if not set(PAIRS).issubset(diffs):
        raise ValueError("Missing final pair values")
    pending, commits, at_f0 = {}, {}, {}
    trials = BIT.findall(run)
    if len(trials) != 48 * 8:
        raise ValueError("Incomplete sweep")
    for n, (r, bit, old, new, held) in enumerate(trials, 1):
        reg = int(r, 16)
        if (reg - 0xD0) * 8 + int(bit) != n - 1 or live[reg] != int(old, 16):
            raise ValueError(f"Unexpected sequence at trial {n}")
        if reg in diffs:
            if held != "not held":
                raise ValueError(f"Unexpected low byte readback at trial {n}")
            pending[reg] = int(new, 16)
        elif held == "held":
            if reg - 1 in pending:
                live[reg - 1] = pending.pop(reg - 1)
                commits[reg - 1] = n
            # The original loop restored each byte that passed its hold check.
            if reg == 0xF0 and new == "01":
                at_f0 = live.copy()
    if pending or not at_f0 or any(live[r] != v for r, v in diffs.items()):
        raise ValueError("Sequence inconsistent with final changes")
    return commits, at_f0, live


def comparison_rounds(log):
    run = log.split("===== cmp " + DATE)[1].split("===== cmp")[0]
    samples = [{}, {}]
    for rnd, o, a, b, cfg, v in SAMPLE.findall(run):
        samples[int(rnd)][cfg, f"{a}/{b}", o] = float(v)
    return samples


def main():
    log = read("cmp_log.txt")
    measured = comparison(log, DATE)
    rounds = comparison_rounds(log)
    reference = values(read("val20_log.txt"))
    print("Closest register 20 from the sweep. Errors in millions of counts.")
    for cfg in SETTINGS:
        err, code = closest(measured, reference, cfg)
        repeat = max(abs(rounds[0][cfg, p, o] - rounds[1][cfg, p, o])
                     for p in TRAIN for o in "vh") / 1e6
        print(f"  {cfg:12s} 20={code:02X} worst error {err:6.3f}  round difference {repeat:.3f}")
    for p in (*TRAIN, "40/216", "0/255"):
        changes = [(r[on, p, "h"] - r[off, p, "h"]) / 1e6 for r in rounds
                   for off, on in zip(SETTINGS[:2], SETTINGS[2:])]
        print(f"  {p:>7} H change with F0=01 {min(changes):7.3f}..{max(changes):7.3f}")

    run = read("b9soft_log.txt").split(SWEEP)[1].split("===== soft sweep")[0]
    commits, before, after = staged(run)
    print("Predicted commits under the paired-write hypothesis:")
    print(" ", " ".join(f"{r:02X}=T{n}" for r, n in commits.items()))
    for r in PAIRS:
        print(f"  {r:02X}: T257 {before[r+1]:02X}{before[r]:02X}  end {after[r+1]:02X}{after[r]:02X}")
    first = re.search(r"^T257 .*?metric=\s*([\d.]+)M", run, re.M)
    later = read("wonly_log.txt").split("01:00:26 baseline")[1].split("===== write-only probe")[0]
    last = re.search(r"^reg 0xF0=00 b0:\s*([\d.]+)M .*?after 0: ([\d.]+)M", later, re.M)
    middle = [r["20=82,F0=01", "120/136", "v"] / 1e6 for r in rounds]
    print(f"  V with F0=01: {first[1]} before, {mean(middle):.1f} later, {last[1]} repeat")
    print(f"  V after restoring F0: {last[2]}")
    # Under the assumed staging order, identical input histories are
    # indistinguishable regardless of the precision of the counter.
    histories = {(before[r], before[r+1], after[r], after[r+1]) for r in PAIRS}
    print(f"  Distinct inferred before/after histories among five pairs: {len(histories)}")


if __name__ == "__main__":
    main()
