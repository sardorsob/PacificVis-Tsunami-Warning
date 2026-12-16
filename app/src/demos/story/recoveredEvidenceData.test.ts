import { describe, expect, it } from "vitest";
import { recoveredEvidence } from "./recoveredEvidenceData";
import release from "../../../../artifacts/releases/story-recovered-evidence-v1.json";

describe("reviewed archive supplement", () => {
  it.each([false, undefined])("withholds a release unless permission is true (%s)", flag => {
    const key = "jma_reported_hour_bins_display_allowed";
    const original = Reflect.get(release, key);
    try {
      Reflect.set(release, key, flag);
      expect(recoveredEvidence("usp0008mdk")).toBeUndefined();
    } finally {
      Reflect.set(release, key, original);
    }
  });
  it("keeps JMA times when there are no qualifying NOAA series", () => {
    const record = recoveredEvidence("usp0008mdk")!;
    expect(record.coastal).toEqual([0, 0]);
    expect(record.jma.bins.reduce((n, v) => n + v, 0)).toBe(7);
    expect(record.jma.bins[4]).toBeGreaterThan(0);
    expect(record.jma.excluded).toBe(3);
  });

  it("does not convert an out-of-range bulletin or unscreened event to zero reports", () => {
    expect(recoveredEvidence("usp0007jcu")?.jma.match).toBe("outside_1997_2022");
    for (const id of ["official20110311054624120_30", "unknown", "__proto__", "constructor"])
      expect(recoveredEvidence(id)).toBeUndefined();
  });
});
