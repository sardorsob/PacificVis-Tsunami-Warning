"""Exercise the v2 path without any private data, then replay local snapshots if present."""

import asyncio
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from test_atlas_dataset import write_snapshot

from pipeline import atlas_dataset as dataset
from scripts.story.query_dataset import main

ROOT = Path(__file__).resolve().parents[2]


def _pin(folder: Path) -> str:
    path = folder / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest.update(dataset_version="story-dataset-v2", schema_version="2")
    for entry in manifest["outputs"]:
        buf = (folder / entry["path"]).read_bytes()
        entry.update(bytes=len(buf), sha256=hashlib.sha256(buf).hexdigest())
    raw = json.dumps(manifest).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path.resolve() / "v2"
    write_snapshot(folder)
    with (folder / "events.csv").open() as f:
        header, first, second = list(csv.reader(f))
    second[1:3] = ["Isla Pacífica", "2026-10-24T02:31:28Z"]
    with (folder / "events.csv").open("w", newline="") as f:
        csv.writer(f).writerows(
            [
                header + ["cohort", "noaa_event_id", "report_count", "map_family", "map_modes"],
                first + ["original", "", "3", "standard", '["fine"]'],
                second + ["extension", "0123", "0", "depth", '["depth"]'],
            ]
        )
    with (folder / "reports.csv").open() as f:
        lines = list(csv.reader(f))
    with (folder / "reports.csv").open("w", newline="") as f:
        csv.writer(f).writerows(
            [line + ["ncei_fields" if i == 0 else ""] for i, line in enumerate(lines)]
        )
    monkeypatch.setattr(dataset, "V2_DATASET_DIR", folder)
    monkeypatch.setattr(dataset, "V2_MANIFEST_SHA256", _pin(folder))
    return folder


def test_default_v2_reader_and_cli(snapshot: Path, capsys: pytest.CaptureFixture[str]) -> None:
    atlas = dataset.load()
    assert atlas.describe()["cohorts"] == {"original": 1, "extension": 1}
    for term in ("pacifica 2026", "2026-10-24", "0123", "002", "ISLA"):
        response = atlas.events(term)
        assert response["total"] == 1
        assert response["rows"][0]["noaa_event_id"] == "0123"
        assert response["rows"][0]["map_modes"] == ["depth"]
    assert atlas.events("2025")["total"] == 0
    assert atlas.events(limit=1, offset=2)["rows"] == []
    assert main(["events", "--limit", "1", "--offset", "1"]) == 0
    assert json.loads(capsys.readouterr().out) == atlas.events(limit=1, offset=1)
    assert atlas.reports("002")["total"] == atlas.stations("002")["total"] == 0
    for limit in (0, 51, True):
        with pytest.raises(ValueError):
            atlas.events(limit=limit)
    for offset in (-1, False):
        with pytest.raises(ValueError):
            atlas.events(offset=offset)
    with pytest.raises(ValueError):
        dataset.load("other")


