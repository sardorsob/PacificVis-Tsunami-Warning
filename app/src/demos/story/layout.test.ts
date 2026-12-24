import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { columnRight, layoutFor } from "../layout";
import { placeBLens } from "./lensMath";

/** The Night stylesheet, for the rules a render test cannot see. */
const css = readFileSync(new URL("./style.css", import.meta.url), "utf8");

describe("geographic placement of B", () => {
  it("distinguishes a visible marker from a covered one when the aperture does not fit", () => {
    const place = (x: number, y: number) => placeBLens([x, y], [700, 500], [400, 250], 100, 70, 800, 600,
      [{ left: 100, right: 220, top: 100, bottom: 400 }]);
    expect(place(580, 250)).toEqual({ center: [580, 250], mode: "anchored" });
    expect(place(560, 250)).toEqual({ center: [700, 500], mode: "linked" });
    expect(place(480, 250).mode).toBe("hidden"); // Inside A.
    expect(place(250, 250).mode).toBe("linked"); // Marker visible, full aperture crosses card.
    expect(place(200, 250).mode).toBe("hidden"); // Marker behind card.
    expect(place(801, 250).mode).toBe("offscreen");
  });
});
describe("stylesheet rules", () => {
  it("sets an explicit touch height for WebKit's native pickers", () => {
    expect(css.slice(css.indexOf("@media (pointer:coarse)"))).toMatch(/\.story select\{height:44px/);
  });
  it("gives the card's source link a 44 px hit area on touch screens (L12)", () => {
    const coarse = css.slice(css.indexOf("@media (pointer:coarse)"));
    expect(coarse).toMatch(/\.story-card__source a\{[^}]*display:inline-flex[^}]*min-height:44px/);
  });
  it("holds the sheet header in place, opaque, and keeps a scrolling wide card's identity in view (L10, L11)", () => {
    expect(css).toMatch(/\.story-sheet__top\{[^}]*position:sticky;top:0;[^}]*background:var\(--story-ocean\)/);
    expect(css).toMatch(/\.story--wide \.story-arm--card \.story-card__head\{position:sticky;[^}]*background:var\(--story-ocean\)/);
  });
  it("sticks both headers flush to their scroller's top edge, with no strip above them for content to show through (Checker round 1, P3)", () => {
    // A sticky inset counts from the scroller's content edge (measured: the sheet header stuck 9 px low, under 1 px border + 8 px padding). The sheet has no
    // top padding; the card arm keeps its 10 px, so its header's inset is −10 px.
    expect(css).toMatch(/\.story-sheet\{[^}]*padding:0 12px 16px/);
    expect(css).toMatch(/\.story-sheet__top\{[^}]*position:sticky;top:0;[^}]*margin:0 -12px 8px/);
    expect(css).toMatch(/\.story--wide \.story-arm--card \.story-card__head\{position:sticky;top:-10px;/);
  });
  it("sets no text below the 12 px floor, through one type-scale token; only the non-essential map labels stay smaller (L07)", () => {
    expect(css).toMatch(/\.story\{[^}]*--story-fs-min:calc\(12px\*var\(--ui,1\)\)/);
    const evidence = readFileSync(new URL("../evidence/style.css", import.meta.url), "utf8");
    const below = [...`${css}\n${evidence}`.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].flatMap(([, selector, body]) =>
      [...body.matchAll(/font(?:-size)?:[^;}]*?(\d+(?:\.\d+)?)px/g)].filter(m => Number(m[1]) < 12).map(m => `${selector.trim()} ${m[1]}px`));
    // Map labels (station and origin names on the map) repeat what the headings, selectors and lens title already say.
    expect(below).toEqual([".story-label 11px"]);
  });
});

// Slider width left inside the clock control after the play button, readout, gaps and padding.
// Two lines of station name + three subtitle lines on small phones (2 × 22 + 3 × 18.2).
const PLAY = 44, READOUT = 170, GAPS = 24, PAD = 24, TITLE_H = { narrow: 99, side: 77, wide: 65 };
const VIEWPORTS: [number, number, "wide" | "side" | "narrow"][] = [
  [320, 451, "narrow"], [320, 568, "narrow"], [360, 640, "narrow"], [390, 844, "narrow"],
  [568, 320, "side"], [667, 375, "side"], [768, 1024, "side"], [1024, 768, "side"],
  [1280, 700, "wide"], [1280, 720, "wide"], [1280, 800, "wide"], [1440, 900, "wide"], [1920, 1080, "wide"],
];

