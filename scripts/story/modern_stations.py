"""Reconcile the 86 NOAA Kamchatka station series locally without publishing measurements."""

import json
import re
import subprocess
import time
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import numpy as np

from scripts.story.modern_catalog import RAW, ROOT

BASE = "https://www.ngdc.noaa.gov/hazard/data/DART/20250729_kamchatka/"
PINS = ROOT / "artifacts/eda/story/modern-v1/stations.jsonl"
FOLDER = RAW / "kamchatka"


def audit(path: Path) -> str:
    dart = path.name.startswith("dart")
    values = np.loadtxt(path, ndmin=2)
    if values.shape[1] != (11 if dart else 10) or not np.isfinite(values).all():
        raise ValueError(path.name)
    calendar = values[:, 1:7].astype(int)
    if not np.array_equal(calendar, values[:, 1:7]):
        raise ValueError("Fractional calendar field")
    stamps = [
        datetime(int(y), int(m), int(d), int(h), int(mi), int(sec))
        for y, m, d, h, mi, sec in calendar
    ]
    elapsed = np.array([(t - datetime(2025, 1, 1)).total_seconds() for t in stamps])
    if not np.allclose(elapsed / 86400 + 1, values[:, 0], atol=0.000001, rtol=0):
        raise ValueError("Calendar mismatch")
    delta = np.diff(elapsed)
    flagged = (values[:, 7:10] == 9999).any(axis=1)
    residual = np.abs(values[:, 7] - values[:, 8] - values[:, 9])
    return json.dumps(
        dict(
            file=path.name,
            sha256=sha256(path.read_bytes()).hexdigest(),
            samples=len(stamps),
            start=stamps[0].isoformat(),
            end=stamps[-1].isoformat(),
            repeated=int((delta == 0).sum()),
            backwards=int((delta < 0).sum()),
            flagged_9999=int(flagged.sum()),
            max_step_s=int(delta.max()),
            residual_mismatches=int((residual[~flagged] > 0.00016).sum()),
        )
    )


def verify() -> None:
    FOLDER.mkdir(exist_ok=True, parents=True)
    lines = PINS.read_text().splitlines()
    if len(lines) != 86 or len({json.loads(line)["file"] for line in lines}) != 86:
        raise ValueError("Station inventory changed")
    for line in lines:
        record = json.loads(line)
        name = record["file"]
        if not re.fullmatch(
            r"(dart[0-9]{5}|c[0-9]{7})_[0-9]{8}to[0-9]{8}_(meter|resid)\.txt", name
        ):
            raise ValueError(name)
        path = FOLDER / name
        if not path.exists():
            time.sleep(0.5)
            raw = subprocess.run(
                ["curl", "-fsSL", "--max-time", "60", BASE + name], capture_output=True, check=True
            ).stdout
            if sha256(raw).hexdigest() != record["sha256"]:
                raise ValueError("Changed station file")
            path.write_bytes(raw)
        if audit(path) != line:
            raise ValueError(name)


if __name__ == "__main__":
    verify()
