from hashlib import sha256
from pathlib import Path

from scripts.story.audit_station_codes import audit


def test_code_audit_keeps_each_source_day_and_does_not_parse_unverified_bytes(
    tmp_path: Path,
) -> None:
    raw_dir = tmp_path / "data/raw"
    raw_dir.mkdir(parents=True)
    sources: list[dict[str, str]] = []
    for i, station_id in enumerate(("NONE", "LOT1", "LOT2"), start=1):
        path = raw_dir / f"lott_A_2016.24{i}"
        raw = (
            f"Lottin_Point,_NZ {station_id} GNS Continuous -37.55 178.16 2016082{i}\n"
            "Pressure m UTC 1 min Unknown NTWC Unfiltered\n"
        ).encode()
        path.write_bytes(raw)
        sources.append(
            dict(
                event_id="event1",
                source_id=str(i),
                raw_path=str(path.relative_to(tmp_path)),
                source_sha256=sha256(raw).hexdigest() if i < 3 else "0" * 64,
                processing_status="normalized_source_samples",
                acquisition_status="cached" if i == 2 else "downloaded",
            )
        )
    coverage = dict(
        event_id="event1",
        station_key="ntwc-lott",
        provider="GNS",
        purpose="event_window",
        coverage_fraction=0.84,
        longest_supported_minutes=193,
        source_ids=["1", "2", "3"],
        display_eligible=False,
        identity_status="source_code_only",
    )
    rows = audit(tmp_path, {("event1", "GNS", "ntwc-lott")}, [coverage], sources)
    assert [r["sha256_status"] for r in rows] == ["match", "match", "mismatch"]
    assert [r["header_station_id"] for r in rows] == ["NONE", "LOT1", ""]
    assert "missing_station_id" in rows[0]["flags"]
    assert "mixed_station_id_availability" in rows[1]["flags"]
    assert "unexpected_source_disposition" not in rows[1]["flags"]
    assert [r["coverage_fraction"] for r in rows] == [0.84] * 3
