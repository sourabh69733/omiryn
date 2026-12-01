import assert from "node:assert/strict";
import test from "node:test";
import { REASON_LABELS, summarize, view } from "./pages/reports.js";

const NOW = Date.parse("2026-12-01T12:00:00Z");
const report = (id, reported, at, extra = {}) => ({ id, pair_id: `pair-${id}`, reporter_id: `by-${id}`, reported_id: reported, reason: "spam", note: null, created_at: at, ...extra });

test("counts all reports, the last week, and people reported more than once", () => {
  const s = summarize([
    report("a", "u1", "2026-11-30T10:00:00Z"),
    report("b", "u1", "2026-11-10T10:00:00Z"),
    report("c", "u2", "2026-11-29T10:00:00Z"),
  ], NOW);
  assert.equal(s.total, 3);
  assert.equal(s.lastWeek, 2);
  assert.deepEqual(s.repeated, [["u1", 2]]);
});

test("the page shows reasons in words, escapes notes, and says when there are none", () => {
  const html = view({ reports: [report("a", "u1", "2026-11-30T10:00:00Z", { reason: "uncomfortable", note: "<b>rude</b>" })] }, NOW);
  assert.ok(html.includes(REASON_LABELS.uncomfortable));
  assert.ok(html.includes("&lt;b&gt;rude&lt;/b&gt;"));
  assert.ok(!html.includes("<b>rude</b>"));
  assert.ok(view({ reports: [] }, NOW).includes("No reports yet."));
});
