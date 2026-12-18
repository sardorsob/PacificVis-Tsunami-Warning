# Contour coverage audit · 16 December 2026

[Findings, limitations, sources and decisions](../../../eda/story/contour-coverage/2026-12-16__1704__contour-coverage__84125d5/report.md).

Run from the audit checkout with its project Python environment, no -O. Set SOURCE to the root containing the original immutable scientific caches. New research inputs are local to the audit checkout; HTTP receipts record public addresses, 200 responses and hashes, not reuse permission. No provider queries are made on replay. Preserve the reviewed JPEG receipts; use a fresh directory for changed bytes. The recovery table includes manually reviewed directory leads and provisional OCR text, not newly adjudicated event identities.

```sh
AUDIT=artifacts/eda/story/contour-coverage/2026-12-16__1704__contour-coverage__84125d5
RUN=artifacts/logs/runs/2026-12-16__1704__contour-coverage__84125d5
python scripts/story/audit_contour_coverage.py --source-root "$SOURCE" --output "$AUDIT/coverage.csv"
python scripts/story/audit_contour_distance_spread.py --source-root "$SOURCE" --output "$AUDIT/spread.csv"
python "$RUN/verify.py"
python "$RUN/recovery.py" "$SOURCE"
python "$RUN/wake.py"
```

Compare outputs.json SHA-256 digests. Historical input bytes are required, including 24 NTWC JPEGs and two new CO-OPS JSON files. NCEI snapshot only; no live refresh. The published-link screen is a reviewed allowlist, not automated discovery. No study holdout outcomes used. No reconstructed time grid or new app data.
