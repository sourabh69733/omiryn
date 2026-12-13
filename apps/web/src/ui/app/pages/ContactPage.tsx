import { type ChangeEvent, type FormEvent, useEffect, useState } from "react";
import { ImagePlus, X } from "lucide-react";
import { apiErrorMessage, apiFetch } from "../../../lib/api";
import { trackAppEvent } from "../../../lib/appLogger";
import { SUPPORT_EMAIL } from "../../../../../shared/support";
import type { AuthUser } from "../types";

type ContactCategory = "feedback" | "bug" | "support" | "privacy" | "safety";

// One plain form: what it is about (chips), the message, an optional screenshot for a bug, Send.
// Replies go to the account email.
const contactCategories: Array<{ id: ContactCategory; label: string }> = [
  { id: "feedback", label: "Feedback" },
  { id: "bug", label: "Something broke" },
  { id: "support", label: "I need help" },
  { id: "privacy", label: "Privacy" },
  { id: "safety", label: "Safety" },
];

// What people can expect; change it here if the team's pace changes.
const REPLY_TIME = "We usually reply within a day.";
const SCREENSHOT_MAX_BYTES = 8 * 1024 * 1024;
const SCREENSHOT_TYPES = ["image/png", "image/jpeg", "image/webp"];

export function ContactPage({ user }: { user: AuthUser | null }) {
  const [category, setCategory] = useState<ContactCategory>("feedback");
  const [message, setMessage] = useState("");
  // A picture of what went wrong, for "Something broke" only; sent after the message is saved.
  const [screenshot, setScreenshot] = useState<{ file: File; url: string } | null>(null);
  const [screenshotProblem, setScreenshotProblem] = useState("");
  const [feedbackStatus, setFeedbackStatus] = useState("");
  const [connectStatus, setConnectStatus] = useState("");
  const [sending, setSending] = useState(false);
  const [inviteChannel, setInviteChannel] = useState<"whatsapp" | "discord" | null>(null);
  const [requestedInvites, setRequestedInvites] = useState<Record<"whatsapp" | "discord", boolean>>({ whatsapp: false, discord: false });
  const canSend = message.trim().length >= 10;

  useEffect(() => {
    trackAppEvent("feedback_opened", { page: "contact" }, { page: "contact" });
  }, []);

  // The preview's object URL is let go when the picture changes or the page closes.
  useEffect(() => () => { if (screenshot) URL.revokeObjectURL(screenshot.url); }, [screenshot]);

  function pickScreenshot(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    setScreenshotProblem("");
    if (!file) return;
    if (!SCREENSHOT_TYPES.includes(file.type)) { setScreenshotProblem("Pick a PNG, JPG or WebP picture."); return; }
    if (file.size > SCREENSHOT_MAX_BYTES) { setScreenshotProblem("That picture is over 8 MB. Try a smaller one."); return; }
    setScreenshot({ file, url: URL.createObjectURL(file) });
  }

  async function submitContact(event: FormEvent) {
    event.preventDefault();
    if (!canSend || sending) return;
    setSending(true);
    setFeedbackStatus("");
    const response = await apiFetch("/api/me/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        category,
        message: message.trim(),
        allow_contact: true,
        metadata: { page: "contact", source: "app_contact_page" },
      }),
    });
    setSending(false);
    if (!response.ok) {
      setFeedbackStatus(await apiErrorMessage(response, "Could not send your message."));
      return;
    }
    trackAppEvent("feedback_submitted", { category }, { page: "contact" });
    let pictureFailed = false;
    if (category === "bug" && screenshot) {
      const saved = (await response.json().catch(() => null)) as { submission?: { id?: string } } | null;
      const id = saved?.submission?.id;
      const sent = id
        ? await apiFetch(`/api/me/feedback/${encodeURIComponent(id)}/screenshot`, {
            method: "POST",
            headers: { "Content-Type": screenshot.file.type },
            body: screenshot.file,
          }).catch(() => null)
        : null;
      pictureFailed = !sent?.ok;
    }
    setMessage("");
    setScreenshot(null);
    setFeedbackStatus(pictureFailed ? "Sent, but the screenshot did not go through. Say so in a new message if it matters." : "Sent. Thank you.");
  }

  async function requestInvite(channel: "whatsapp" | "discord") {
    if (inviteChannel || requestedInvites[channel]) return;
    setInviteChannel(channel);
    setConnectStatus("");
    const response = await apiFetch("/api/me/community-invites", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        channel,
        allow_contact: true,
        metadata: { page: "contact", source: "stay_connected" },
      }),
    });
    setInviteChannel(null);
    if (!response.ok) {
      setConnectStatus(await apiErrorMessage(response, "Could not request invite."));
      return;
    }
    trackAppEvent("community_invite_requested", { channel }, { page: "contact" });
    setRequestedInvites((current) => ({ ...current, [channel]: true }));
    setConnectStatus(channel === "whatsapp" ? "Asked. We will add you to WhatsApp updates soon." : "Asked. We will send a Discord invite after a quick look.");
  }

  const inviteLabel = (channel: "whatsapp" | "discord", idle: string) =>
    requestedInvites[channel] ? "Asked" : inviteChannel === channel ? "Sending..." : idle;

  return (
    <section className="screen contact-screen">
      <div className="contact-shell">
        <header className="mem-head contact-title">
          <h1>Contact us</h1>
          <p>Feedback, a problem, a question. We read every message.</p>
        </header>

        <form className="contact-form" onSubmit={submitContact}>
          <div className="contact-field">
            <span id="contact-about">About</span>
            <div className="contact-chips" role="radiogroup" aria-labelledby="contact-about">
              {contactCategories.map((item) => (
                <button key={item.id} type="button" role="radio" aria-checked={category === item.id} className={category === item.id ? "is-on" : ""} onClick={() => setCategory(item.id)}>{item.label}</button>
              ))}
            </div>
          </div>
          <label className="contact-field contact-message-field">
            <span>Message</span>
            <textarea value={message} onChange={(event) => setMessage(event.target.value)} rows={6} maxLength={2000} placeholder={category === "bug" ? "What were you doing, and what went wrong?" : "What happened, or what would you like to tell us?"} />
            {message.length > 1800 ? <small>{message.length}/2000</small> : null}
          </label>
          {category === "bug" ? (
            <div className="contact-screenshot">
              {screenshot ? (
                <div className="contact-shot">
                  <img src={screenshot.url} alt="Your screenshot" />
                  <span>{screenshot.file.name}</span>
                  <button type="button" aria-label="Remove the screenshot" onClick={() => setScreenshot(null)}><X aria-hidden="true" /></button>
                </div>
              ) : (
                <label className="contact-shot-pick">
                  <ImagePlus aria-hidden="true" />
                  <span>Add a screenshot (optional)</span>
                  <input type="file" accept={SCREENSHOT_TYPES.join(",")} onChange={pickScreenshot} />
                </label>
              )}
              {screenshotProblem ? <small className="contact-shot-problem" role="alert">{screenshotProblem}</small> : <small>Only the team sees it. Cover anything private first.</small>}
            </div>
          ) : null}
          <div className="contact-actions">
            <button className="contact-send-button" type="submit" disabled={!canSend || sending}>{sending ? "Sending..." : "Send"}</button>
            <p className="contact-note">{REPLY_TIME}</p>
          </div>
          {feedbackStatus ? <p className="contact-status" role="status">{feedbackStatus}</p> : null}
        </form>

        <footer className="contact-other">
          <p>Or</p>
          <a href={`mailto:${SUPPORT_EMAIL}`}>Email us</a>
          <button type="button" onClick={() => void requestInvite("whatsapp")} disabled={Boolean(inviteChannel) || requestedInvites.whatsapp}>
            {inviteLabel("whatsapp", "Get WhatsApp updates")}
          </button>
          <button type="button" onClick={() => void requestInvite("discord")} disabled={Boolean(inviteChannel) || requestedInvites.discord}>
            {inviteLabel("discord", "Join the Discord")}
          </button>
          {connectStatus ? <p className="contact-status" role="status">{connectStatus}</p> : null}
        </footer>
      </div>
    </section>
  );
}
