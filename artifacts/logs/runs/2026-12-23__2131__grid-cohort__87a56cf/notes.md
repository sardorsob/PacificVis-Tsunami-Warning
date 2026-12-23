# Eight local travel-time comparisons

[Method, per-event coverage and reproduction](../../../eda/story/grid-sensitivity-v1/eight-events.md).
All eight retained point sources passed both comparisons. The two clean runs
matched across 65 files, including the 16 local binaries. Checking the inverse
projection against native relief and elapsed times reproduced eligibility,
withheld records, integer values and the unrounded direction and band flags.
These are deterministic comparisons, not a fitted model or estimates of error.
The other 41 animations have no matched native fields in this experiment.

The common-probe check below uses the retained local directory names. Its
means in metrics.json are rounded to four decimal places in minutes.

```python
from pathlib import Path

import numpy as np

weights = np.cos(np.deg2rad(np.repeat(np.arange(-89.5, 90), 360)))
native = Path("data/interim/travel-time-v1")
for folder in sorted(Path("data/interim/scale-v1/eight-v1").glob("us*")):
    event = folder.name
    fine = np.load(native / f"{event}-etopo.npy", mmap_mode="r")[16::30, 16::30].ravel()
    gebco = np.load(native / f"{event}-gebco.npy", mmap_mode="r")[5::10, 5::10].ravel()
    coarse = np.load(folder / f"scale/{event}-etopo6.npy", mmap_mode="r")[5::10, 5::10].ravel()
    common = np.isfinite(fine) & np.isfinite(gebco) & np.isfinite(coarse)
    means = []
    for other in (coarse, gebco):
        gap = abs(other[common] - fine[common]) / 60
        means.append(round(float(np.average(gap, weights=weights[common])), 4))
    print(event, common.sum(), *means)
```
