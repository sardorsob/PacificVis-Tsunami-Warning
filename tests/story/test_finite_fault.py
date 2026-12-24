"""Safety and format regressions for the scoped legacy USGS finite-fault audit."""
from __future__ import annotations

import base64
import io
import json
from dataclasses import replace
from hashlib import sha256
from http.client import HTTPMessage
from pathlib import Path
from urllib.request import Request, build_opener

import pytest

from scripts.story import finite_fault as ff
from scripts.story.finite_fault_formats import (
    compare_inversions,
    parse_deformation,
    parse_fsp,
    parse_param,
)

EVENT = ff.EVENTS[0]
ALIAS = "usp000ah4q"
VERSION = 1539805157990
PRODUCT_ID = f"urn:usgs-product:us:finite-fault:{ALIAS}:{VERSION}"
PRODUCT = ff.Product(
    EVENT, "Atico, Peru", "2001-06-23T20:33:14.130Z", -16.265, -73.641,
    "a" * 64, PRODUCT_ID, ALIAS, VERSION, 1, -16.26, -73.64, ALIAS,
)
URL = f"{ff.USGS}/product/finite-fault/{ALIAS}/us/{VERSION}/{ff.DISP}"
PAYLOAD = b"legacy sample"
EXPECTED = sha256(PAYLOAD).hexdigest()
METADATA = {
    "url": URL,
    "length": len(PAYLOAD),
    "lastModified": VERSION - 1000,
    "sha256": base64.b64encode(bytes.fromhex(EXPECTED)).decode("ascii"),
}
PARAM = b"""#Total number of fault_segments= 1
#Fault_segment = 1 nx(Along-strike)= 1 Dx= 10.00km ny(downdip)= 1 Dy= 12.00km
#Boundary of Fault_segment 1. EQ in cell 1,1. Lon: -73.64 Lat: -16.26
#Lon.  Lat.  Depth
-73.9 -16.2 1.5
-73.9 -16.4 1.5
-73.0 -16.4 6.0
-73.0 -16.2 6.0
-73.9 -16.2 1.5
#Lat. Lon. depth slip rake strike dip t_rup t_ris t_fal mo
-16.20 -73.90 4 150 90 270 20 3 3 2 1.2e24
"""
FSP = b"""% EventTAG: p000ah4qHAYES
% Loc  : LAT = -16.26 LON = -73.64 DEP = 33
% Invs : Ntw = 8  Nsg = 1
% Nsbfs = 1 subfaults
% X,Y,Z coordinates in km; SLIP in m
% if applicable: RAKE in deg, RISE in s, TRUP in s, slip in each TW in m
% LAT LON X==EW Y==NS Z SLIP RAKE TRUP RISE SF_MOMENT
-16.25 -73.90 -1 3 5 1.5 90 7 2 1.2e17
"""


def test_atico_alias_and_version_binding(tmp_path: Path) -> None:
    """Atico is not equal to the product alias, but the parent must list it."""
    parent = {
        "id": EVENT, "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [-73.641, -16.265, 33]},
        "properties": {
            "time": 993328394130, "ids": f",{EVENT},{ALIAS},",
            "products": {"finite-fault": [{
                "id": PRODUCT_ID, "type": "finite-fault", "code": ALIAS,
                "source": "us", "status": "UPDATE", "updateTime": VERSION,
                "properties": {
                    "eventsource": "us", "eventsourcecode": ALIAS[2:],
                    "eventtime": "2001-06-23T00:00:00.000Z", "review-status": "reviewed",
                    "segments": "1", "latitude": "-16.26", "longitude": "-73.64",
                },
                "contents": {ff.DISP: METADATA},
            }]},
        },
    }
    model = {
        "event_id": EVENT, "label": PRODUCT.label, "origin_utc": PRODUCT.origin_utc,
        "latitude": str(PRODUCT.event_lat), "longitude": str(PRODUCT.event_lon),
    }
    mechanism = {
        "event_id": EVENT, "product_id": PRODUCT_ID, "product_code": ALIAS,
        "product_source": "us", "product_status": "UPDATE", "segments": "1",
    }
    path = tmp_path / ff.ARCHIVE / f"{EVENT}.geojson"
    path.parent.mkdir(parents=True)
    receipt = path.with_suffix(".geojson.sha256")

    def pin(data: bytes) -> None:
        digest = sha256(data).hexdigest()
        path.write_bytes(data)
        receipt.write_text(digest, encoding="ascii")
        mechanism["usgs_geojson_sha256"] = digest

    pin(json.dumps(parent).encode("ascii"))
    product, assets = ff.archive_product(tmp_path, model, mechanism)
    assert product.alias == ALIAS != product.event_id
    assert assets[ff.DISP].publisher_sha256 == EXPECTED
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="SHA-256"):
        ff.archive_product(tmp_path, model, mechanism)
    parent["properties"]["ids"] = f",{EVENT},"  # type: ignore[index]
    pin(json.dumps(parent).encode("ascii"))
    with pytest.raises(ValueError, match="product identity"):
        ff.archive_product(tmp_path, model, mechanism)


