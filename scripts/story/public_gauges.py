"""Export gauge selectors only. Never read or package observed water levels."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "artifacts/generated/arcade-railway-stations"


def main() -> None:
    index = json.loads((AUDIT / "local-only/stations.index").read_text())
    with (AUDIT / "audit/records.csv").open() as stream:
        products = {(r["event"], r["station"]): int(r["minutes"]) for r in csv.DictReader(stream)}
    selectors: dict[str, list[dict[str, object]]] = {}
    for event, bundle in index.items():
        points = {p["id"]: p for p in bundle["points"]}
        gauges: list[dict[str, object]] = []
        for station in bundle["manifest"]["stations"]:
            code = station["station_id"]
            point = points[code]
            minutes = products.pop((event, code))
            if len(code) != 7 or not code.isdigit() or minutes not in (1, 6):
                raise ValueError(code)
            gauges.append(
                dict(
                    id=code,
                    name=station["name"],
                    lat=station["latitude"],
                    lon=station["longitude"],
                    x=point["x"],
                    y=point["y"],
                    minutes=minutes,
                )
            )
        if event == "official20110311054624120_30":
            gauges.sort(key=lambda g: g["id"] not in ("1617760", "9419750"))
        selectors[event] = gauges
    if products or len(selectors) != 14 or sum(map(len, selectors.values())) != 233:
        raise ValueError("Gauge audit mismatch")
    (ROOT / "app/atlas/gauges.json").write_text(json.dumps(selectors, indent=2) + "\n")


if __name__ == "__main__":
    main()
