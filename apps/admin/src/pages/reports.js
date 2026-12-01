// Reports: what people reported about someone they were matched with. The reason and the
// reporter's own note only; never the chat between the two (the team cannot read it).
import { empty, esc, num, panel, pill, shortId, skeleton, stat, table, timeTag } from "../ui.js";

export const REASON_LABELS = {
  uncomfortable: "Made them uncomfortable",
  not_who_they_said: "Not who they said they were",
  spam: "Selling or spam",
  other: "Something else",
};

export async function render({ root, api, isCurrent }) {
  root.innerHTML = skeleton(4);
  const data = await api("/api/admin/match-reports");
  if (!isCurrent()) return;
  root.innerHTML = view(data);
}

function userLink(userId) {
  return userId ? `<a class="mono" href="/users/${encodeURIComponent(userId)}" data-link>${esc(shortId(userId))}</a>` : "-";
}

/** Counts for the stat row: all reports, the last seven days, and people reported more than once. */
export function summarize(reports, now = Date.now()) {
  const week = now - 7 * 24 * 3600 * 1000;
  const perPerson = new Map();
  for (const report of reports) perPerson.set(report.reported_id, (perPerson.get(report.reported_id) || 0) + 1);
  return {
    total: reports.length,
    lastWeek: reports.filter((report) => new Date(report.created_at || 0).getTime() >= week).length,
    repeated: [...perPerson.entries()].filter(([, count]) => count > 1).sort((a, b) => b[1] - a[1]),
  };
}

export function view(data, now = Date.now()) {
  const reports = data?.reports || [];
  const s = summarize(reports, now);
  return `
    <div class="stats">
      ${stat({ label: "Reports", value: num(s.total) })}
      ${stat({ label: "Last 7 days", value: num(s.lastWeek), tone: s.lastWeek ? "warn" : "" })}
      ${stat({ label: "Reported more than once", value: num(s.repeated.length), tone: s.repeated.length ? "warn" : "", sub: "people" })}
    </div>
    ${s.repeated.length ? panel({
      title: "Reported more than once",
      kicker: "Look at these first",
      body: table(
        [
          { label: "Person", cell: ([userId]) => userLink(userId) },
          { label: "Reports", cell: ([, count]) => num(count), align: "right" },
        ],
        s.repeated,
      ),
    }) : ""}
    ${panel({
      title: "All reports",
      kicker: "Newest first",
      body: reports.length ? table(
        [
          { label: "When", cell: (r) => timeTag(r.created_at) },
          { label: "Reason", cell: (r) => pill(r.reason === "uncomfortable" ? "warn" : "neutral", REASON_LABELS[r.reason] || r.reason) },
          { label: "Their note", cell: (r) => (r.note ? `<span class="meta-line">${esc(r.note)}</span>` : `<span class="muted">No note</span>`) },
          { label: "Reported", cell: (r) => userLink(r.reported_id) },
          { label: "By", cell: (r) => userLink(r.reporter_id) },
          { label: "Pair", cell: (r) => `<span class="mono">${esc(shortId(r.pair_id))}</span>` },
        ],
        reports,
      ) : empty("No reports yet."),
    })}
    <p class="muted" style="margin-top:12px">A report closes the match for both people. The team sees the reason and the note, never their chat.</p>`;
}
