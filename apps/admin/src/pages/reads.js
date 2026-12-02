// Reads: how "the read" of a chat is used. Reads from uploads and from the try page, what they
// cost, how often the try page's limits turn people away, and how many who tried kept the read
// after signing in. Counts and costs only; never a chat or a read.
import { barChart, empty, esc, ms, num, panel, pct, skeleton, stat, table, usd } from "../ui.js";

const RANGES = [7, 30, 90];
let days = 30;

export async function render({ root, api, isCurrent }) {
  root.innerHTML = skeleton(6);
  const data = await api(`/api/admin/reads?days=${days}`);
  if (!isCurrent()) return;
  root.innerHTML = view(data);
  root.querySelector(".range").addEventListener("click", (event) => {
    const button = event.target.closest("[data-days]");
    if (!button) return;
    days = Number(button.dataset.days);
    void render({ root, api, isCurrent });
  });
}

export function view(data) {
  const t = data.totals || {};
  const limits = data.limits || {};
  const range = `<div class="range" role="group" aria-label="Range">${RANGES.map(
    (value) => `<button type="button" class="chip" data-days="${value}" aria-pressed="${value === data.days}">${value} days</button>`,
  ).join("")}</div>`;
  const daily = (data.daily || []).map((day) => ({ ...day, made: (day.upload_reads || 0) + (day.try_reads || 0) - (day.failed || 0) }));
  return `
    <div class="page-tools">${range}</div>
    <div class="stats">
      ${stat({ label: "Reads written", value: num(t.reads), sub: `${num(t.upload_reads)} from uploads · ${num(t.try_reads)} on the try page` })}
      ${stat({ label: "Spend", value: usd(t.cost_usd), sub: t.cost_per_read_usd != null ? `${usd(t.cost_per_read_usd)} a read` : "no reads yet" })}
      ${stat({ label: "Kept after sign-in", value: t.kept_share != null ? pct(t.kept, t.tries) : "-", sub: `${num(t.kept)} of ${num(t.tries)} tries` })}
      ${stat({ label: "Turned away", value: num(t.refused), sub: "by the try page's limits", tone: t.refused ? "warn" : "" })}
      ${stat({ label: "Failed", value: num(t.failed), sub: `${pct(t.failed, t.reads)} of reads`, tone: t.failed ? "warn" : "" })}
      ${stat({ label: "Time to write", value: t.avg_latency_ms != null ? ms(t.avg_latency_ms) : "-", sub: "average" })}
    </div>
    <div class="grid two">
      ${panel({
        title: "Reads per day",
        kicker: `Last ${data.days} days`,
        body: barChart(daily, [{ key: "made", label: "Written" }, { key: "failed", label: "Failed", tone: "bad" }]),
      })}
      ${panel({ title: "Spend per day", kicker: `Last ${data.days} days`, body: barChart(data.daily || [], [{ key: "cost_usd", label: "Cost", tone: "alt" }], { format: usd }) })}
    </div>
    <div class="grid two">
      ${panel({
        title: "The try page",
        kicker: "Before sign-in",
        body: barChart(data.daily || [], [{ key: "tries", label: "Tried" }, { key: "refused", label: "Turned away", tone: "bad" }]),
      })}
      ${panel({
        title: "Which model writes it",
        kicker: `Limits: ${num(limits.daily)} a day for everyone, ${num(limits.per_address)} per person`,
        body: (data.models || []).length
          ? table(
              [
                { label: "Model", cell: (row) => `<span class="mono">${esc(row.model)}</span>` },
                { label: "Reads", cell: (row) => num(row.calls), align: "right" },
                { label: "Spend", cell: (row) => usd(row.cost_usd), align: "right" },
              ],
              data.models,
            )
          : empty("No reads in this period."),
      })}
    </div>
    <p class="muted" style="margin-top:12px">Counts and costs only. Nothing from a chat or a read is shown here. Turned-away and kept counts start from 1 Dec 2026.</p>`;
}
