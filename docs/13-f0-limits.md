# What the saved tests tell us about F0

**Update on 13 December.** [New live measurements](16-boost-position.md) separate the five
pairs and identify a buffer flag when F0 is enabled with all pairs at zero.
This page covers only the earlier records.

**F0 bit 0 changed the measured response to the sharpness control.**
The early measurements could not identify the five pairs separately.
The [OSD firmware](20-osd-toggle.md) leaves these fields alone.
No case opening, register access or firmware update was used for this analysis.

## Does F0 select an existing sharpness setting?

Compare the [two rounds on 7 December](../data/logs/cmp_log.txt) with the
[earlier sweep of all 256 values of register 20](../data/logs/val20_log.txt).
Use the six readings common to both tests. These are vertical and horizontal lines at
120/136, 100/156 and 60/196. For each value in the sweep, find the largest absolute
difference from the six comparison means. Select the value with the smallest such error.

| Comparison | Closest 20 in sweep | Largest error, millions | Largest difference between rounds, millions |
|---|---:|---:|---:|
| 20=80 F0=00 | D0 | 0.437 | 0.640 |
| 20=82 F0=00 | C2 | 1.218 | 0.748 |
| 20=80 F0=01 | C4 | 11.425 | 0.361 |
| 20=82 F0=01 | C4 | 10.187 | 0.444 |

With F0 enabled, **every** sharpness value missed at least one reading by more than
10 million counts. This also holds for each round separately. Between runs other registers
could change. The two rows with F0 disabled give controls for that uncertainty.
The sweep lacks a simultaneous snapshot of F0 and its neighbours.

The same comparison also included 40/216. Enabling F0 reduced the horizontal-line count
by 13.24 to 14.71 million in all four comparisons (two rounds, two settings of 20).
An isolated horizontal filter that preserves a constant row would leave these lines unchanged
if the rest of the system stayed fixed. The result argues against that simple model.
It does not tell us whether the pixels, the counter path or both changed.

## Why the five pairs cannot be separated

Assume a write to the upper byte commits a pending low byte. The [00:52:56 sweep](../data/logs/b9soft_log.txt)
then predicts this order. The trial numbers are from the log. The commit times are inferred.

| Event | Trials |
|---|---|
| D0, D3, D5, D7, DA change | 9, 33, 49, 65, 89 |
| F0 bit 0 measured and restored | 257 |
| F2, F4, F6, F8, FA change | 281, 297, 313, 329, 345 |

Under this assumption the D bytes had already changed by trial 257. This narrows the
later change to a smaller set of candidates than the [initial audit](12-f0-and-access.md).
The end dump verifies the final bytes only. No dump verifies the exact state at trial 257.

At 120/136 and 20=82 with F0 enabled, V was 199.4 million before the five changes.
It was 191.4 and 191.2 million in the comparison and 191.3 million in the
[next probe](../data/logs/wonly_log.txt). That probe gave 183.9 million after restoring F0.
The extra measurements repeat the second condition. They do not vary one pair at a time.

For example, a device that reacts only to F2 and a device that reacts only to FA could
give exactly the same observations. Both bytes went from 00 to 80. The same applies to
F4, F6 and F8. Even perfect counter accuracy would leave those explanations tied.
The logs do not establish that F0 enables the pairs or that any pair contains filter weights.

## Independent firmware check

[trace_offsets.py](../tools/firmware/trace_offsets.py) follows SPARC control flow backwards
from direct calls to three scaler writers and four readers. It includes branch delay slots
and the change of register window on RESTORE. It checks for multi-byte operations that
start below F0 and extend into the range.

| Stock image | Read calls | Write calls |
|---|---:|---:|
| XG32UCWMG 103 and 105, each | 206 | 380 |
| PG32UCDP 106 | 207 | 406 |
| XG27UCGR 102 | 95 | 184 |
| MPG 321URX 012 and 016, each | 112 | 261 |
| MPG 321URX 020 and 021, each | 112 | 262 |
| Total | 1,162 | 2,396 |

Across these calls the only starts at D0 or higher were D0 and D1 for writes and DC and DE
for reads. No traced argument remained unknown. One word call in each XG32 and PG32 image
can take either 62 or 6F. For example, in MCM105 the branch at 100BCC supplies 62 in its slot
to the call at 100AF8. Sequential execution supplies 6F. The earlier short scan saw only 6F.

This result covers direct calls and the incoming paths the scanner can follow. Other processors,
indirect control flow, raw memory accesses and other helpers remain possible.
The [MSI release list](https://github.com/Cainam-git/MPG321URX-FW-DECOMP/blob/master/firmware/README.md)
identifies the four comparison images. Their bank table differs from the XG32 table.
The [older NT68667 manual, page 66](https://cdn.promelec.ru/upload/datasheet/4/1/NT68667.pdf#page=66)
describes interpolation at 064 on a different chip. It supplies no basis to assign a function to F0 here.

## What would settle it?

A register description for this scaler or a firmware function that programs the fields
for a known purpose could resolve the question without opening the monitor.
A test on a monitor would need independent pair changes with F0 enabled, a full state
check and photographs of the same isolated line. A new baseline photo alone cannot identify
the fields. The [access review](12-f0-and-access.md) found no verified external route to them.

Run from the repository root with Python 3. Use unmodified firmware files.

```powershell
python tools/f0_limits.py
python tools/firmware/trace_offsets.py path/to/XG32UCWMG.bin path/to/MSI_MPG321URX_V021_7F69.bin
python -m unittest discover -s tests -v
```
