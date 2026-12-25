"""Reconcile playback, reviewed local contrasts and independent offline clocks."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from scripts.story.build_grid_north import LEGACY_INDEX, LEGACY_PINS, PILOT
from scripts.story.grid_scenarios import CATALOG, SCALE_HOLDS
from scripts.story.retain_travel import ROOT, STORY, digest

SUMMARY = STORY / "grid-inventory-v1"
INTERIM = ROOT / "data/interim"
STANDARD = ("product", "scale", "source", "bathymetry")
type Data = dict[str, Any]
type Entry = dict[str, str]

# fmt: off
PINS = {
    CATALOG: "1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986",
    STORY / "pacific-coverage-v1/models.csv":
        "b417abb947a6dcc169971ae21e699c5d27bf51c9be684714bbc4cfc611c060f7",
    STORY / "tsusy-validation-v1/admission.csv":
        "783bc196feb16c2e2fba6ab4e96c46579b30488c3ed2809a7f415c67120ea22c",
    STORY / "animation-recovery-v1/native-grids.csv":
        "f2cda572d3a7faa475b53ca61be90997f3ad381d57bca57b70e84d63b45e5ce3",
    STORY / "tsusy-validation-v1/sources.csv":
        "e5404d0462f2224f7fe638ed8d3f94646089c111d862bcbd6f2d9f8b7bb48a5c",
    STORY / "tsusy-validation-v1/pixels.csv":
        "7fd96d137463ed7d1a4fe4e9be393ac7648b9e9a4c97a99ea2c7c4756bd7cdc2",
    STORY / "travel-time-v1/pixels.csv":
        "bfd5350c3f5093f274982141fb4997fbf40af42a49b0332475470b95923906fb",
    STORY / "travel-time-v1/event-sources.csv":
        "355f44bffb09dd8a099794b58141e96422abf8670b5d948170b6707e5106b859",
    STORY / "travel-time-v1/fields.csv":
        "c00abed968f799a689e366937a6157659bf7419e2c5faca970a7f76e4346dc8a",
    STORY / "recovery-support-v1/support.json":
        "7718e6ec63206c87ce926d53f91250f25a224c27f5ce8ecde1c9fb5134acd7f3",
    STORY / "grid-north-v1/index.json":
        "0ef7edbef9ea5e621a3d604031b8f8e474015ea0277eac77eb61020dd132d086",
    STORY / "grid-scenarios-v1/index.json":
        "f049b3262a896367574da4620794d9e2a5d8a66f3daa1056ca5140fa753c486a",
    STORY / "grid-bathymetry-v1/index.json":
        "005e43dddbb00921b1a770ffecc4801b87f8c164d30df45e49248dff875c4017",
    STORY / "grid-alternatives-v1/index.json":
        "ecf13c7c446743ff81742ff01598f688b9c031715268e2f7a072dbe541273e9b",
    STORY / "compound-source-v1/receipt.json":
        "d53fe07e505c4a00b2cd7e363f5f1d46124599981b9d493b5d7e21018f0f7c91",
    STORY / "coastal-scale-v1/results.json":
        "93cf19f70d2bec34fd497d3ce3de27eb484f132ee15398c81268f5f3270d4cbb",
    STORY / "grid-scenarios-v1/fields.csv":
        "e9e0ef760fc7c9dd20d849355869cd448676f27417b2fddf4b45792ed8c1d539",
    STORY / "fine-relief-v1/tiles.json":
        "26374835fdce2b4707a084335874ab9c19c7b71900d61f10410351e7f34474bf",
    STORY / "contour-coverage/2026-12-16__1704__contour-coverage__84125d5/coverage.csv":
        "1de5168133799cd86134355648422c6af07f1c75ba957f3a73023b361a3336ea",
    STORY / "finite-fault-v1/manifest.csv":
        "7e5ec1028a16bd76db9ef0c4afef4f40e3a469adaa37c9c2d6c456ebf5d120d4",
    STORY / "aitape-source-v1/results.json":
        "0d58f43ed4e8a4307cc00636f6b448e893ad7ea619e0a92121ea5cacddfa03bf",
    STORY / "offshore-source-v1/summary.json":
        "c6299aecf85f0e9ced09239efbecb1b8a2941295736c89ec53d727b42587ff3e",
}
# fmt: on


def unique(rows: list[Data], key: str) -> dict[str, Data]:
    """Reject duplicate IDs before a join can silently replace one shock."""
    result = {row[key]: row for row in rows}
    if len(result) != len(rows) or not all(result):
        raise ValueError(f"Duplicate or empty {key}")
    return result


def identity(event: Data, row: Data, clock: str = "origin_utc") -> None:
    if (
        row[clock] != event["origin_time_utc"]
        or float(row["longitude"]) != event["longitude"]
        or float(row["latitude"]) != event["latitude"]
    ):
        raise ValueError(f"Clock or position mismatch: {event['event_id']}")


def table(name: str) -> list[Entry]:
    with (STORY / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read(name: str) -> Data:
    return json.loads((STORY / name).read_bytes())


def admission_reason(event_id: str, kind: str, status: str, disposition: str) -> str:
    """Classify the reviewed standard experiment independently of alternative runs."""
    if status == "dry_or_nodata_source":
        return "native_start_dry_or_missing"
    if status == "compound_hold":
        return "compound_attribution_unresolved"
    if disposition == "hold_slump_source":
        return "earthquake_point_excludes_slump"
    if event_id in SCALE_HOLDS and kind in {"scale", "bathymetry"}:
        return "mixed_etopo6_source_block"
    return ""


class Audit:
    """Record each pinned byte stream once, while checking every repeated reference."""

    def __init__(self) -> None:
        self.files: dict[str, Entry] = {}

    def check(self, path: Path, pin: str, category: str, length: int | None = None) -> None:
        key = path.relative_to(ROOT).as_posix()
        if key in self.files and self.files[key]["sha256"] != pin:
            raise ValueError(f"Conflicting receipts: {key}")
        if (
            path.resolve() != path
            or not path.is_file()
            or (length is not None and path.stat().st_size != length)
        ):
            raise ValueError(f"Missing, aliased or truncated input: {key}")
        if key not in self.files:
            if digest(path) != pin:
                raise ValueError(f"SHA-256 mismatch: {key}")
            self.files[key] = dict(
                path=key, sha256=pin, layer=category, bytes=str(path.stat().st_size)
            )

    def sources(self) -> None:
        for path, pin in PINS.items():
            self.check(path, pin, "receipt")
        for eid, pin in LEGACY_PINS.items():
            directory = LEGACY_INDEX if eid == PILOT else LEGACY_INDEX / eid
            self.check(directory / "index.json", pin, "receipt")
        support = read("recovery-support-v1/support.json")
        self.check(
            ROOT / "data/raw/etopo/ETOPO2v2c_i2_LSB.zip", support["inputs"]["etopo"], "relief"
        )
        self.check(
            ROOT / "data/raw/gebco/earth_gebco_06m_p.grd", support["inputs"]["gebco6"], "relief"
        )
        for tile, pin in read("fine-relief-v1/tiles.json")["sha256"].items():
            self.check(ROOT / "data/raw/gebco/earth_gebco_02m_p" / tile, pin, "relief")
        for entry in read("grid-north-v1/index.json")["events"]:
            source = entry["fields"]["north"]
            self.check(
                INTERIM / "grid-north-v1/run-v1" / source["file"], source["sha256"], "north_field"
            )
        bathymetry = read("grid-bathymetry-v1/index.json")
        for entry in bathymetry["events"]:
            eid = entry["id"]
            if eid in LEGACY_PINS:
                folder = INTERIM / "scale-v1/eight-v1" / eid / "scale"
                self.check(
                    folder / f"{eid}-etopo6.npy", entry["fields"]["scale"], "coarsened_field"
                )
                self.check(
                    folder / "etopo6.npz",
                    bathymetry["scale_grid_sha256"],
                    "coarsened_grid",
                )
        for row in table("finite-fault-v1/manifest.csv"):
            if row["retrieved"] == "True":
                self.check(ROOT / row["local_path"], row["sha256"], "finite_fault_input")
        for row in table("travel-time-v1/fields.csv"):
            self.check(
                INTERIM / "travel-time-v1" / f"{row['event_id']}-{row['grid']}.npy",
                row["seconds_sha256"],
                "retained_field",
            )
        for row in table("grid-scenarios-v1/fields.csv"):
            self.check(
                INTERIM / "grid-scenarios-v1" / row["event_id"] / f"{row['field']}.npy",
                row["field_sha256"],
                "retained_field",
            )
        for case in read("coastal-scale-v1/results.json")["events"].values():
            coastal_fields: dict[str, Data] = case["fields"] or {}
            for meta in coastal_fields.values():
                self.check(
                    INTERIM / "coastal-scale-v1" / meta["file"], meta["sha256"], "retained_field"
                )
        self.check(
            INTERIM / "offshore-source-v1/samples.csv",
            support["inputs"]["samples"],
            "source_samples",
        )


def local_pairs(events: dict[str, Data], audit: Audit) -> dict[tuple[str, str, str], str]:
    """Read the four frozen extension indices and eight D-036 receipts, then verify local bytes."""
    pairs: dict[tuple[str, str, str], str] = {}
    sources: dict[Path, list[Data]] = {}
    for eid in LEGACY_PINS:
        path = LEGACY_INDEX if eid == PILOT else LEGACY_INDEX / eid
        prior = json.loads((path / "index.json").read_bytes())
        sources[path] = [prior["event"] | dict(pairs=prior["pairs"])]
    for index in (
        "grid-north-v1",
        "grid-scenarios-v1",
        "grid-bathymetry-v1",
        "grid-alternatives-v1",
    ):
        info = read(f"{index}/index.json")
        if (info["schema_version"], info["width"], info["height"], info["stride_bytes"]) != (
            1,
            1720,
            850,
            14,
        ):
            raise ValueError(f"Grid layout mismatch: {index}")
        sources[STORY / index] = info["events"]
    for directory, records in sources.items():
        alternative = directory.name == "grid-alternatives-v1"
        root = INTERIM / ("grid-alternatives-v1" if alternative else "scale-v1") / "approved"
        for eid, record in unique(records, "id").items():
            if "origin_utc" in record:
                identity(events[eid], record)
            scope = "standard"
            if alternative:
                scope = "component" if record["component_only"] else "coastal_experiment"
            for kind, meta in record["pairs"].items():
                key = (eid, scope, kind)
                file = f"{eid}.{kind}.bin"
                if key in pairs or meta["file"] != file or meta["byte_length"] != 1720 * 850 * 14:
                    raise ValueError(f"Duplicate or malformed payload: {file}")
                audit.check(
                    root / file,
                    meta["sha256"],
                    "alternative_bin" if alternative else "standard_bin",
                    meta["byte_length"],
                )
                pairs[key] = meta["sha256"]
    return pairs


def playback(catalog: dict[str, Data], audit: Audit) -> dict[str, Entry]:
    """Separate the catalog clock from unknown provider time zero and local FMM time."""
    native = unique(table("animation-recovery-v1/native-grids.csv"), "event_id")
    sources = unique(table("tsusy-validation-v1/sources.csv"), "event_id")
    ih = unique(table("tsusy-validation-v1/pixels.csv"), "event_id")
    travel = unique(table("travel-time-v1/pixels.csv"), "event_id")
    origins = unique(table("travel-time-v1/event-sources.csv"), "event_id")
    contour = {eid for eid, event in catalog.items() if event["layers"]}
    if (
        native.keys() != ih.keys() | travel.keys()
        or ih.keys() != sources.keys()
        or travel.keys() != origins.keys()
        or ih.keys() & travel.keys()
        or contour & native.keys()
        or contour | native.keys() != catalog.keys()
        or (len(contour), len(ih), len(travel)) != (8, 33, 8)
    ):
        raise ValueError("Playback cohorts overlap or do not reconcile")
    output: dict[str, Entry] = {}
    for eid, event in catalog.items():
        arrivals = event["arrivals"]
        report_path = CATALOG.parent / arrivals["path"]
        audit.check(report_path, arrivals["sha256"], "catalog_reports", arrivals["bytes"])
        reported = json.loads(report_path.read_bytes())
        if reported["event_id"] != eid or reported["origin_time_utc"] != event["origin_time_utc"]:
            raise ValueError(f"Reported evidence clock differs: {eid}")
        if event["records"]:
            meta = event["records"]
            base = CATALOG.parent / meta["bundle_id"]
            records = base / "manifest.json"
            audit.check(
                records, meta["manifest_sha256"], "station_manifest", meta["manifest_bytes"]
            )
            sensor = json.loads(records.read_bytes())
            if sensor["event"]["event_id"] != eid:
                raise ValueError(f"Station manifest identity differs: {eid}")
            identity(event, sensor["event"], "origin_time_utc")
            for asset in sensor["assets"]:
                audit.check(base / asset["path"], asset["sha256"], "station_asset", asset["bytes"])
        if eid in contour:
            layer = event["layers"]
            folder = CATALOG.parent / layer["bundle_id"]
            path = folder / "manifest.json"
            pin = layer["manifest_sha256"]
            audit.check(path, pin, "contour_manifest", layer["manifest_bytes"])
            manifest = json.loads(path.read_bytes())
            if (
                manifest["origin_time_utc"] != event["origin_time_utc"]
                or manifest["bundle_id"] != folder.name
            ):
                raise ValueError("Contour identity mismatch")
            for asset in manifest["assets"]:
                audit.check(
                    folder / asset["path"], asset["sha256"], "contour_asset", asset["bytes"]
                )
            for raw in manifest["input_fingerprints"]:
                audit.check(ROOT / raw["path"], raw["sha256"], "contour_input")
            source = "NOAA_NCEI"
            clock = "published_hours_relative_to_catalog_origin"
            availability = "archived_contours"
            terms = "published_contour_attribution_only"
            raw_pin = manifest["input_fingerprints"][0]["sha256"]
        elif eid in ih:
            receipt = sources[eid]
            pin = ih[eid]["png_sha256"]
            raw_pin = receipt["grid_sha256"]
            if (
                receipt["catalog_usgs_id"] != eid
                or receipt["story_origin_utc"] != event["origin_time_utc"]
                or receipt["exact_catalog_id_and_madrid_clock"] != "true"
                or receipt["grid_sha256"] != native[eid]["grid_sha256"]
                or raw_pin != ih[eid]["grid_sha256"]
                or ih[eid]["png_file"] != f"{eid}.png"
            ):
                raise ValueError(f"IH identity mismatch: {eid}")
            audit.check(INTERIM / "tsusy-player" / f"{eid}.png", pin, "ih_png")
            source = "IH_Tsusy"
            clock = "provider_zero_and_units_unverified"
            availability = "native_grid_receipt_only"
            terms = "research_only_terms_unconfirmed"
        else:
            if origins[eid]["atlas_origin_utc"] != event["origin_time_utc"]:
                raise ValueError(f"Calculated origin mismatch: {eid}")
            pin = travel[eid]["sha256"]
            raw_pin = PINS[STORY / "travel-time-v1/fields.csv"]
            audit.check(INTERIM / "travel-time-v1/ten-minute" / f"{eid}.png", pin, "calculated_png")
            source = "calculated_FMM"
            clock = "catalog_origin_point_source"
            availability = "retained_paired_fields"
            terms = "local_only"
        output[eid] = dict(
            playback=source,
            playback_clock=clock,
            animation_sha256=pin,
            input_receipt_sha256=raw_pin,
            playback_evidence=availability,
            ih_grid_status=native[eid]["status"] if eid in native else "outside_IH_screen",
            playback_use=terms,
        )
    return output


def component_clocks(events: dict[str, Data], audit: Audit) -> dict[str, tuple[str, str]]:
    """Associate each independently timed shock with one catalog anchor without flattening."""
    clocks = {eid: (eid, e["origin_time_utc"]) for eid, e in events.items()}
    receipt = read("compound-source-v1/receipt.json")
    seen: set[str] = set()
    for group in receipt["groups"]:
        anchor = group["anchor_event_id"]
        for case in group["components"]:
            eid = case["id"]
            if eid in seen or (eid != anchor and eid in events):
                raise ValueError("Ambiguous component membership")
            seen.add(eid)
            if eid == anchor:
                identity(events[eid], case, "catalog_origin_utc")
            audit.check(ROOT / case["catalog_archive"], case["catalog_sha256"], "component_catalog")
            clocks[eid] = (anchor, case["catalog_origin_utc"])
            if "point_scenario" in case:
                if case["point_scenario"]["time_zero_utc"] != case["catalog_origin_utc"]:
                    raise ValueError(f"Component origin mismatch: {eid}")
                for field in case["point_scenario"]["fields"].values():
                    audit.check(
                        INTERIM / "compound-source-v1/run-v1-final" / field["file"],
                        field["sha256"],
                        "component_field",
                    )
    if len(seen) != 8 or len(clocks) != 53:
        raise ValueError("Unexpected component inventory")
    return clocks


def inventory() -> tuple[list[Entry], list[Entry], list[Entry]]:
    audit = Audit()
    audit.sources()
    catalog = unique(json.loads(CATALOG.read_bytes())["events"], "event_id")
    models = unique(table("pacific-coverage-v1/models.csv"), "event_id")
    admission = unique(table("tsusy-validation-v1/admission.csv"), "event_id")
    display = playback(catalog, audit)
    local = local_pairs(catalog, audit)
    clocks = component_clocks(catalog, audit)
    support = read("recovery-support-v1/support.json")
    sources = support["sources"]
    if len(sources["etopo2"]) != 16 or any(
        layer.keys() != sources["etopo2"].keys() for layer in sources.values()
    ):
        raise ValueError("Unreconciled support inventory")
    finite = {
        r["event_id"] for r in table("finite-fault-v1/manifest.csv") if r["retrieved"] == "True"
    }
    offshore = set(support["offshore_connected"])
    coast = read("coastal-scale-v1/results.json")["events"]
    rows: list[Entry] = []
    events: list[Entry] = []
    for eid, event in sorted(catalog.items()):
        model = models.get(eid)
        if model:
            identity(event, model)
        origin = event["origin_time_utc"]
        status = model["status"] if model else "contour"
        source = admission.get(eid, {}).get("source_disposition", "")
        if status == "dry_or_nodata_source" and (
            sources["etopo2"][eid]["pacific"] and sources["gebco6"][eid]["pacific"]
        ):
            raise ValueError(f"Native hold lacks dry start: {eid}")
        if eid in SCALE_HOLDS and sources["etopo6"][eid]["state"] != "mixed":
            raise ValueError(f"Mixed block eligibility changed: {eid}")
        standard: list[str] = []
        excluded: list[str] = []
        for kind in STANDARD:
            reason = admission_reason(eid, kind, status, source)
            pin = local.get((eid, "standard", kind), "")
            if bool(reason) == bool(pin):
                raise ValueError(f"Standard exclusion disagrees with receipt: {eid}/{kind}")
            (excluded if reason else standard).append(kind)
            rows.append(
                dict(
                    event_id=eid,
                    scenario_id=eid,
                    origin_utc=origin,
                    scope="standard",
                    pair=kind,
                    status="excluded" if reason else "local",
                    reason=reason,
                    sha256=pin,
                    validation="not_assessed" if reason else "sensitivity_only",
                    public="withheld",
                )
            )
        alternatives: list[str] = []
        for (anchor, scope, kind), pin in sorted(local.items()):
            if anchor != eid or scope == "standard":
                continue
            alternatives.append(kind)
            rows.append(
                dict(
                    event_id=eid,
                    scenario_id=eid,
                    origin_utc=origin,
                    scope=scope,
                    pair=kind,
                    status="local",
                    reason="",
                    sha256=pin,
                    validation="sensitivity_only",
                    public="withheld",
                )
            )
        offline: list[str] = []
        for shock, trial in support["experiments"].items():
            if clocks[shock][0] != eid:
                continue
            if trial["origin_utc"] != clocks[shock][1]:
                raise ValueError(f"Offline shock clock changed: {shock}")
            for meta in trial["fields"].values():
                audit.check(
                    INTERIM / "recovery-support-v1/first" / meta["file"],
                    meta["sha256"],
                    "offline_field",
                )
            for pair in trial["contrasts"]:
                offline.append(f"{shock}/{pair}")
                rows.append(
                    dict(
                        event_id=eid,
                        scenario_id=shock,
                        origin_utc=trial["origin_utc"],
                        scope="offline",
                        pair=pair,
                        status="offline",
                        reason="separate_point_only",
                        sha256=PINS[STORY / "recovery-support-v1/support.json"],
                        validation="unfiltered_model_contrast",
                        public="withheld",
                    )
                )
        counts = event["counts"]
        events.append(
            dict(
                event_id=eid,
                label=event["label"],
                origin_utc=origin,
                latitude=str(event["latitude"]),
                longitude=str(event["longitude"]),
                **display[eid],
                source_screen=status,
                source_disposition=source or "catalog_point_control",
                reported_evidence_sha256=event["arrivals"]["sha256"],
                station_bundle="available" if event["records"] else "absent",
                catalog_identity="exact_event_id_and_utc",
                mixed_block_6min=sources["etopo6"][eid]["state"]
                if eid in sources["etopo6"]
                else "wet",
                fine_start_2min=sources["gebco2"][eid]["state"]
                if eid in sources["gebco2"]
                else "not_screened",
                coastal_4min_screen=coast[eid]["reason"] or "compared"
                if eid in coast
                else "not_assessed",
                finite_fault_inventory=str(eid in finite).lower(),
                offshore_support_only=str(eid in offshore).lower(),
                independent_clocks=";".join(
                    f"{shock}@{time}"
                    for shock, (anchor, time) in sorted(clocks.items())
                    if anchor == eid
                ),
                native_etopo=sources["etopo2"][eid]["state"] if eid in sources["etopo2"] else "wet",
                native_gebco=sources["gebco6"][eid]["state"] if eid in sources["gebco6"] else "wet",
                scenario="full"
                if len(standard) == len(STANDARD)
                else "partial"
                if standard
                else "excluded",
                standard_pairs=";".join(standard),
                unavailable_pairs=";".join(excluded),
                local_alternatives=";".join(alternatives),
                offline_contrasts=";".join(offline),
                local_compare=str(bool(standard or alternatives)).lower(),
                any_calculation=str(bool(standard or alternatives or offline)).lower(),
                reported_ncei=str(counts["ncei_reported"]),
                reported_ntwc=str(counts["ntwc_reported"]),
                validation="historical_accuracy_not_established",
                public_grid_eligibility="withheld",
            )
        )
    if set(models) != set(catalog) - {eid for eid, e in catalog.items() if e["layers"]}:
        raise ValueError("Model screen and catalog cohorts disagree")
    if len(local) != sum(r["status"] == "local" for r in rows):
        raise ValueError("Unmapped comparison payload")
    return events, rows, [audit.files[key] for key in sorted(audit.files)]


def counts(events: list[Entry], comparisons: list[Entry]) -> dict[str, int]:
    result = dict(
        events=len(events),
        standard_pairs=0,
        excluded_standard=0,
        local_alternatives=0,
        offline_contrasts=0,
    )
    for r in comparisons:
        if r["scope"] == "standard":
            result["standard_pairs" if r["status"] == "local" else "excluded_standard"] += 1
        elif r["scope"] == "offline":
            result["offline_contrasts"] += 1
        else:
            result["local_alternatives"] += 1
    result.update(Counter(row["playback"] for row in events))
    result.update(Counter(row["scenario"] for row in events))
    result.update(
        standard_events=sum(e["scenario"] != "excluded" for e in events),
        interactive_events=sum(e["local_compare"] == "true" for e in events),
        calculated_events=sum(e["any_calculation"] == "true" for e in events),
    )
    return result


def build(out: Path) -> None:
    if out.resolve() != out.absolute() or (out.exists() and any(out.iterdir())):
        raise ValueError("Use a fresh output folder")
    events, comparisons, receipts = inventory()
    totals = counts(events, comparisons)
    if totals != dict(
        events=49,
        NOAA_NCEI=8,
        IH_Tsusy=33,
        calculated_FMM=8,
        standard_events=40,
        full=37,
        partial=3,
        excluded=9,
        standard_pairs=154,
        excluded_standard=42,
        local_alternatives=13,
        offline_contrasts=12,
        interactive_events=42,
        calculated_events=46,
    ):
        raise ValueError(f"Inventory changed: {totals}")
    out.mkdir(parents=True, exist_ok=True)
    tables: dict[str, str] = {}
    for key, rows in (("events", events), ("comparisons", comparisons), ("receipts", receipts)):
        path = out / f"{key}.csv"
        with path.open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        tables[path.name] = digest(path)
    modes = Counter(
        row["pair"]
        for row in comparisons
        if row["scope"] == "standard" and row["status"] == "local"
    )
    reasons = Counter(
        row["reason"]
        for row in comparisons
        if row["scope"] == "standard" and row["status"] == "excluded"
    )
    slots = len(events) * len(STANDARD)
    native_count = reasons["native_start_dry_or_missing"]
    mixed_count = reasons["mixed_etopo6_source_block"]
    if (native_count, mixed_count) != (16, 6):
        raise ValueError("Physical exclusions changed")
    fixed = native_count + mixed_count
    result = dict(
        schema_version=1,
        counts=totals,
        standard_slots=slots,
        standard_modes=STANDARD,
        local_standard_by_mode=dict(modes),
        excluded_by_reason=dict(reasons),
        repeated_labels={k: n for k, n in Counter(r["label"] for r in events).items() if n > 1},
        standard_slot_denominator="catalog_event_x_standard_mode",
        alternative_scope="independent_of_standard_slots",
        offline_support="full_common_finite_spherical_area",
        reported_times="separate_catalog_evidence",
        source_attribution="unresolved_for_compound_sequences",
        release_scope="local_comparisons_only",
        offline_scenarios=len({r["scenario_id"] for r in comparisons if r["scope"] == "offline"}),
        offline_catalog_events=len({r["event_id"] for r in comparisons if r["scope"] == "offline"}),
        required_for_90_percent=(slots * 9 + 9) // 10,
        native_start_exclusions=native_count,
        mixed_block_exclusions=mixed_count,
        upper_bound_before_attribution=slots - fixed,
        raw_ih="pinned_receipts_only",
        local_verification=dict(Counter(r["layer"] for r in receipts)),
        tables_sha256=tables,
    )
    with (out / "inventory.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=SUMMARY)
    build(parser.parse_args().out)