describe("story layout tiers", () => {
  it.each(VIEWPORTS)("%i×%i uses the %s tier", (w, h, mode) => expect(layoutFor(w, h).mode).toBe(mode));

  it.each(VIEWPORTS)("%i×%i keeps every panel on screen and the slider usable", (w, h) => {
    const L = layoutFor(w, h);
    const lensRight = L.mode === "side" ? w - L.sheet!.width - 8 : w;
    expect(L.cx - L.r).toBeGreaterThanOrEqual(0);
    expect(L.cx + L.r).toBeLessThanOrEqual(lensRight);
    expect(L.cy - L.r).toBeGreaterThanOrEqual(0);
    // The title is bottom-anchored above the lens: wrapped names and subtitles still fit inside the map area,
    // and on phones clear of the zoom buttons (top-right, 54 px wide + 8 px gap + 4 px).
    expect(L.titleBottom - TITLE_H[L.mode] * L.ui).toBeGreaterThanOrEqual(0);
    expect(L.titleBottom).toBeLessThanOrEqual(L.cy - L.r);
    expect(L.cx - L.titleW / 2).toBeGreaterThanOrEqual(0);
    expect(L.cx + L.titleW / 2).toBeLessThanOrEqual(L.mode === "narrow" ? w - 66 : lensRight);
    expect(L.bSlot[0] + L.bR).toBeLessThanOrEqual(lensRight);
    expect(Math.hypot(L.bSlot[0] - L.cx, L.bSlot[1] - L.cy)).toBeGreaterThanOrEqual(L.r + L.bR);
    if (L.mode !== "wide") expect(L.bSlot[1] + L.bR + 16).toBeLessThanOrEqual(h); // B lens and its caption stay on screen
    // The zoom buttons (measured 54 × 144 px: "Reset" sets the width) never cover a lens: side = bottom-left 12 px, narrow = top-right 8 px.
    const zoom = L.mode === "side" ? [12, h - 156, 66, h - 12] : L.mode === "narrow" ? [w - 62, 8, w - 8, 152] : null;
    const clear = ([x, y]: [number, number], r: number) => !zoom || x + r <= zoom[0] || x - r >= zoom[2] || y + r <= zoom[1] || y - r >= zoom[3];
    expect(clear([L.cx, L.cy], L.r)).toBe(true);
    expect(clear(L.bSlot, L.bR)).toBe(true);
    if (L.mode === "wide") {
      expect(L.record.left).toBeGreaterThanOrEqual(columnRight(L.ui) + 8);   // never under the column
      expect(L.support.left + L.aw).toBeLessThanOrEqual(w - 8);              // never off the right edge
      expect(L.bar!.width - (PLAY + READOUT + GAPS + PAD) * L.ui).toBeGreaterThanOrEqual(240);
      // The read arm stops above the clock bar (14 + 78 px, 8 px gap) and scrolls past that; it keeps room for its heading and a few lines.
      expect(L.read.top + L.read.maxHeight!).toBeLessThanOrEqual(h - 100 * L.ui);
      expect(L.read.maxHeight).toBeGreaterThanOrEqual(120 * L.ui);
      expect(L.armBottom - L.record.top).toBeGreaterThanOrEqual(240 * L.ui);  // the side arms keep a usable band
      expect(L.read.left).toBeGreaterThanOrEqual(L.record.left + L.aw + 12);       // a gutter, not a seam, between the arms
      expect(L.read.left + L.read.width).toBeLessThanOrEqual(L.support.left - 12);
      expect(L.read.left + L.read.width / 2).toBeCloseTo(L.cx);
      // clear of the top-right panel: its bottom is at 172 px with Compare on (measured at 1280×800 and 1440×900), + 8 px
      expect(L.record.top).toBeGreaterThanOrEqual(180 * L.ui);
      // The top-right panel (views and the event select) stays clear of the lens title (8 px), and at 1440 is wide enough for the four views on one row.
      expect(w - 14 - L.panel!).toBeGreaterThanOrEqual(L.cx + L.titleW / 2 + 8);
      if (w >= 1440) expect(L.panel).toBeGreaterThanOrEqual(330 * L.ui);
      // Arms (and Station lens's wider cards) end above the clock bar, and above the zoom buttons (bottom-right, 54 × 144 px)
      // whenever the right arm reaches over them.
      for (const A of [L, layoutFor(w, h, 420)]) {
        expect(A.armBottom).toBeLessThanOrEqual(h - 100 * A.ui - 16);
        if (A.support.left + A.aw > w - 16 - 54) expect(A.armBottom).toBeLessThanOrEqual(h - 16 - 144 - 8);
      }
    } else {
      const sheet = L.mode === "side" ? L.sheet!.width : w;
      expect(sheet - PAD - PLAY - 12).toBeGreaterThanOrEqual(240);
    }
  });
});

