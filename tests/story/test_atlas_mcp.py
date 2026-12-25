"""The optional Atlas server works over the SDK's local stdio transport."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest
from test_atlas_dataset import write_snapshot

ROOT = Path(__file__).resolve().parents[2]
MODULE = "scripts.story.atlas_mcp"


def _bootstrap(folder: Path, digest: str) -> str:
    return (
        "import runpy; from pathlib import Path; from pipeline import atlas_dataset; "
        f"atlas_dataset.V1_DATASET_DIR = Path({str(folder)!r}); "
        f"atlas_dataset.V1_MANIFEST_SHA256 = {digest!r}; "
        f"runpy.run_module({MODULE!r}, run_name='__main__')"
    )


def test_sdk_is_optional_with_a_safe_startup_error() -> None:
    result = subprocess.run(
        [sys.executable, "-B", "-E", "-S", "-m", MODULE],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert "SDK" in result.stderr
    assert str(ROOT) not in result.stderr
    assert "Traceback" not in result.stderr


def test_missing_snapshot_never_starts_the_server(tmp_path: Path) -> None:
    pytest.importorskip("mcp")
    folder = tmp_path.resolve() / "missing"
    result = subprocess.run(
        [sys.executable, "-B", "-c", _bootstrap(folder, ""), "--dataset", "v1"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert "snapshot" in result.stderr.lower()
    assert str(folder) not in result.stderr
    assert "Traceback" not in result.stderr


def test_sdk_stdio_round_trip(tmp_path: Path) -> None:
    mcp = pytest.importorskip("mcp")
    folder = tmp_path.resolve() / "snapshot"
    params = mcp.StdioServerParameters(
        command=sys.executable,
        args=["-B", "-c", _bootstrap(folder, write_snapshot(folder)), "--dataset", "v1"],
        cwd=ROOT,
    )

    async def run() -> None:
        async with (
            asyncio.timeout(15),
            mcp.stdio_client(params) as (read, write),
            mcp.ClientSession(read, write) as session,
        ):
            initial = await session.initialize()
            assert initial.capabilities.resources is None
            assert initial.capabilities.prompts is None
            result = await session.list_tools()
            tools = {tool.name: tool for tool in result.tools}
            assert tools.keys() == {
                "describe",
                "events",
                "reports",
                "places",
                "stations",
                "coverage",
            }
            assert all(tool.annotations.readOnlyHint is True for tool in tools.values())
            assert "large" in tools["coverage"].description.lower()

            (folder / "manifest.json").write_bytes(b"changed after verified startup")
            description = await session.call_tool("describe")
            assert not description.isError
            assert description.structuredContent["counts"]["reports"] == 3
            events = await session.call_tool("events", {"query": "tohoku"})
            assert not events.isError
            assert events.structuredContent["rows"][0]["event_id"] == "001"
            reports = await session.call_tool(
                "reports", {"event_id": "001", "source": "ntwc", "limit": 1, "offset": 1}
            )
            assert not reports.isError
            assert reports.structuredContent["rows"][0]["report_id"] == "r3"
            places = await session.call_tool("places", {"event_id": "002"})
            assert not places.isError
            assert places.structuredContent["rows"] == []
            stations = await session.call_tool("stations", {"event_id": "001", "offset": 1})
            assert not stations.isError
            assert stations.structuredContent["rows"][0]["station_id"] == "046"
            coverage = await session.call_tool("coverage", {"event_id": "001", "station_id": "045"})
            assert not coverage.isError
            assert coverage.structuredContent["coverage"] == {
                "event_id": "001",
                "station_id": "045",
                "records_schema_version": "1",
                "support": [{"strict_coverage": None}],
                "coverage_spans": [],
                "gap_blocks": [],
            }

            for arguments in (
                {"event_id": "001", "limit": True},
                {"event_id": "001", "limit": 1.0},
                {"event_id": "001", "offset": False},
                {"event_id": "001", "offset": "1"},
                {"event_id": "001", "source": str(folder)},
                {"event_id": "001", "path": str(folder)},
                {"event_id": str(folder)},
                {},
            ):
                rejected = await session.call_tool("reports", arguments)
                assert rejected.isError
                assert rejected.structuredContent is None
                assert str(folder) not in rejected.model_dump_json()
                assert "Traceback" not in rejected.model_dump_json()

    asyncio.run(run())
