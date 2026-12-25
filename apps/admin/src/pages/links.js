// Links: how "ask my AI" links are used, and the numbers the six week test reads. Owners, links,
// visitors, questions, what was passed on, what owners marked as wrong, and cost. Counts only;
// never a card line, a question, an answer or a name.
import { barChart, esc, funnel, num, panel, pct, skeleton, stat, table, usd } from "../ui.js";

const RANGES = [7, 30, 90];
let days = 30;

export async function render({ root, api, isCurrent }) {
  root.innerHTML = skeleton(6);
  const data = await api(`/api/admin/links?days=${days}`);
  if (!isCurrent()) return;
  root.innerHTML = view(data);
  root.querySelector(".range").addEventListener("click", (event) => {
    const button = event.target.closest("[data-days]");
    if (!button) return;
    days = Number(button.dataset.days);
    void render({ root, api, isCurrent });
  });
}

const mark = (share) => `${Math.round(share * 100)}%`;

// One row of the test table: what was measured, the pass mark, and where it stands.
function testRows(test) {
  const shared = test.owners_shared || {};
  const share = (label, row, note) => ({
    label,
    now: row?.share != null ? `${pct(row.value, row.of)} <span class="muted">(${num(row.value)} of ${num(row.of)})</span>` : "-",
    needs: row ? `${mark(row.pass_mark)} or more` : "-",
    passed: row?.passed ?? null,
    note,
  });
  return [
    { label: `Owners with ${num(shared.at_least)} or more visitor chats`, now: `${num(shared.value)} <span class="muted">of ${num(shared.of)} with any</span>`, needs: "-", passed: null, note: "Did owners really share the link?" },
    share("Visitors who ask a question", test.visitors_ask, "Of everyone who opened a link."),
    { label: "Answers marked wrong by the owner", now: num(test.leaks?.value), needs: "0", passed: test.leaks ? test.leaks.value === 0 : null, note: "Each one needs a read by its owner: wrong, or a leak?" },
    share("Answers the owner did not mark wrong", test.answers_accepted, "Of answers the AI gave."),
    share("Visitors who pass a question on", test.next_step, "Of visitors who asked."),
    share("Visitors who tap Get your own", test.get_own, "Of everyone who opened a link."),
    { label: "Cost per owner", now: test.cost_per_owner_usd != null ? usd(test.cost_per_owner_usd) : "-", needs: "-", passed: null, note: "Model spend on visitor questions, per owner who had any." },
  ];
}

const verdict = (passed) => (passed === null ? '<span class="muted">-</span>' : passed ? '<span class="pill good">Pass</span>' : '<span class="pill bad">Not yet</span>');

export function view(data) {
  const t = data.totals || {};
  const range = `<div class="range" role="group" aria-label="Range">${RANGES.map(
    (value) => `<button type="button" class="chip" data-days="${value}" aria-pressed="${value === data.days}">${value} days</button>`,
  ).join("")}</div>`;
  const used = Boolean(t.opens || t.questions || t.links_made);
  return `
    <div class="page-tools">${range}</div>
    <div class="stats">
      ${stat({ label: "Owners with a card", value: num(t.owners_with_card), sub: `${num(t.owners_with_link)} have made a link` })}
      ${stat({ label: "Links", value: num(t.links_running), sub: `running now · ${num(t.links_made)} made in this period` })}
      ${stat({ label: "Visitors", value: num(t.visitors), sub: `${num(t.visitors_asked)} asked a question` })}
      ${stat({ label: "Questions", value: num(t.questions), sub: `${num(t.answered)} answered · ${num(t.partial)} in part · ${num(t.fallback)} not answered${t.failed ? ` · ${num(t.failed)} failed on our side` : ""}`, tone: t.failed ? "warn" : "" })}
      ${stat({ label: "Marked wrong", value: num(t.flagged), sub: "by the owner", tone: t.flagged ? "warn" : "" })}
      ${stat({ label: "Spend", value: usd(t.cost_usd), sub: t.cost_per_question_usd != null ? `${usd(t.cost_per_question_usd)} a question` : "no questions yet" })}
    </div>
    ${panel({
      title: "The test numbers",
      kicker: `Last ${data.days} days`,
      body: used
        ? table(
            [
              { label: "What", cell: (row) => `${esc(row.label)}<br><small class="muted">${esc(row.note)}</small>` },
              { label: "Now", cell: (row) => row.now, align: "right" },
              { label: "Needs", cell: (row) => esc(row.needs), align: "right" },
              { label: "", cell: (row) => verdict(row.passed), align: "right" },
            ],
            testRows(data.test || {}),
          )
        : '<p class="muted">No link has been made or opened in this period.</p>',
    })}
    <div class="grid two">
      ${panel({
        title: "From opening to a next step",
        kicker: "Visitors, counted once each",
        body: funnel([
          { label: "Opened a link", count: t.visitors },
          { label: "Asked a question", count: t.visitors_asked },
          { label: "Passed a question on", count: t.visitors_passed_on },
        ]),
      })}
      ${panel({
        title: "Questions passed on to owners",
        kicker: "The inbox",
        body: table(
          [
            { label: "Where it stands", cell: (row) => esc(row.label) },
            { label: "Questions", cell: (row) => num(row.count), align: "right" },
          ],
          [
            { label: "Waiting for the owner", count: t.inbox_open },
            { label: "Answered by the owner", count: t.inbox_answered },
            { label: "Dropped by the owner", count: t.inbox_dismissed },
          ],
        ),
      })}
    </div>
    <div class="grid two">
      ${panel({
        title: "Questions per day",
        kicker: `Last ${data.days} days`,
        body: barChart(data.daily || [], [{ key: "answered", label: "Answered" }, { key: "partial", label: "In part" }, { key: "talk", label: "Greetings" }, { key: "fallback", label: "Not answered", tone: "alt" }, { key: "failed", label: "Failed on our side", tone: "bad" }, { key: "limited", label: "Over a limit", tone: "bad" }]),
      })}
      ${panel({ title: "Spend per day", kicker: `${num(t.model_calls)} model calls`, body: barChart(data.daily || [], [{ key: "cost_usd", label: "Cost", tone: "alt" }], { format: usd }) })}
    </div>
    <p class="muted" style="margin-top:12px">Counts and costs only. No card line, question, answer or name is shown here. A visitor is one device address, kept as a keyed mark; an owner trying their own link counts as a visitor too.</p>`;
}