@pytest.mark.parametrize("new_url", [
    URL.replace("https:", "http:"),
    URL.replace("earthquake.usgs.gov", "earthquake.usgs.gov.evil.example"),
    URL.replace("earthquake.usgs.gov", "earthquake.usgs.gov@evil.example"),
    URL.replace("earthquake.usgs.gov", "earthquake.usgs.gov:443"),
    URL.replace(f"/{VERSION}/", f"/{VERSION + 1}/"),
    URL.replace(f"/{VERSION}/", f"/{VERSION}/../{VERSION}/"),
    URL.replace("surface_deformation.disp", "%73urface_deformation.disp"),
    URL + "?download=1",
    URL + "#file",
])
def test_url_variants_rejected(new_url: str) -> None:
    with pytest.raises(ValueError, match="unsafe"):
        ff.checked_asset(PRODUCT, ff.DISP, {**METADATA, "url": new_url})


def test_redirect_handler_declines_instead_of_following() -> None:
    handler = ff.NoRedirect()
    build_opener(handler)
    headers = HTTPMessage()
    # Test even same-host redirects to other versions are not followed.
    headers["Location"] = URL.replace(str(VERSION), str(VERSION + 1))
    assert handler.http_error_302(
        Request(URL), io.BytesIO(b""), 302, "Found", headers
    ) is None


@pytest.mark.parametrize(
    ("payload", "reason"), [(b"x", "length"), (b"x" * len(PAYLOAD), "SHA-256")]
)
def test_content_integrity_fails_before_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: bytes, reason: str
) -> None:
    asset = ff.checked_asset(PRODUCT, ff.DISP, METADATA)
    def fake_fetch(_: ff.Asset) -> bytes:
        return payload

    monkeypatch.setattr(ff, "fetch", fake_fetch)
    with pytest.raises(ValueError, match=reason):
        ff.recover(tmp_path, PRODUCT, asset, download=True)
    assert not (tmp_path / ff.RAW).exists()


def fake_fetch_valid(_: ff.Asset) -> bytes:
    return PAYLOAD


def test_receipt_recovery_and_tamper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asset = ff.checked_asset(PRODUCT, ff.DISP, METADATA)
    monkeypatch.setattr(ff, "fetch", fake_fetch_valid)
    original = ff.recover(tmp_path, PRODUCT, asset, download=True)
    assert ff.recover(tmp_path, PRODUCT, asset) == original
    relative = ff.RAW / EVENT / str(VERSION) / ff.DISP
    receipt = tmp_path / relative.with_suffix(".disp.receipt.json")
    receipt.write_text("{}", encoding="ascii")
    with pytest.raises(ValueError, match="receipt"):
        ff.recover(tmp_path, PRODUCT, asset)
    receipt.unlink()
    with pytest.raises(ValueError, match="lacks recovery receipt"):
        ff.recover(tmp_path, PRODUCT, asset)


def test_publisher_digest_optional_but_receipt_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    metadata = {key: value for key, value in METADATA.items() if key != "sha256"}
    asset = ff.checked_asset(PRODUCT, ff.DISP, metadata)
    assert asset.publisher_sha256 == "unknown"
    monkeypatch.setattr(ff, "fetch", fake_fetch_valid)
    _, receipt = ff.recover(tmp_path, PRODUCT, asset, download=True)
    assert receipt["sha256"] == EXPECTED
    (tmp_path / receipt["local_path"]).write_bytes(b"x" * len(PAYLOAD))
    with pytest.raises(ValueError, match="receipt mismatch"):
        ff.recover(tmp_path, PRODUCT, asset)


