const root = document.documentElement;
const toggle = document.querySelector("#theme-toggle");
const icon = document.querySelector("#theme-icon");
const themeKey = "omiryn.landing.theme";
const sessionKey = "omiryn.public.session";
const localHosts = new Set(["localhost", "127.0.0.1", "::1", "0.0.0.0"]);

// Some browser modes refuse storage by throwing. Nothing on the page may stop because of that.
function readStored(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function store(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // The value then holds for this page view only.
  }
}

let currentSession = null;

function sessionId() {
  currentSession ||= readStored(sessionKey);
  if (!currentSession) {
    currentSession = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    store(sessionKey, currentSession);
  }
  return currentSession;
}

function analyticsAllowed() {
  return navigator.doNotTrack !== "1"
    && window.doNotTrack !== "1"
    && navigator.globalPrivacyControl !== true;
}

// The API is on another address than this site. In local development the dev server passes /api on.
function apiUrl(path) {
  const apiOrigin = root.dataset.apiOrigin;
  return apiOrigin && !isLocal() ? new URL(path, apiOrigin).toString() : path;
}

// Never with cookies: the API refuses those from another site. So no sendBeacon, which always
// sends them and does not say that it was refused.
function postJson(path, payload, options = {}) {
  return fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "omit",
    body: JSON.stringify(payload),
    ...options,
  });
}

function track(eventName, metadata = {}) {
  if (!analyticsAllowed()) return;
  const payload = {
    session_id: sessionId(),
    event_name: eventName,
    path: window.location.pathname,
    referrer: previousPage(),
    metadata: {
      ...metadata,
      title: document.title,
      // Never the raw address: a link can carry an email or a name.
      ...(refTag() ? { ref: refTag() } : {}),
    },
  };
  window.dataLayer = window.dataLayer || [];
  window.dataLayer.push({ event: eventName, ...payload });
  // keepalive: a tap that leaves the page still gets counted.
  postJson("/api/public/events", payload, { keepalive: true }).catch(() => undefined);
}

// Where they came from, without the rest of the address: it can carry an email or a name.
function previousPage() {
  try {
    const { origin, pathname } = new URL(document.referrer);
    return `${origin}${pathname}`;
  } catch {
    return null;
  }
}

// The ?ref= tag on this page's link goes on to the app, which counts people by it. Only short
// tags of letters, digits, dash and underscore pass; anything else is dropped.
function refTag() {
  const tag = (new URLSearchParams(window.location.search).get("ref") || "").trim();
  return /^[A-Za-z0-9_-]{1,32}$/.test(tag) ? tag : null;
}

function withRef(url) {
  const tag = refTag();
  if (!tag) return url;
  const target = new URL(url);
  target.searchParams.set("ref", tag);
  return target.toString();
}

function isLoopback() {
  return localHosts.has(window.location.hostname);
}

function isLocalTunnel() {
  return !isLoopback() && window.location.hostname.startsWith("local");
}

function isLocal() {
  return isLoopback() || isLocalTunnel();
}

function appUrl() {
  const appOrigin = root.dataset.appOrigin || "https://app.omiryn.com";
  const configuredLocalOrigin = root.dataset.localAppOrigin;
  const localAppPort = root.dataset.localAppPort || "5173";

  if (isLocal()) {
    const localOrigin = configuredLocalOrigin
      || (isLocalTunnel() ? window.location.origin : `${window.location.protocol}//${window.location.hostname}:${localAppPort}`);
    return new URL("/", localOrigin).toString();
  }
  return new URL("/", appOrigin).toString();
}

function isAuthCallbackHash() {
  const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  return hashParams.has("access_token") || hashParams.has("refresh_token") || hashParams.has("error");
}

if (window.location.pathname === "/" && isAuthCallbackHash()) {
  const target = new URL(appUrl());
  target.search = window.location.search;
  target.hash = window.location.hash;
  window.location.replace(target.toString());
}

document.querySelectorAll("[data-app-link]").forEach((link) => {
  link.href = withRef(appUrl());
});

// The tag also stays in the address from page to page here, so nothing has to be stored for it.
document.querySelectorAll("a[href^='/']:not([data-app-link])").forEach((link) => {
  link.href = withRef(link.href);
});

function systemTheme() {
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function setTheme(theme) {
  if (!toggle || !icon) return;
  root.dataset.theme = theme;
  icon.textContent = theme === "dark" ? "☾" : "☼";
  toggle.setAttribute("aria-label", `Switch to ${theme === "dark" ? "light" : "dark"} theme`);
}

setTheme(readStored(themeKey) || systemTheme());

toggle?.addEventListener("click", () => {
  const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
  store(themeKey, nextTheme);
  setTheme(nextTheme);
  track("theme_changed", { theme: nextTheme });
});

track("page_view");

document.querySelectorAll("[data-track]").forEach((element) => {
  element.addEventListener("click", () => {
    track("cta_click", {
      label: element.getAttribute("data-track"),
      text: element.textContent?.trim() || "",
      href: element.getAttribute("href") || "",
    });
  });
});

const sectionObserver = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (!entry.isIntersecting) return;
    const id = entry.target.id || entry.target.getAttribute("aria-label") || "unnamed";
    if (entry.target.dataset.trackedView === "true") return;
    entry.target.dataset.trackedView = "true";
    track("section_view", { section: id });
  });
}, { threshold: 0.45 });

document.querySelectorAll("section[id]").forEach((section) => sectionObserver.observe(section));

// What to tell the person when it did not go through; null when it did.
async function sendLead(payload) {
  const fallback = "Could not send right now.";
  try {
    const response = await postJson("/api/public/leads", payload);
    if (response.ok) return null;
    const { detail } = await response.json();
    // The API's own field checks come as a list, which is not for people to read.
    return typeof detail === "string" ? detail : fallback;
  } catch {
    return fallback;
  }
}

document.querySelectorAll("form[data-form='lead']").forEach((form) => {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const status = form.querySelector(".form-status");
    const data = new FormData(form);
    const payload = {
      session_id: sessionId(),
      name: data.get("name") || null,
      contact: data.get("contact") || "",
      channel: data.get("channel") || "email",
      intent: data.get("intent") || "feedback",
      message: data.get("message") || null,
      metadata: {
        page: window.location.pathname,
        source: form.id || "public_form",
      },
    };
    if (status) status.textContent = "Sending...";
    const problem = await sendLead(payload);
    if (problem) {
      const supportEmail = root.dataset.supportEmail;
      if (status) status.textContent = supportEmail ? `${problem} You can also email ${supportEmail}.` : problem;
      return;
    }
    form.reset();
    if (status) status.textContent = "Got it. I will follow up soon.";
    track("lead_submitted", { channel: payload.channel, intent: payload.intent });
  });
});
