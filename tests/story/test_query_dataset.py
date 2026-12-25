"""Public command-line behavior for the read-only Atlas queries."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", "-S", "-m", "scripts.story.query_dataset"]


def test_coverage_help_warns_about_large_results() -> None:
    result = subprocess.run(
        [*CLI, "coverage", "--help"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "large" in result.stdout.lower()
    assert result.stderr == ""


@pytest.mark.parametrize(
    ("args", "option"),
    [
        (["reports", "001", "--source", "other"], "--source"),
        (["places", "001", "--limit", "51"], "--limit"),
        (["stations", "001", "--limit", "0"], "--limit"),
        (["reports", "001", "--offset", "-1"], "--offset"),
    ],
)
def test_invalid_options_produce_stderr_only(
    args: list[str], option: str, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts.story.query_dataset import main

    with pytest.raises(SystemExit) as stopped:
        main(["--dataset", "v1", *args])
    captured = capsys.readouterr()
    assert stopped.value.code == 2
    assert captured.out == ""
    assert option in captured.err
    assert "Traceback" not in captured.err


@pytest.fixture
def snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from test_atlas_dataset import write_snapshot

    from pipeline import atlas_dataset

    folder = tmp_path.resolve() / "snapshot"
    digest = write_snapshot(folder)
    monkeypatch.setattr(atlas_dataset, "V1_DATASET_DIR", folder)
    monkeypatch.setattr(atlas_dataset, "V1_MANIFEST_SHA256", digest)
    return folder


@pytest.mark.parametrize(
    ("args", "expected", "row_key", "row_ids"),
    [
        (["describe"], {"dataset_version": "story-dataset-v1"}, None, []),
        (["events", "--query", "empty"], {"total": 1}, "event_id", ["002"]),
        (
            ["reports", "001", "--source", "ntwc", "--limit", "1", "--offset", "1"],
            {"total": 2, "limit": 1, "offset": 1},
            "report_id",
            ["r3"],
        ),
        (["places", "002"], {"total": 0, "limit": 20, "offset": 0}, "site_id", []),
        (["stations", "001"], {"total": 2, "limit": 20, "offset": 0}, "station_id", ["045", "046"]),
    ],
)
def test_command_writes_one_json_result(
    args: list[str],
    expected: dict[str, object],
    row_key: str | None,
    row_ids: list[str],
    snapshot: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from scripts.story.query_dataset import main

    assert main(["--dataset", "v1", *args]) == 0
    captured = capsys.readouterr()
    response = json.loads(captured.out)
    assert {key: response[key] for key in expected} == expected
    if row_key is not None:
        assert [row[row_key] for row in response["rows"]] == row_ids
    assert str(snapshot) not in captured.out
    assert captured.err == ""


def test_coverage_returns_a_complete_json_record(
    snapshot: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts.story.query_dataset import main

    assert main(["--dataset", "v1", "coverage", "001", "045"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["coverage"] == {
        "event_id": "001",
        "station_id": "045",
        "records_schema_version": "1",
        "support": [{"strict_coverage": None}],
        "coverage_spans": [],
        "gap_blocks": [],
    }
    assert str(snapshot) not in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["reports", "missing-event"], "event"),
        (["coverage", "001", "missing-station"], "station"),
    ],
)
def test_query_errors_are_actionable_without_a_traceback(
    args: list[str], message: str, snapshot: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts.story.query_dataset import main

    assert main(["--dataset", "v1", *args]) != 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert message in captured.err.lower()
    assert str(snapshot) not in captured.err
    assert "Traceback" not in captured.err


def test_missing_dataset_produces_a_safe_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from pipeline import atlas_dataset
    from scripts.story.query_dataset import main

    missing = tmp_path.resolve() / "missing"
    monkeypatch.setattr(atlas_dataset, "V1_DATASET_DIR", missing)
    assert main(["--dataset", "v1", "describe"]) != 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "dataset" in captured.err.lower()
    assert str(missing) not in captured.err
    assert "Traceback" not in captured.err