describe("the top-right panel and the right arm never overlap (Checker round 1, P1)", () => {
  // StoryView measures the panel's real bottom and passes it in. Estimates: Story with Compare at 1280 wraps the four views onto two rows, then the
  // event row, the Compare row and a three-line note (about 252 px); Station lens is shorter (about 154 px). 280 leaves room for a longer event name.
  const WIDE: [number, number][] = [[1280, 700], [1280, 800], [1440, 900], [1920, 1080]];
  it.each(WIDE)("%i×%i starts the right arm 8 px below the measured panel and keeps it a usable band", (w, h) => {
    for (const armMax of [330, 420]) for (const bottom of [172, 260, 280]) {
      const ui = layoutFor(w, h).ui, L = layoutFor(w, h, armMax, bottom * ui), panel = { left: w - 14 - L.panel!, bottom: bottom * ui };
      const clear = L.support.left + L.aw <= panel.left || L.support.top >= panel.bottom + 8;
      expect(clear, `${w}×${h}, arm ${armMax}, panel bottom ${panel.bottom}`).toBe(true);
      expect(L.armBottom - L.support.top).toBeGreaterThanOrEqual(240 * L.ui);
    }
  });
  it("keeps today's geometry until the panel is measured (server render, first paint), and below a short panel", () => {
    for (const [w, h] of WIDE) {
      expect(layoutFor(w, h, 330, 0)).toEqual(layoutFor(w, h));
      expect(layoutFor(w, h, 330, 120).support.top).toBe(layoutFor(w, h).support.top);   // the arm already clears a short panel
      const aligned = layoutFor(w, h, 330, 280 * layoutFor(w, h).ui);
      expect(aligned.record.top).toBe(aligned.support.top); // paired evidence headings share a line, even when controls wrap
    }
  });
  it("has no top-right panel in the side and narrow tiers (1024×768, phones): the controls sit in the sheet", () => {
    for (const [w, h] of [[1024, 768], [768, 1024], [390, 844]]) expect(layoutFor(w, h, 330, 300).panel).toBeUndefined();
  });
});

describe("large screens and aligned arms", () => {
  it("scale the stage gently from 1440 to 1920 wide (and only as far as the height allows)", () => {
    expect(layoutFor(1440, 900).ui).toBe(1);
    expect(layoutFor(1920, 1080).ui).toBeCloseTo(1.25);
    expect(layoutFor(2560, 1440).ui).toBe(1.25);
    expect(layoutFor(1920, 900).ui).toBe(1);
    expect(layoutFor(1920, 1080).r).toBeCloseTo(135);
    expect(layoutFor(390, 844).ui).toBe(1);
  });
  it("widen the Station lens cards into the room left at 1440 and above, still clear of the column and the edge", () => {
    expect(layoutFor(1280, 800, 420).aw).toBeCloseTo(322);
    expect(layoutFor(1440, 900, 420).aw).toBeCloseTo(402);
    expect(layoutFor(1440, 900).aw).toBe(330);
    for (const [w, h, mode] of VIEWPORTS) {
      if (mode !== "wide") continue;
      const L = layoutFor(w, h, 420);
      expect(L.record.left).toBeGreaterThanOrEqual(columnRight(L.ui) + 8);
      expect(L.support.left + L.aw).toBeLessThanOrEqual(w - 8);
    }
  });
});

describe("comparison aperture fit", () => {
  it.each(VIEWPORTS)("%i×%i fits a primary aperture and a smaller inset around fixed centers", (w, h, mode) => {
    const L = layoutFor(w, h, 330, 190);
    const fit = layoutFor(w, h, 330, 190, true);
    expect(fit.r).toBeGreaterThan(fit.bR);
    expect([fit.cx, fit.cy]).toEqual([L.cx, L.cy]);
    const right = mode === "side" ? w - L.sheet!.width - 8 : w;
    const bottom = mode === "narrow" ? h * 0.46 : mode === "wide" ? h - 100 * L.ui : h;
    const [bx, by] = fit.bSlot;
    expect(Math.hypot(bx - L.cx, by - L.cy)).toBeGreaterThan(fit.r + fit.bR + 4);
    expect(bx + fit.bR).toBeLessThan(right);
    // B's baseline is 16 px below its rim. Allow for descenders, stroke and the Arcade sheet's 7 px shadow.
    const sheetTop = mode === "narrow" ? bottom - 7 : bottom;
    expect(Math.max(L.cy + fit.r, by + fit.bR + 22)).toBeLessThan(sheetTop);
    if (mode === "wide") {
      expect(fit.bArmBottom).toBeLessThan(by - fit.bR - 8);
      expect(fit.bArmBottom! - L.support.top).toBeGreaterThanOrEqual(200);
    }
    if (mode === "narrow") {
      const zoomBottom = 8 + 3 * 44 + 2 * (h <= 470 ? 1 : 6) + 8;
      expect(by - fit.bR).toBeGreaterThanOrEqual(zoomBottom);
      const captionLeft = bx + fit.bR - 104;
      expect(Math.hypot(captionLeft - L.cx, by + fit.bR + 4 - L.cy)).toBeGreaterThan(fit.r + 4);
    }
    if (mode === "side") expect(bx - fit.bR).toBeGreaterThan(66);
  });
});
