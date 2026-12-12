#!/usr/bin/env python3
"""Group direct calls by selector. Include unresolved selectors in the counts."""
from collections import Counter, defaultdict
import sys

from scan_b9writes import runtime, show, sites


def main():
    wanted = {int(x, 0) for x in sys.argv[1:]} or {9}
    data, delta = runtime()
    counts = Counter()
    groups = defaultdict(list)
    for pc, helper, selector, register, value in sites(data, delta):
        counts[selector] += 1
        if selector in wanted:
            groups[selector, register].append((pc, helper, value))
    print("Direct calls by selector (None means unresolved):", dict(counts))
    for selector in sorted(wanted):
        print(f"\nSelector {selector}")
        for r in sorted(reg for sel, reg in groups if sel == selector and reg is not None):
            entries = []
            for pc, helper, value in groups[selector, r]:
                literal = "" if value is None else f"={value:#x}"
                entries.append(f"{helper}@{pc:x}{literal}")
            print(f"reg 0x{r:02X}: " + ", ".join(entries))
        for pc, helper, _ in groups[selector, None]:
            print(f"unknown register at {pc:#x} {helper}")
            show(data, pc)


if __name__ == "__main__":
    main()
