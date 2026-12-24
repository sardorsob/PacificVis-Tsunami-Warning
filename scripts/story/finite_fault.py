"""Acquire only the seven reviewed USGS finite-fault products, for local use."""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, cast, override
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.story.finite_fault_formats import (
    DeformationPoint,
    Inversion,
    compare_inversions,
    parse_deformation,
    parse_fsp,
    parse_param,
)

MODELS = Path("artifacts/eda/story/pacific-coverage-v1/models.csv")
MECHANISMS = Path("artifacts/eda/story/tsusy-validation-v1/mechanisms.csv")
MODELS_SHA = "b417abb947a6dcc169971ae21e699c5d27bf51c9be684714bbc4cfc611c060f7"
MECHANISMS_SHA = "930e712e19ab3199beb80e2f5af5eb30fde8ae3d0f468a66ebb3a4111c78786e"
ARCHIVE = Path("data/raw/usgs/screen-v1")
RAW = Path("data/raw/usgs/finite-fault-v1")
OUTPUT = Path("artifacts/eda/story/finite-fault-v1")
EVENTS = (
    "official20010623203314130_33",  # Atico
    "usp000jrsw",  # Hojancha
    "usp000juhz",  # Haida Gwaii
    "usp000fshy",  # Tocopilla
    "usp0007jcu",  # Adak (1996)
    "usp000gs2d",  # Manokwari component
    "usp000h2g9",  # Sola component
)
DISP = "surface_deformation.disp"
PARAM = "basic_inversion.param"
FSP = "complete_inversion.fsp"
FILES = (DISP, PARAM, FSP)
MAX_BYTES = 1_000_000
USGS = "https://earthquake.usgs.gov"
TERMS = "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits"
DATA_RELEASE = "https://doi.org/10.5066/F7MS3QZH"
FGDC_METADATA = (
    "https://www.sciencebase.gov/catalog/file/get/58da9d37e4b0543bf7fdaab3"
    "?f=__disk__30%2F50%2Fd7%2F3050d791436bcd052d02dabfcffd865458cbc08f"
)
METHOD = "https://doi.org/10.1016/j.epsl.2017.04.003"
SUPPLEMENT = "https://ars.els-cdn.com/content/image/1-s2.0-S0012821X17301826-mmc3.docx"
SUCCESSOR = (
    "https://github.com/DOI-USGS/neic-finitefault/blob/"
    "01e309c57b0354cc9dac3d220b46c949ac51c2a6/src/ffm/eventpage_downloads.py#L851-L864"
)


@dataclass(frozen=True)
class Product:
    event_id: str
    label: str
    origin_utc: str
    event_lat: float
    event_lon: float
    archive_sha256: str
    product_id: str
    code: str
    version: int
    segments: int
    reference_lat: float
    reference_lon: float
    alias: str


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    length: int
    publisher_sha256: str
    last_modified_ms: int


def safe_path(root: Path, relative: Path) -> Path:
    """Reject symlinks even when they point inside the checkout."""
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("path outside checkout")
    path = root / relative
    if path.resolve() != root / relative or any(
        (root / Path(*relative.parts[:i])).is_symlink()
        for i in range(1, len(relative.parts) + 1)
    ):
        raise ValueError("symlink in local finite-fault path")
    return path


def rows(path: Path, digest: str) -> list[dict[str, str]]:
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != digest:
        raise ValueError(f"checked-in input digest mismatch: {path.name}")
    return list(csv.DictReader(io.StringIO(payload.decode("utf-8"), newline="")))


