"""Compare pinned IH-Tsusy and archived USGS source metadata, not observed rupture."""

import argparse
import csv
import io
import json
import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from typing import cast

from scripts.story.screen_pacific_observations import checked_bytes
from scripts.story.screen_tsusy import RAW, ROOT, STORY
from scripts.story.validate_tsusy_sources import MOMENT_TENSOR

SOURCES = "artifacts/eda/story/tsusy-validation-v1/sources.csv"
SOURCES_SHA = "e5404d0462f2224f7fe638ed8d3f94646089c111d862bcbd6f2d9f8b7bb48a5c"
# SHA-256 of the ordered lines '<event_id> <archived GeoJSON digest>\n'.
USGS_RECEIPTS_SHA = "bea22c6342ae5a36f8a3c16a4eb7b85bf7d5afdaadf08b91bb6a3606e586b2ed"
ANGLES = ("strike", "dip", "rake")
KINDS = ("moment-tensor", "finite-fault")


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, Decimal | str | int):
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _difference(a: Decimal, b: Decimal, angular: bool) -> Decimal:
    delta = abs(a - b)
    if angular:
        delta %= 360
        delta = min(delta, 360 - delta)
    return delta


def _raw(value: object) -> str:
    return "" if value is None else str(value)


def _exact(
    fields: tuple[str, ...],
    ih: Mapping[str, object],
    usgs: Mapping[str, object],
    prefix: str,
    angular_wrap: bool = False,
) -> str:
    equal: list[bool] = []
    for key in fields:
        a, b = _decimal(ih.get(key)), _decimal(usgs.get(prefix + key))
        if a is None or b is None:
            return ""
        equal.append(_difference(a, b, True) == 0 if angular_wrap and key != "dip" else a == b)
    return json.dumps(all(equal))


def compare_product(
    kind: str, ih: Mapping[str, object], usgs: Mapping[str, object]
) -> dict[str, str]:
    """Compare one product, using exact decimal equality and no cross-product plane matching."""
    row = {f"ih_{key}": _raw(ih.get(key)) for key in (*MOMENT_TENSOR, *ANGLES)}
    row.update({f"usgs_tensor_{key}": "" for key in MOMENT_TENSOR})
    row.update({f"usgs_plane{n}_{key}": "" for n in (1, 2) for key in ANGLES})
    row.update({f"model_{key}{suffix}": "" for key in ANGLES for suffix in ("", "_abs_diff_deg")})
    row.update(
        tensor_exact="",
        plane1_exact="",
        plane2_exact="",
        exact_tensor_and_planes="",
        plane1_mod360_exact="",
        plane2_mod360_exact="",
        exact_tensor_and_planes_mod360="",
        segments="",
        segment_properties_json="",
    )
    if kind == "moment-tensor":
        row.update({f"usgs_tensor_{key}": _raw(usgs.get(f"tensor-{key}")) for key in MOMENT_TENSOR})
        row["tensor_exact"] = _exact(MOMENT_TENSOR, ih, usgs, "tensor-")
        for n in (1, 2):
            prefix = f"nodal-plane-{n}-"
            row.update({f"usgs_plane{n}_{key}": _raw(usgs.get(prefix + key)) for key in ANGLES})
            row[f"plane{n}_exact"] = _exact(ANGLES, ih, usgs, prefix)
            row[f"plane{n}_mod360_exact"] = _exact(ANGLES, ih, usgs, prefix, angular_wrap=True)
        if row["tensor_exact"] == "true":
            row["exact_tensor_and_planes"] = " ".join(
                str(n) for n in (1, 2) if row[f"plane{n}_exact"] == "true"
            )
            row["exact_tensor_and_planes_mod360"] = " ".join(
                str(n) for n in (1, 2) if row[f"plane{n}_mod360_exact"] == "true"
            )
    elif kind == "finite-fault":
        row["segments"] = _raw(usgs.get("segments"))
        row["segment_properties_json"] = json.dumps(
            {k: _raw(v) for k, v in usgs.items() if re.fullmatch(r"segment-\d+-.+", k)},
            sort_keys=True,
            separators=(",", ":"),
        )
        for key in ANGLES:
            raw = usgs.get(f"model-{key}")
            row[f"model_{key}"] = _raw(raw)
            a, b = _decimal(ih.get(key)), _decimal(raw)
            if a is not None and b is not None:
                row[f"model_{key}_abs_diff_deg"] = str(_difference(a, b, key != "dip"))
    else:
        raise ValueError(f"unsupported USGS product type: {kind}")
    return row


