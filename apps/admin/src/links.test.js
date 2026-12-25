import assert from "node:assert/strict";
import test from "node:test";
import { view } from "./pages/links.js";

const share = (value, of, passMark) => ({ value, of, share: of ? value / of : null, pass_mark: passMark, passed: of ? value / of >= passMark : null });
const day = (date, extra = {}) => ({ date, opens: 0, questions: 0, answered: 0, partial: 0, talk: 0, fallback: 0, failed: 0, limited: 0, cost_usd: 0, ...extra });

test("the links page shows the counts and where each test number stands", () => {
  const html = view({
    days: 30,
    totals: { owners_with_card: 4, owners_with_link: 3, links_running: 5, links_made: 6, visitors: 40, visitors_asked: 20, visitors_passed_on: 4, questions: 60, answered: 40, partial: 5, talk: 0, fallback: 15, failed: 2, flagged: 2, cost_usd: 0.012, cost_per_question_usd: 0.0002, model_calls: 110, opens: 55, inbox_open: 1, inbox_answered: 2, inbox_dismissed: 1 },
    test: {
      owners_shared: { value: 2, of: 3, at_least: 3 },
      visitors_ask: share(20, 40, 0.4),
      leaks: { value: 2 },
      answers_accepted: share(43, 45, 0.9),
      next_step: share(4, 20, 0.3),
      get_own: share(6, 40, 0.1),
      cost_per_owner_usd: 0.004,
    },
    daily: [day("2026-12-08"), day("2026-12-09", { opens: 55, questions: 60, answered: 40, partial: 5, fallback: 15, failed: 2, cost_usd: 0.012 })],
  });
  assert.match(html, /3 have made a link/);
  assert.match(html, /40 answered · 5 in part · 15 not answered · 2 failed on our side/);
  assert.match(html, /Owners with 3 or more visitor chats/);
  assert.match(html, /50%.*\(20 of 40\)/s);
  assert.match(html, /40% or more/);
  // Asking passes, the next step does not, and two marked answers fail the zero mark.
  assert.equal((html.match(/pill good/g) || []).length, 3);
  assert.equal((html.match(/pill bad/g) || []).length, 2);
  assert.match(html, /No card line, question, answer or name is shown here/);
});

test("with no use the page says so and makes up no shares", () => {
  const html = view({
    days: 7,
    totals: { owners_with_card: 0, owners_with_link: 0, links_running: 0, links_made: 0, visitors: 0, questions: 0, cost_usd: 0, cost_per_question_usd: null },
    test: { owners_shared: { value: 0, of: 0, at_least: 3 }, visitors_ask: share(0, 0, 0.4), leaks: { value: 0 }, answers_accepted: share(0, 0, 0.9), next_step: share(0, 0, 0.3), get_own: share(0, 0, 0.1), cost_per_owner_usd: null },
    daily: [],
  });
  assert.match(html, /No link has been made or opened in this period/);
  assert.match(html, /no questions yet/);
  assert.doesNotMatch(html, /pill (ok|bad)/);
  assert.doesNotMatch(html, /NaN|undefined/);
});
