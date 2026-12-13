"""Compare a two-part position model to recorded 480 Hz edge measurements.

Offline only. The model describes the left half seen by the counter. It does
not predict the value of an output pixel or name the hardware filter.
"""
from collections import defaultdict
import csv
from dataclasses import dataclass
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parents[1] / "data/logs/boost_20261213.csv"
WIDTH = 1920  # Output columns covered by the counter in Boost.


@dataclass(frozen=True)
class Mapping:
    f2: int
    f4: int = 0
    f6: int = 0
    f8: int = 0
    fa: int = 0

    @staticmethod
    def distance(n, step, curve):
        return n * step / 2**16 + n**2 * curve / 2**24

    def source(self, output):
        if not 0 <= output <= WIDTH:
            raise ValueError("Outside measured half")
        first = min(output, 8 * self.fa) if self.fa else output
        return (self.distance(first, self.f2, self.f4)
                + self.distance(output - first, self.f6, self.f8))

    def fraction(self, edge):
        """Fraction before a vertical edge. A zero second step can give a jump."""
        lo, hi = 0, WIDTH
        for _ in range(32):
            mid = (lo + hi) / 2
            if self.source(mid) < edge:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / (2 * WIDTH)


def trials():
    groups = defaultdict(list)
    with DATA.open(newline="") as src:
        for row in csv.DictReader(src):
            if row["reg8E"] != "0C":
                raise ValueError("Unexpected buffer status")
            groups[row["run"], int(row["trial"])].append(row)
    return groups


def count(row):
    return median(int(row[f"sum40_{i}"]) for i in range(1, 5))


def predictions(rows):
    for key, group in rows.items():
        edges = [r for r in group if r["pattern"].startswith("l")]
        if not edges:
            continue
        full = next(count(r) for r in group if r["pattern"] == "g" and r["a"] == "128")
        r = edges[0]
        model = (Mapping(*(int(r[k], 16) for k in ("F2", "F4", "F6", "F8", "FA")))
                 if r["F0"] == "01" else Mapping(0x8000))
        for row in edges:
            n = int(row["pattern"][1:])
            yield key, model.source(WIDTH), n, model.fraction(n), count(row) / full


def main():
    rows = trials()
    print("run    trial  model span   edge    predicted   measured")
    errors = []
    for (run, trial), span, n, expected, actual in predictions(rows):
        print(f"{run} {trial:5d} {span:11.3f} {n:6d} {expected:11.2%} {actual:10.2%}")
        errors.append(abs(actual - expected))
    print(f"{len(errors)} edges. Median absolute error {100 * median(errors):.2f}"
          f" percentage points. Maximum {100 * max(errors):.2f}.")
    print("Black / white, millions of counts")
    for (run, trial), group in rows.items():
        signals = {r["pattern"]: count(r) for r in group
                   if (r["a"], r["b"]) == ("0", "255")}
        if {"v", "h", "i8", "j8"} <= signals.keys():
            print(run, trial, *(f"{p}={signals[p]/1e6:.3f}" for p in ("v", "h", "i8", "j8")))


if __name__ == "__main__":
    main()
