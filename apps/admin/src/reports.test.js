import assert from "node:assert/strict";
import test from "node:test";
import { REASON_LABELS, filtered, summarize, view } from "./pages/reports.js";

const NOW = Date.parse("2026-12-01T12:00:00Z");
const report = (id, reported, at, extra = {}) => ({ id, pair_id: `pair-${id}`, reporter_id: `by-${id}`, reported_id: reported, reason: "spam", note: null, created_at: at, ...extra });

test("counts open, not looked at, the last week, and people reported more than once", () => {
  const s = summarize([
    report("a", "u1", "2026-11-30T10:00:00Z"),
    report("b", "u1", "2026-11-10T10:00:00Z", { review_status: "done" }),
    report("c", "u2", "2026-11-29T10:00:00Z", { review_status: "looking" }),
  ], NOW);
  assert.deepEqual([s.total, s.open, s.unseen, s.lastWeek], [3, 2, 1, 2]);
  assert.deepEqual(s.repeated, [["u1", 2]]);
});

test("open shows new and looking oldest first; done shows only done", () => {
  const reports = [report("new", "u1", "2026-11-30T10:00:00Z"), report("done", "u2", "2026-11-20T10:00:00Z", { review_status: "done" }), report("old", "u3", "2026-11-10T10:00:00Z", { review_status: "looking" })];
  assert.deepEqual(filtered(reports, "open").map((r) => r.id), ["old", "new"]);
  assert.deepEqual(filtered(reports, "done").map((r) => r.id), ["done"]);
  assert.equal(filtered(reports, "all").length, 3);
});

test("the page shows reasons in words, escapes notes, and offers the next step", () => {
  const html = view({ reports: [report("a", "u1", "2026-11-30T10:00:00Z", { reason: "uncomfortable", note: "<b>rude</b>" })] }, NOW);
  assert.ok(html.includes(REASON_LABELS.uncomfortable));
  assert.ok(html.includes("&lt;b&gt;rude&lt;/b&gt;"));
  assert.ok(!html.includes("<b>rude</b>"));
  assert.ok(html.includes('value="looking"') && html.includes('value="done"'));
  const done = view({ reports: [report("a", "u1", "2026-11-30T10:00:00Z", { review_status: "done", review_note: "warned them" })] }, NOW, "done");
  assert.ok(done.includes("warned them") && done.includes('value="new"'));
  assert.ok(view({ reports: [] }, NOW).includes("No reports yet."));
  assert.ok(view({ reports: [report("d", "u1", "2026-11-30T10:00:00Z", { review_status: "done" })] }, NOW).includes("Nothing open."));
});
