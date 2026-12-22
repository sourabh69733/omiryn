import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";

const landing = path.resolve("apps/landing");
const pages = readdirSync(landing).filter((name) => name.endsWith(".html"));
const script = readFileSync(path.join(landing, "public/static/landing.js"), "utf8");
const API = "https://api.example.test";

type Call = { url: string; init: RequestInit };
type Answer = () => Promise<{ ok: boolean; json: () => Promise<unknown> }>;

/** landing.js run as the page runs it, with a stub page, a stub fetch and no network. */
function openPage(address: string, { answer, dnt = false, dataset = {} }: { answer?: Answer; dnt?: boolean; dataset?: object } = {}) {
  const calls: Call[] = [];
  const beacons: string[] = [];
  const status = { textContent: "" };
  let reset = 0;
  let submit: (event: { preventDefault(): void }) => Promise<void> = async () => assert.fail("the form has no handler");
  const form = {
    id: "contact-lead-form",
    fields: { contact: "me@example.com", message: "Omi forgot my flatmate's name.", channel: "email", intent: "feedback" },
    querySelector: () => status,
    addEventListener: (_name: string, handler: typeof submit) => void (submit = handler),
    reset: () => void (reset += 1),
  };
  const location = new URL(address);
  const storage = new Map<string, string>();
  const window = { location, matchMedia: () => ({ matches: false }) };
  vm.runInNewContext(script, {
    window,
    document: {
      documentElement: { dataset: { apiOrigin: API, supportEmail: "help@example.test", ...dataset } },
      title: "Contact",
      referrer: "",
      querySelector: () => null,
      querySelectorAll: (selector: string) => (selector.startsWith("form") ? [form] : []),
    },
    navigator: { doNotTrack: dnt ? "1" : null, sendBeacon: (url: string) => beacons.push(url) > 0 },
    localStorage: { getItem: (key: string) => storage.get(key) ?? null, setItem: (key: string, value: string) => storage.set(key, value) },
    crypto: { randomUUID: () => "session-1" },
    fetch: async (url: string, init: RequestInit) => {
      calls.push({ url: String(url), init });
      return url.includes("leads") && answer ? answer() : { ok: true, json: async () => ({}) };
    },
    FormData: class {
      constructor(private source: typeof form) {}
      get(name: string) { return (this.source.fields as Record<string, string>)[name] ?? null; }
    },
    IntersectionObserver: class { observe() {} },
    Blob, URL, URLSearchParams,
  });
  return { calls, beacons, status, resets: () => reset, send: () => submit({ preventDefault() {} }) };
}

test("every landing page names the API's https address and loads the same script version", () => {
  assert.equal(pages.length, 8);
  const origins = new Set<string | undefined>();
  const versions = new Set<string | undefined>();
  for (const page of pages) {
    const html = readFileSync(path.join(landing, page), "utf8");
    origins.add(html.match(/<html[^>]* data-api-origin="([^"]+)"/)?.[1]);
    versions.add(html.match(/landing\.js\?v=([\w-]+)/)?.[1]);
  }
  assert.equal(origins.size, 1, "one address on every page");
  assert.equal(versions.size, 1, "one script version on every page");
  const [origin] = origins;
  assert.ok(origin, "the address is set");
  assert.equal(new URL(origin).origin, origin);
  assert.ok(origin.startsWith("https://"));
  assert.doesNotMatch(origin, /\/\/(www\.)?omiryn\.com$/, "the landing site itself has no API");
});

test("on the live site events go to the API with no cookies", () => {
  for (const site of ["https://omiryn.com/contact", "https://www.omiryn.com/contact"]) {
    const page = openPage(site);
    assert.equal(page.calls.length, 1);
    const [{ url, init }] = page.calls;
    assert.equal(url, `${API}/api/public/events`);
    assert.equal(init.credentials, "omit");
    assert.equal(init.keepalive, true);
    assert.equal(JSON.parse(String(init.body)).event_name, "page_view");
    // A beacon always sends credentials, which the API refuses from another site, and says nothing.
    assert.deepEqual(page.beacons, []);
  }
});

test("in local development calls stay on the dev server, which passes them to the local API", () => {
  for (const site of ["http://127.0.0.1:5174/contact", "http://localhost:5174/contact", "https://local.example.test/contact"]) {
    assert.equal(openPage(site).calls[0].url, "/api/public/events");
  }
});

test("no event is sent for someone who asked not to be tracked", () => {
  assert.equal(openPage("https://omiryn.com/", { dnt: true }).calls.length, 0);
});

test("a sent form goes to the API, says so and clears", async () => {
  const page = openPage("https://omiryn.com/contact");
  await page.send();
  const lead = page.calls.find((call) => call.url.endsWith("/leads"));
  assert.equal(lead?.url, `${API}/api/public/leads`);
  assert.equal(lead?.init.credentials, "omit");
  assert.equal(JSON.parse(String(lead?.init.body)).contact, "me@example.com");
  assert.match(page.status.textContent, /^Got it/);
  assert.equal(page.resets(), 1);
});

test("a form that cannot be sent keeps the text and gives the email address", async () => {
  const refused = (detail: unknown): Answer => async () => ({ ok: false, json: async () => ({ detail }) });
  const cases: [Answer, RegExp][] = [
    [async () => { throw new TypeError("Failed to fetch"); }, /^Could not send right now\. You can also email help@example\.test\.$/],
    [refused("Too many requests. Please try again soon."), /^Too many requests\. Please try again soon\. You can also email/],
    // The API's own field checks come as a list, not a sentence.
    [refused([{ msg: "String should have at least 10 characters" }]), /^Could not send right now\. You can also email/],
  ];
  for (const [answer, expected] of cases) {
    const page = openPage("https://omiryn.com/contact", { answer });
    await page.send();
    assert.match(page.status.textContent, expected);
    assert.equal(page.resets(), 0);
  }
});
