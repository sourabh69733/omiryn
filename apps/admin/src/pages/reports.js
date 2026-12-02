// Reports: what people reported about someone they were matched with. The reason and the
// reporter's own note only; never the chat between the two (the team cannot read it). The team
// marks each report as looking or done, with a short note of what was done.
import { empty, esc, num, panel, pill, shortId, skeleton, stat, timeTag } from "../ui.js";

export const REASON_LABELS = {
  uncomfortable: "Made them uncomfortable",
  not_who_they_said: "Not who they said they were",
  spam: "Selling or spam",
  other: "Something else",
};

export const REVIEW_LABELS = { new: "New", looking: "Looking", done: "Done" };
const FILTERS = [["open", "Open"], ["done", "Done"], ["all", "All"]];
const state = { filter: "open", reports: [] };

export async function render({ root, api, setStatus, isCurrent }) {
  root.innerHTML = skeleton(4);
  const data = await api("/api/admin/match-reports");
  if (!isCurrent()) return;
  state.reports = data.reports || [];
  draw(root);
  // The page area is shared by every page: hand back a cleanup so a refresh or a later visit
  // does not stack a second set of handlers (and send each change twice).
  const listeners = new AbortController();
  bind(root, api, setStatus, listeners.signal);
  return () => listeners.abort();
}

function draw(root) {
  root.innerHTML = view({ reports: state.reports }, Date.now(), state.filter);
}

function bind(root, api, setStatus, signal) {
  root.addEventListener("click", (event) => {
    const filter = event.target.closest("[data-filter]");
    if (!filter) return;
    state.filter = filter.dataset.filter;
    draw(root);
  }, { signal });
  root.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-report]");
    if (!form) return;
    event.preventDefault();
    const status = event.submitter?.value || "looking";
    const note = form.elements.note.value.trim();
    const buttons = form.querySelectorAll("button");
    buttons.forEach((button) => { button.disabled = true; });
    try {
      const result = await api(`/api/admin/match-reports/${encodeURIComponent(form.dataset.report)}`, { method: "PATCH", body: JSON.stringify({ status, note: note || null }) });
      state.reports = state.reports.map((report) => (report.id === result.report.id ? result.report : report));
      setStatus?.(status === "done" ? "Marked done." : status === "looking" ? "Marked as looking." : "Moved back to new.");
      draw(root);
    } catch (error) {
      buttons.forEach((button) => { button.disabled = false; });
      setStatus?.(error instanceof Error ? error.message : "Could not save. Try again.");
    }
  }, { signal });
}

function userLink(userId) {
  return userId ? `<a class="mono" href="/users/${encodeURIComponent(userId)}" data-link>${esc(shortId(userId))}</a>` : "-";
}

/** Counts for the stat row: open and all reports, the last seven days, and people reported more than once. */
export function summarize(reports, now = Date.now()) {
  const week = now - 7 * 24 * 3600 * 1000;
  const perPerson = new Map();
  for (const report of reports) perPerson.set(report.reported_id, (perPerson.get(report.reported_id) || 0) + 1);
  return {
    total: reports.length,
    open: reports.filter((report) => (report.review_status || "new") !== "done").length,
    unseen: reports.filter((report) => (report.review_status || "new") === "new").length,
    lastWeek: reports.filter((report) => new Date(report.created_at || 0).getTime() >= week).length,
    repeated: [...perPerson.entries()].filter(([, count]) => count > 1).sort((a, b) => b[1] - a[1]),
  };
}

/** Reports the filter shows: open (new and looking, oldest first, so nothing waits too long), done, or all. */
export function filtered(reports, filter) {
  const status = (report) => report.review_status || "new";
  if (filter === "done") return reports.filter((report) => status(report) === "done");
  if (filter === "open") return reports.filter((report) => status(report) !== "done").slice().reverse();
  return reports;
}

function reportCard(r) {
  const status = r.review_status || "new";
  return `<article class="card report-card">
    <header>${pill(r.reason === "uncomfortable" ? "warn" : "neutral", REASON_LABELS[r.reason] || r.reason)} ${pill(status === "new" ? "open" : status === "done" ? "done" : "neutral", REVIEW_LABELS[status] || status)}${timeTag(r.created_at)}</header>
    <p>${r.note ? esc(r.note) : '<span class="muted">No note from the reporter.</span>'}</p>
    <footer>Reported ${userLink(r.reported_id)} · by ${userLink(r.reporter_id)} · pair <span class="mono">${esc(shortId(r.pair_id))}</span></footer>
    ${r.review_note || r.reviewed_at ? `<p class="report-review muted">Team: ${esc(r.review_note || REVIEW_LABELS[status])}${r.reviewed_at ? ` · ${timeTag(r.reviewed_at)}` : ""}</p>` : ""}
    <form class="report-actions" data-report="${esc(r.id)}">
      <label class="sr-only" for="note-${esc(r.id)}">What was done</label>
      <input id="note-${esc(r.id)}" name="note" maxlength="1000" placeholder="What was done (optional)" value="${esc(r.review_note || "")}">
      ${status !== "looking" ? '<button type="submit" class="secondary-button" value="looking">Looking</button>' : ""}
      ${status !== "done" ? '<button type="submit" value="done">Done</button>' : '<button type="submit" class="secondary-button" value="new">Reopen</button>'}
    </form>
  </article>`;
}

export function view(data, now = Date.now(), filter = "open") {
  const reports = data?.reports || [];
  const s = summarize(reports, now);
  const shown = filtered(reports, filter);
  const tabs = `<div class="range" role="group" aria-label="Show">${FILTERS.map(([key, label]) => `<button type="button" class="chip" data-filter="${key}" aria-pressed="${key === filter}">${label}</button>`).join("")}</div>`;
  return `
    <div class="stats">
      ${stat({ label: "Open", value: num(s.open), sub: `${num(s.unseen)} not looked at`, tone: s.unseen ? "warn" : "" })}
      ${stat({ label: "Last 7 days", value: num(s.lastWeek) })}
      ${stat({ label: "Reported more than once", value: num(s.repeated.length), tone: s.repeated.length ? "warn" : "", sub: "people" })}
      ${stat({ label: "All reports", value: num(s.total) })}
    </div>
    ${s.repeated.length ? panel({
      title: "Reported more than once",
      kicker: "Look at these first",
      body: `<ul class="report-repeat">${s.repeated.map(([userId, count]) => `<li>${userLink(userId)} <span class="muted">${num(count)} reports</span></li>`).join("")}</ul>`,
    }) : ""}
    ${panel({
      title: filter === "done" ? "Done" : filter === "all" ? "All reports" : "Open reports",
      kicker: filter === "open" ? "Oldest first" : "Newest first",
      actions: tabs,
      body: shown.length ? `<div class="cards">${shown.map(reportCard).join("")}</div>` : empty(!reports.length ? "No reports yet." : filter === "open" ? "Nothing open. Every report is done." : filter === "done" ? "Nothing marked done yet." : "No reports yet."),
    })}
    <p class="muted" style="margin-top:12px">A report closes the match for both people. The team sees the reason and the note, never their chat.</p>`;
}
