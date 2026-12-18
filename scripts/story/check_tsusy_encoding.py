"""Can the positive TTT values be unmodified float32 seconds divided by 3600?"""

import argparse
import csv
import io
from pathlib import Path
from typing import Any

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np

from scripts.story.preview_tsusy import verified
from scripts.story.screen_tsusy import RAW, ROOT
from scripts.story.validate_tsusy_sources import MANIFEST, MANIFEST_SHA


def count_roundtrips(values: np.ndarray[Any, Any]) -> tuple[int, int]:
    """Return positive sample size and matches within 1 ns of float32 seconds."""
    if values.dtype != np.float64:
        raise ValueError("expected native float64 values")
    seconds = values[np.isfinite(values) & (values > 0)] * 3600
    restored = seconds.astype(np.float32).astype(np.float64)
    return seconds.size, int(np.count_nonzero(np.abs(seconds - restored) <= 1e-9))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    receipts = verified(ROOT / MANIFEST, MANIFEST_SHA)
    rows: list[tuple[str, int, int]] = []
    for row in csv.DictReader(receipts.decode().splitlines()):
        if row["status"] != "native_research_only":
            continue
        data = verified(RAW / row["grid_file"], row["grid_sha256"])
        with h5py.File(io.BytesIO(data), "r") as f:
            src: Any = f
            rows.append((row["event_id"], *count_roundtrips(src["TTT"][:])))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("event_id", "positive_count", "compatible_float32_seconds"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()