def test_symlink_cache_rejected(tmp_path: Path) -> None:
    asset = ff.checked_asset(PRODUCT, ff.DISP, METADATA)
    path = tmp_path / ff.RAW
    path.parent.mkdir(parents=True)
    other = tmp_path / "unrelated"
    other.mkdir()
    path.symlink_to(other, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        ff.recover(tmp_path, PRODUCT, asset, download=True)


def deformation_fixture() -> bytes:
    lines = [
        f"{-181 + x / 3 + (0.25 if y == 19 else 0)} {49 + y / 3} 0 0 0 0.25"
        for x in range(20) for y in range(20)
    ]
    return "\n".join(lines).encode("ascii")


def test_native_samples_preserve_unwrapped_longitude_and_shift() -> None:
    points = parse_deformation(deformation_fixture(), 52, -178)
    assert len(points) == 400
    assert min(p.longitude for p in points) == -181
    assert len({p.longitude for p in points}) == 40
    assert points[19].longitude == -180.75
    assert points[19].column6_native == 0.25


@pytest.mark.parametrize("change", ["missing", "swapped", "duplicate", "nonfinite", "elevation"])
def test_bad_deformation_rows_fail_closed(change: str) -> None:
    lines = deformation_fixture().splitlines()
    if change == "missing":
        lines.pop()
    elif change == "swapped":
        x, y, *values = lines[0].split()
        lines[0] = b" ".join([y, x, *values])
    elif change == "duplicate":
        lines[1] = lines[0]
    elif change == "nonfinite":
        lines[0] = lines[0].replace(b"0.25", b"nan")
    else:
        lines[0] = lines[0].replace(b" 0 0 0 ", b" 1 0 0 ")
    with pytest.raises(ValueError):
        parse_deformation(b"\n".join(lines), 52, -178)


def test_inversion_scales_and_noninterchangeable_clocks() -> None:
    param = parse_param(PARAM, 1, -16.26, -73.64)
    fsp = parse_fsp(FSP, 1, -16.26, -73.64, ALIAS[2:])
    results = compare_inversions(param, fsp)
    assert results["max_rupture_time_difference_s"] == 4
    assert results["max_lat_or_lon_difference_deg"] == 0.05
    assert results["subfault_moments_differ_over_1_percent"] == 0
    with pytest.raises(ValueError, match="scale"):
        wrong_scale = parse_fsp(FSP.replace(b"5 1.5 90", b"5 150 90"), 1, -16.26, -73.64, ALIAS[2:])
        compare_inversions(param, wrong_scale)


def test_bad_inversion_headers_or_counts_rejected() -> None:
    with pytest.raises(ValueError, match="truncated"):
        parse_param(PARAM.replace(b"strike)= 1", b"strike)= 2"), 1, -16.26, -73.64)
    with pytest.raises(ValueError, match="units"):
        parse_fsp(FSP.replace(b"SLIP in m", b"SLIP in cm"), 1, -16.26, -73.64, ALIAS[2:])
    with pytest.raises(ValueError, match="count"):
        parse_fsp(FSP.replace(b"1 subfaults", b"2 subfaults"), 1, -16.26, -73.64, ALIAS[2:])


def test_asset_statuses_are_distinct(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asset = ff.checked_asset(PRODUCT, ff.DISP, METADATA)
    def fake_inventory(_: Path) -> list[tuple[ff.Product, dict[str, ff.Asset]]]:
        param = replace(asset, name=ff.PARAM, url=URL.replace(ff.DISP, ff.PARAM))
        return [(PRODUCT, {ff.DISP: asset, ff.PARAM: param})]

    monkeypatch.setattr(ff, "inventory", fake_inventory)

    def fake_recovery(_: Path, __: ff.Product, a: ff.Asset, *, download: bool = False) -> tuple[
        bytes, dict[str, object]
    ]:
        assert not download
        if a.name == ff.PARAM:
            raise FileNotFoundError
        return b"invalid file format", {
            "sha256": EXPECTED, "retrieved_utc": "unknown", "local_path": "unknown",
        }

    monkeypatch.setattr(ff, "recover", fake_recovery)
    assert not ff.audit(tmp_path)
    report = json.loads((tmp_path / ff.OUTPUT / "verification.json").read_bytes())
    assert report["denominator"] == 3
    assert report["counts"] == {"advertised": 2, "retrieved": 1, "usable": 0}
