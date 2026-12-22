// Sign-in steps: shown, started, then on return from Google succeeded, failed or abandoned.
// Before sign-in there is no account, so those steps go to the public event endpoint under the
// same browser session id the signed-in events use, which lets the admin join the two.
import { apiFetch } from "./api";
import { APP_RELEASE, sessionId, trackAppEvent } from "./appLogger";
import { signInErrorFromUrl } from "./experienceMetrics";
import { refMetadata } from "./refTag";

const STARTED_KEY = "omiryn.signInStartedAt";

type PublicSignInEvent = "sign_in_screen_viewed" | "sign_in_started" | "sign_in_failed" | "sign_in_abandoned";
// The read tried before sign-in (/try): opened, a chat picked, the read shown, sign-in started from it.
type PublicTryEvent = "try_page_viewed" | "try_chat_picked" | "try_read_shown" | "try_keep_started";

function trackPublicEvent(eventName: PublicSignInEvent | PublicTryEvent, metadata: Record<string, string | number> = {}) {
  void apiFetch("/api/public/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: sessionId(),
      event_name: eventName,
      path: window.location.pathname,
      referrer: document.referrer || null,
      metadata: { ...metadata, source: "app", release: APP_RELEASE },
    }),
  }).catch(() => undefined);
}

/** Steps on the try page. Counts and states only: nothing from the chat. */
export function trackTry(eventName: PublicTryEvent, metadata: Record<string, string | number> = {}) {
  trackPublicEvent(eventName, metadata);
}

export function trackSignInScreen() {
  trackPublicEvent("sign_in_screen_viewed", refMetadata());
}

export function trackSignInStarted() {
  try {
    window.sessionStorage.setItem(STARTED_KEY, String(Date.now()));
  } catch {
    // Without storage the duration is unknown; the step itself is still recorded.
  }
  trackPublicEvent("sign_in_started", refMetadata());
}

export function trackSignInFailed(reason: string) {
  takeStartedAt();
  trackPublicEvent("sign_in_failed", { reason: reason.slice(0, 80) });
}

/** Call once the app knows whether the person is signed in after loading. */
export function trackSignInReturn(signedIn: boolean) {
  const providerError = signInErrorFromUrl(window.location);
  const startedAt = takeStartedAt();
  if (providerError) {
    trackPublicEvent("sign_in_failed", { reason: providerError });
  } else if (startedAt !== null && signedIn) {
    trackAppEvent("sign_in_succeeded", { duration_ms: Math.max(0, Date.now() - startedAt) }, { page: "sign_in" });
  } else if (startedAt !== null) {
    trackPublicEvent("sign_in_abandoned", { duration_ms: Math.max(0, Date.now() - startedAt) });
  }
}

function takeStartedAt() {
  try {
    const value = window.sessionStorage.getItem(STARTED_KEY);
    window.sessionStorage.removeItem(STARTED_KEY);
    return value ? Number(value) : null;
  } catch {
    return null;
  }
}