def _sidecar(usgs: Path, eid: str) -> str:
    name = f"{eid}.geojson.sha256"
    path = usgs / name
    if path.resolve() != usgs.resolve() / name:
        raise ValueError(f"{eid}: redirected receipt")
    digest = path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"{eid}: invalid archived checksum")
    return digest


def _ih_catalog(raw: Path, receipt: Mapping[str, str]) -> dict[str, object]:
    payload = checked_bytes(
        raw, receipt["catalog_file"], receipt["catalog_sha256"], int(receipt["catalog_size"])
    )
    entries = cast(list[dict[str, object]], json.loads(payload, parse_float=Decimal))
    eid = receipt["event_id"]
    matches = [e for e in entries if e.get("usgsId") == eid]
    if (
        len(matches) != 1
        or matches[0].get("usgsDateTime") != receipt["catalog_origin_madrid_local"]
    ):
        raise ValueError(f"{eid}: IH receipt identity mismatch")
    ih = matches[0]
    for key in (*MOMENT_TENSOR, *ANGLES):
        number = _decimal(ih.get(key))
        if number is None or number != _decimal(receipt.get(f"catalog_{key}")):
            raise ValueError(f"{eid}: missing or mismatched IH {key}")
    return ih


def audit(root: Path, usgs: Path, raw: Path, output: Path) -> None:
    """Verify receipts and write all archived products for the exact 33-event denominator."""
    source_bytes = checked_bytes(root, SOURCES, SOURCES_SHA)
    receipts = list(csv.DictReader(io.StringIO(source_bytes.decode("utf-8"))))
    ids = [r["event_id"] for r in receipts]
    if (
        len(ids) != 33
        or len(set(ids)) != 33
        or not all(re.fullmatch(r"[a-z0-9_]+", e) for e in ids)
    ):
        raise ValueError("unexpected mechanism cohort")
    digests = {eid: _sidecar(usgs, eid) for eid in ids}
    receipt_table = "".join(f"{eid} {digests[eid]}\n" for eid in ids)
    if sha256(receipt_table.encode("ascii")).hexdigest() != USGS_RECEIPTS_SHA:
        raise ValueError("changed USGS receipt set")
    rows: list[dict[str, str]] = []
    for receipt in receipts:
        eid = receipt["event_id"]
        ih = _ih_catalog(raw, receipt)
        payload = checked_bytes(usgs, f"{eid}.geojson", digests[eid])
        event = cast(dict[str, object], json.loads(payload, parse_float=Decimal))
        prop = cast(dict[str, object], event["properties"])
        aliases = prop.get("ids")
        if event.get("id") != eid or not isinstance(aliases, str) or eid not in aliases.split(","):
            raise ValueError(f"{eid}: USGS archive identity mismatch")
        products = cast(dict[str, list[dict[str, object]]], prop["products"])
        seen: set[str] = set()
        for kind in KINDS:
            for product in products.get(kind, []):
                pid, status = product.get("id"), product.get("status")
                if (
                    not isinstance(pid, str)
                    or not pid
                    or pid in seen
                    or not isinstance(status, str)
                ):
                    raise ValueError(f"{eid}: missing or duplicate product identity/status")
                seen.add(pid)
                metadata = cast(dict[str, object], product["properties"])
                row = dict(
                    event_id=eid,
                    product_type=kind,
                    product_id=pid,
                    product_status=status,
                    product_source=_raw(product.get("source")),
                    product_code=_raw(product.get("code")),
                    sources_sha256=SOURCES_SHA,
                    catalog_sha256=receipt["catalog_sha256"],
                    usgs_geojson_sha256=digests[eid],
                    usgs_receipt_set_sha256=USGS_RECEIPTS_SHA,
                )
                row.update(compare_product(kind, ih, metadata))
                rows.append(row)
        if not seen:
            raise ValueError(f"{eid}: no archived mechanism products")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Compare only local archives, requiring the path to the retained USGS receipts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usgs", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--output", type=Path, default=STORY / "tsusy-validation-v1/mechanisms.csv")
    args = parser.parse_args()
    audit(ROOT, args.usgs, args.raw, args.output)


if __name__ == "__main__":
    main()