def archive_product(
    root: Path, model: dict[str, str], mechanism: dict[str, str]
) -> tuple[Product, dict[str, Asset]]:
    """Match a checksum-pinned archive to independent event and product receipts."""
    eid = model["event_id"]
    if eid not in EVENTS or mechanism["event_id"] != eid:
        raise ValueError("unreviewed event association")
    archive = ARCHIVE / f"{eid}.geojson"
    payload = safe_path(root, archive).read_bytes()
    sidecar = safe_path(root, archive.with_suffix(".geojson.sha256")).read_text(
        encoding="ascii"
    ).strip()
    digest = sha256(payload).hexdigest()
    if digest != sidecar or digest != mechanism["usgs_geojson_sha256"]:
        raise ValueError(f"{eid}: archived metadata SHA-256 mismatch")
    event: dict[str, Any] = json.loads(payload)
    prop = event["properties"]
    aliases = prop["ids"].split(",")
    lon, lat, _ = event["geometry"]["coordinates"]
    origin = datetime.fromisoformat(model["origin_utc"])
    if (
        event["type"] != "Feature"
        or event["geometry"]["type"] != "Point"
        or event["id"] != eid
        or eid not in aliases
        or (lat, lon) != (float(model["latitude"]), float(model["longitude"]))
        or datetime.fromtimestamp(prop["time"] / 1000, UTC) != origin
    ):
        raise ValueError(f"{eid}: archived parent event mismatch")
    products: list[dict[str, Any]] = prop["products"].get("finite-fault", [])
    matches = [item for item in products if item["id"] == mechanism["product_id"]]
    if len(matches) != 1:
        raise ValueError(f"{eid}: reviewed product not uniquely advertised")
    match = matches[0]
    p = match["properties"]
    code, version = match["code"], match["updateTime"]
    alias = p["eventsource"] + p["eventsourcecode"]
    if (
        type(version) is not int
        or version <= 0
        or not re.fullmatch(r"us[a-z0-9]+", code)
        or match["id"] != f"urn:usgs-product:us:finite-fault:{code}:{version}"
        or match["source"] != "us"
        or match["type"] != "finite-fault"
        or match["status"] != "UPDATE"
        or p["review-status"] != "reviewed"
        or alias not in aliases
        or code != alias
        or mechanism["product_code"] != code
        or mechanism["product_source"] != match["source"]
        or mechanism["product_status"] != match["status"]
        or datetime.fromisoformat(p["eventtime"]).date() != origin.date()
        or p["segments"] != mechanism["segments"]
        or not re.fullmatch(r"[1-9][0-9]?", p["segments"])
    ):
        raise ValueError(f"{eid}: reviewed product identity/version mismatch")
    product = Product(
        eid, model["label"], model["origin_utc"], lat, lon, digest, match["id"],
        code, version, int(p["segments"]), float(p["latitude"]), float(p["longitude"]),
        alias,
    )
    return product, {
        name: checked_asset(product, name, match["contents"][name])
        for name in FILES if name in match["contents"]
    }


def checked_asset(product: Product, name: str, metadata: dict[str, Any]) -> Asset:
    """Require the exact HTTPS origin and version-scoped asset path, no URL variants."""
    url = f"{USGS}/product/finite-fault/{product.code}/us/{product.version}/{name}"
    length = metadata["length"]
    modified = metadata["lastModified"]
    if (
        name not in FILES
        or metadata.get("url") != url
        or type(length) is not int
        or not 0 < length <= MAX_BYTES
        or type(modified) is not int
        or modified <= 0
        or modified > product.version
    ):
        raise ValueError(f"{product.event_id}/{name}: unsafe asset metadata")
    digest = "unknown"
    if "sha256" in metadata:
        raw_digest = base64.b64decode(metadata["sha256"], validate=True)
        if len(raw_digest) != 32:
            raise ValueError("invalid publisher SHA-256")
        digest = raw_digest.hex()
    return Asset(name, url, length, digest, modified)


def inventory(root: Path) -> list[tuple[Product, dict[str, Asset]]]:
    """Return the fixed cohort in intake order."""
    models = rows(safe_path(root, MODELS), MODELS_SHA)
    mechanisms = rows(safe_path(root, MECHANISMS), MECHANISMS_SHA)
    result: list[tuple[Product, dict[str, Asset]]] = []
    for eid in EVENTS:
        (model,) = [row for row in models if row["event_id"] == eid]
        (mechanism,) = [
            row for row in mechanisms
            if row["event_id"] == eid and row["product_type"] == "finite-fault"
        ]
        result.append(archive_product(root, model, mechanism))
    return result


