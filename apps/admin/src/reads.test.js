import assert from "node:assert/strict";
import test from "node:test";
import { view } from "./pages/reads.js";

const day = (date, extra = {}) => ({ date, upload_reads: 0, try_reads: 0, failed: 0, cost_usd: 0, tries: 0, refused: 0, kept: 0, ...extra });

test("the reads page shows reads, cost per read, kept share and limits", () => {
  const html = view({
    days: 7,
    totals: { reads: 3, upload_reads: 1, try_reads: 2, failed: 1, cost_usd: 0.07, cost_per_read_usd: 0.0233, tries: 2, refused: 1, kept: 1, kept_share: 0.5, avg_latency_ms: 1000 },
    daily: [day("2026-11-30"), day("2026-12-01", { upload_reads: 1, try_reads: 2, failed: 1, cost_usd: 0.07, tries: 2, refused: 1, kept: 1 })],
    models: [{ model: "<claude>", calls: 3, cost_usd: 0.07 }],
    limits: { daily: 100, per_address: 3 },
  });
  assert.match(html, /1 from uploads · 2 on the try page/);
  assert.match(html, /50%/);
  assert.match(html, /1 of 2 tries/);
  assert.match(html, /100 a day for everyone, 3 per person/);
  assert.ok(html.includes("&lt;claude&gt;") && !html.includes("<claude>"));
});

test("with no reads the page says so instead of showing empty numbers", () => {
  const html = view({ days: 30, totals: { reads: 0, tries: 0, kept: 0, kept_share: null, cost_per_read_usd: null, avg_latency_ms: null }, daily: [], models: [], limits: { daily: 100, per_address: 3 } });
  assert.match(html, /no reads yet/);
  assert.match(html, /No reads in this period/);
});