def test_no_fallback_or_path_disclosure(snapshot: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = snapshot.with_name("v1")
    monkeypatch.setattr(dataset, "V1_DATASET_DIR", old)
    monkeypatch.setattr(dataset, "V1_MANIFEST_SHA256", write_snapshot(old))
    (snapshot / "reports.csv").write_bytes(b"private-canary")
    with pytest.raises(ValueError, match="failed verification"):
        dataset.load()
    (snapshot / "manifest.json").unlink()
    with pytest.raises(ValueError, match="missing"):
        dataset.load()
    assert dataset.load("v1").describe()["schema_version"] == "1"


def test_even_repinned_files_must_reconcile(
    snapshot: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = snapshot / "events.csv"
    path.write_text(path.read_text().replace("extension,0123,0,depth", "extension,0123,1,depth"))
    monkeypatch.setattr(dataset, "V2_MANIFEST_SHA256", _pin(snapshot))
    with pytest.raises(ValueError, match="failed verification"):
        dataset.load()


def test_v2_stdio_can_page_search_and_reject_writes(snapshot: Path) -> None:
    mcp = pytest.importorskip("mcp")
    bootstrap = (
        "import runpy; from pathlib import Path; from pipeline import atlas_dataset as a; "
        f"a.V2_DATASET_DIR=Path({str(snapshot)!r}); "
        f"a.V2_MANIFEST_SHA256={dataset.V2_MANIFEST_SHA256!r}; "
        "runpy.run_module('scripts.story.atlas_mcp',run_name='__main__')"
    )
    params = mcp.StdioServerParameters(
        command=sys.executable, args=["-B", "-c", bootstrap], cwd=ROOT
    )

    async def run() -> None:
        async with (
            asyncio.timeout(20),
            mcp.stdio_client(params) as (read, write),
            mcp.ClientSession(read, write) as client,
        ):
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 6 and all(t.annotations.readOnlyHint for t in tools)
            result = await client.call_tool("events", {"limit": 1, "offset": 1})
            assert result.structuredContent == dataset.load().events(limit=1, offset=1)
            found = await client.call_tool("events", {"query": "2026 pacifica"})
            assert found.structuredContent == dataset.load().events("2026 pacifica")
            for name, args in [
                ("events", {"limit": False}),
                ("events", {"path": "canary"}),
                ("update", {"event_id": "canary"}),
                ("events", {"offset": -2}),
            ]:
                denied = await client.call_tool(name, args)
                assert denied.isError and "canary" not in denied.model_dump_json()

    asyncio.run(run())


def test_real_event_inventory_and_native_evidence() -> None:
    if not (dataset.V2_DATASET_DIR / "manifest.json").is_file():
        pytest.skip("requires verified local v2")
    atlas = dataset.load()
    assert atlas.describe()["cohorts"] == {"original": 49, "extension": 57}
    pages = [atlas.events(limit=50, offset=i) for i in (0, 50, 100)]
    all_events = [row for page in pages for row in page["rows"]]
    assert all_events == atlas.events()["rows"]
    public = json.loads((ROOT / "app/atlas/screened.json").read_bytes())["events"]
    assert [row["event_id"] for row in all_events] == [e["id"] for e in public]
    totals: dict[str, int] = {}
    newer: list[dict[str, Any]] = []
    for event in all_events:
        eid = event["event_id"]
        for name, query in (
            ("reports", atlas.reports),
            ("places", atlas.places),
            ("stations", atlas.stations),
        ):
            total = query(eid)["total"]
            records = [
                row
                for offset in range(0, total, 50)
                for row in query(eid, limit=50, offset=offset)["rows"]
            ]
            assert len(records) == total
            totals[name] = totals.get(name, 0) + total
            if name == "reports" and event["cohort"] == "extension":
                newer.extend(records)
                assert atlas.reports(eid, source="ntwc")["total"] == 0
            if name == "stations":
                for entry in records:
                    support = atlas.coverage(eid, entry["station_id"])["coverage"]
                    assert (
                        support["station_id"] == entry["station_id"] and support["event_id"] == eid
                    )
    assert totals == {"reports": 3594, "places": 3212, "stations": 347}
    assert len(newer) == 1683
    assert sum(bool(r["source_flags"]) for r in newer) == 5
    assert sum(r["site_id"] is None for r in newer) == 2
    assert sum(r["reported_minutes"] is not None for r in newer) == 217
    assert all(r["reported_utc"] is None and r["estimate_minutes"] is None for r in newer)
    assert atlas.events("Kamchatka 2025-07-29")["rows"][0]["event_id"] == "us6000qw60"
    assert atlas.reports("us6000qw60", source="ncei")["total"] == 932
    assert atlas.stations("us6000qw60")["total"] == 86
    assert atlas.coverage("us6000qw60", "21419")["coverage"]["time_basis"] == "unknown"
    assert atlas.reports("us6000u4j2")["total"] == 5
    assert atlas.stations("us6000u4j2")["rows"] == []