class NoRedirect(HTTPRedirectHandler):
    @override
    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def verify_bytes(payload: bytes, asset: Asset) -> str:
    digest = sha256(payload).hexdigest()
    if len(payload) != asset.length:
        raise ValueError("length mismatch")
    if asset.publisher_sha256 != "unknown" and digest != asset.publisher_sha256:
        raise ValueError("publisher SHA-256 mismatch")
    return digest


def fetch(asset: Asset) -> bytes:
    """GET one versioned asset. Refuse compression, redirects, and excess bytes."""
    if asset.name not in FILES or not re.fullmatch(
        rf"{re.escape(USGS)}/product/finite-fault/us[a-z0-9]+/us/[1-9][0-9]*/{re.escape(asset.name)}",
        asset.url,
    ) or not 0 < asset.length <= MAX_BYTES:
        raise ValueError("unsafe request URL or size")
    request = Request(asset.url, headers={"Accept-Encoding": "identity"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        if (
            response.status != 200
            or response.geturl() != asset.url
            or response.headers.get("Content-Encoding", "identity") != "identity"
            or response.headers.get("Content-Length", str(asset.length)) != str(asset.length)
        ):
            raise ValueError("unexpected HTTP response")
        payload: bytes = response.read(asset.length + 1)
    return payload


def atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def recover(
    root: Path, product: Product, asset: Asset, *, download: bool = False
) -> tuple[bytes, dict[str, Any]]:
    """Verify a local asset/receipt pair or obtain a previously missing asset."""
    relative = RAW / product.event_id / str(product.version) / asset.name
    path = safe_path(root, relative)
    receipt_path = safe_path(root, relative.with_suffix(relative.suffix + ".receipt.json"))
    binding: dict[str, Any] = {
        **asdict(asset), "event_id": product.event_id, "product_id": product.product_id,
        "archive_sha256": product.archive_sha256, "local_path": relative.as_posix(),
    }
    if path.exists():
        if path.stat().st_size != asset.length:
            raise ValueError("cached length mismatch")
        payload = path.read_bytes()
        digest = verify_bytes(payload, asset)
        if not receipt_path.is_file():
            raise ValueError("cached payload lacks recovery receipt")
        raw_receipt: Any = json.loads(receipt_path.read_bytes())
        if not isinstance(raw_receipt, dict):
            raise ValueError("invalid cached receipt")
        receipt = cast(dict[str, Any], raw_receipt)
        if not isinstance(receipt.get("retrieved_utc"), str):
            raise ValueError("cached receipt lacks retrieval time")
        timestamp = datetime.fromisoformat(receipt["retrieved_utc"])
        if (
            timestamp.utcoffset() != UTC.utcoffset(None)
            or receipt != {**binding, "sha256": digest, "retrieved_utc": receipt["retrieved_utc"]}
        ):
            raise ValueError("cached receipt mismatch")
        return payload, receipt
    if not download:
        raise FileNotFoundError("asset not retrieved")
    payload = fetch(asset)
    receipt = {
        **binding, "sha256": verify_bytes(payload, asset),
        "retrieved_utc": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    # Commit receipt first. A receipt without a payload never counts as retrieved.
    atomic_write(receipt_path, (json.dumps(receipt, sort_keys=True) + "\n").encode("utf-8"))
    atomic_write(path, payload)
    return payload, receipt


def load_deformation(root: Path, event_id: str) -> list[DeformationPoint]:
    """Return verified native DISP points for relative-displacement sensitivity only."""
    if event_id not in EVENTS:
        raise ValueError("event outside reviewed finite-fault cohort")
    root = root.resolve()
    product, assets = next(item for item in inventory(root) if item[0].event_id == event_id)
    if DISP not in assets:
        raise ValueError("deformation not advertised")
    payload, _ = recover(root, product, assets[DISP])
    return parse_deformation(payload, product.reference_lat, product.reference_lon)


def audit(root: Path, *, download: bool = False) -> bool:
    """Write the full asset denominator, receipts and independent usability findings."""
    manifest: list[dict[str, object]] = []
    comparisons: dict[str, dict[str, object]] = {}
    for product, assets in inventory(root):
        inversions: dict[str, Inversion] = {}
        for name in FILES:
            asset = assets.get(name)
            record: dict[str, object] = {
                **asdict(product), "asset": name, "advertised": asset is not None,
                "retrieved": False, "usable": False, "usable_for": "none",
                "reason": "not advertised", "url": "unknown", "expected_bytes": "unknown",
                "publisher_sha256": "unknown", "last_modified_ms": "unknown",
                "size_bytes": "unknown", "sha256": "unknown", "retrieved_utc": "unknown",
                "local_path": "unknown", "data_rows": "unknown", "columns": "unknown",
                "min_lat_deg": "unknown", "max_lat_deg": "unknown",
                "min_native_lon_deg": "unknown", "max_native_lon_deg": "unknown",
                "min_column6_native": "unknown", "max_column6_native": "unknown",
                "publisher": "U.S. Geological Survey / NEIC", "terms_url": TERMS,
                "project_access": "local_only_no_redistribution",
            }
            manifest.append(record)
            if asset is None:
                continue
            record.update(
                url=asset.url, expected_bytes=asset.length, publisher_sha256=asset.publisher_sha256,
                last_modified_ms=asset.last_modified_ms,
            )
            try:
                payload, receipt = recover(root, product, asset, download=download)
            except HTTPError as exc:
                record["reason"] = f"HTTP status {exc.code} (redirects disabled)"
                continue
            except FileNotFoundError:
                record["reason"] = "asset not retrieved"
                continue
            except OSError as exc:
                record["reason"] = f"retrieval or local I/O failure: {type(exc).__name__}"
                continue
            except ValueError as exc:
                record["reason"] = f"integrity check failed: {exc}"
                continue
            record.update(
                retrieved=True, size_bytes=len(payload), sha256=receipt["sha256"],
                retrieved_utc=receipt["retrieved_utc"], local_path=receipt["local_path"],
            )
            lat, lon, segments = product.reference_lat, product.reference_lon, product.segments
            try:
                if name == DISP:
                    points = parse_deformation(payload, lat, lon)
                    record.update(
                        usable=True, usable_for="relative_column6_sensitivity", reason="passed",
                        data_rows=len(points), columns=6,
                        min_lat_deg=min(p.latitude for p in points),
                        max_lat_deg=max(p.latitude for p in points),
                        min_native_lon_deg=min(p.longitude for p in points),
                        max_native_lon_deg=max(p.longitude for p in points),
                        min_column6_native=min(p.column6_native for p in points),
                        max_column6_native=max(p.column6_native for p in points),
                    )
                else:
                    inversion = (
                        parse_param(payload, segments, lat, lon) if name == PARAM
                        else parse_fsp(payload, segments, lat, lon, product.alias[2:])
                    )
                    inversions[name] = inversion
                    record["data_rows"] = len(inversion.rows)
                    record["columns"] = len(inversion.rows[0])
                    record["reason"] = "paired representation not independently verified"
                    record.update(
                        min_lat_deg=min(r[0] for r in inversion.rows),
                        max_lat_deg=max(r[0] for r in inversion.rows),
                        min_native_lon_deg=min(r[1] for r in inversion.rows),
                        max_native_lon_deg=max(r[1] for r in inversion.rows),
                    )
            except ValueError as exc:
                record["reason"] = f"format check failed: {exc}"
        if PARAM in inversions and FSP in inversions:
            try:
                comparisons[product.event_id] = {
                    "segment_row_counts": inversions[PARAM].counts,
                    **compare_inversions(inversions[PARAM], inversions[FSP]),
                }
                for record in manifest[-len(FILES):]:
                    if record["asset"] != DISP:
                        record.update(
                            usable=True, usable_for="inversion_inventory_and_slip_only",
                            reason=(
                                "counts/slip/rake agree; positions, times and moments "
                                "not interchangeable"
                            ),
                        )
            except ValueError as exc:
                comparisons[product.event_id] = {"hold": str(exc)}
    write_audit(root, manifest, comparisons)
    return all(row["usable"] is True for row in manifest)


def write_audit(
    root: Path, manifest: list[dict[str, object]], comparisons: dict[str, dict[str, object]]
) -> None:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(manifest[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(manifest)
    atomic_write(safe_path(root, OUTPUT / "manifest.csv"), stream.getvalue().encode("utf-8"))
    contract = {
        "schema_version": 1,
        "counts": {s: sum(row[s] is True for row in manifest) for s in (
            "advertised", "retrieved", "usable",
        )},
        "denominator": len(manifest),
        "status_meaning": {
            "advertised": "allowlisted name in the pinned product metadata",
            "retrieved": "bytes and bound recovery receipt locally verified",
            "usable": "scoped internal use only as specified by usable_for, not a release decision",
        },
        "inputs": {MODELS.as_posix(): MODELS_SHA, MECHANISMS.as_posix(): MECHANISMS_SHA},
        "sources": {
            "USGS_finite_fault_products": f"{USGS}/data/finitefault/",
            "USGS_data_release": DATA_RELEASE, "USGS_copyrights_and_credits": TERMS,
            "USGS_data_release_FGDC_access_and_use_constraints": FGDC_METADATA,
            "HAYES_2017_legacy_method": METHOD, "legacy_download_description": SUPPLEMENT,
            "USGS_successor_writer_units_and_axes": SUCCESSOR,
        },
        "rights": (
            "Credit USGS Earthquake Hazards Program/NEIC and Gavin P. Hayes. "
            "USGS release: non-proprietary, provisional revisions possible, no warranty. "
            "Project authorization: local analysis only; no release or redistribution."
        ),
        "deformation": {
            "native_columns": ["longitude_deg", "latitude_deg", "zero_surface_reference",
                               "column4_native", "column5_native", "column6_native"],
            "horizontal_datum": "unknown",
            "vertical_datum": "unknown; static displacement relative to undeflected model surface",
            "unit_evidence": (
                "Headerless files. Exact historical series documents predicted Okada displacement; "
                "successor USGS writer explicitly labels east/north/vertical in metres. "
                "Mapping these legacy columns to east, north and vertical displacement is "
                "provisional; it is not version-specific certification of meaning, units or sign. "
                "Use legacy column 6 only as a relative numeric diagnostic; no amplitude claim."
            ),
            "geometry": (
                "Scattered positions kept verbatim (Adak crosses -180); northernmost row "
                "has an offset longitude axis; do not reshape as a Cartesian grid. No CRS "
                "transform, interpolation, relocation or spatial assignment in this audit."
            ),
        },
        "param": {
            "columns": ["lat_deg", "lon_deg", "depth_km", "slip_cm", "rake_deg",
                        "strike_deg", "dip_deg", "rupture_s", "rise_s", "fall_s", "moment_native"],
            "units_evidence": "segment headers; rowwise slip agrees with explicitly metric FSP",
            "horizontal_datum": "unknown", "vertical_datum": "unknown; model depth",
        },
        "fsp": {
            "columns": ["lat_deg", "lon_deg", "east_km", "north_km", "depth_km",
                        "slip_m", "rake_deg", "rupture_s", "rise_s", "sf_moment_native"],
            "units_evidence": "in-file FSP column and units headers",
            "horizontal_datum": "unknown", "vertical_datum": "unknown; model depth",
        },
        "inversion_pair_comparisons": comparisons,
        "limitations": (
            "One reviewed product anchored to each parent event, not to all earthquakes "
            "in a compound sequence. Static modeled deformation, not observed source, "
            "sea-surface height, tsunami generation or warning time."
        ),
    }
    atomic_write(
        safe_path(root, OUTPUT / "verification.json"),
        (json.dumps(contract, sort_keys=True, indent=2) + "\n").encode("utf-8"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Retrieve missing pinned assets")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    complete = audit(root, download=args.download)
    print(f"USGS finite-fault audit: {OUTPUT.as_posix()}/verification.json")
    if not complete:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
