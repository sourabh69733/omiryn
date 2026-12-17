import { useEffect, useState } from "react";
import { ArrowRight, Coffee, MessageCircle, Sparkles } from "lucide-react";
import { apiFetch, ensureAuthenticatedSession, signInWithGoogle } from "../lib/api";
import { trackSignInFailed, trackSignInReturn, trackSignInScreen, trackSignInStarted } from "../lib/signInTracking";
import { MainApp } from "./app/MainApp";
import { AgentOrb } from "./app/AgentOrb";
import { SharePage } from "./app/pages/SharePage";
import { TryReadPage } from "./app/pages/TryReadPage";
import { isSharePath, shareTokenFromPath } from "./app/share";
import { isTryPath, TRY_PATH } from "./app/tryRead";
import { OmirynLogo } from "./brand/OmirynLogo";
import { QuickSetup } from "./onboarding/QuickSetup";

type AuthState = "checking" | "signed_in" | "signed_out";
type ProfileState = "checking" | "complete" | "incomplete";

function conversationIdFromUrl() {
  return new URLSearchParams(window.location.search).get("conversation_id");
}

function AppLoader() {
  const loaderMark = `${import.meta.env.BASE_URL}assets/omiryn-mark.svg`;
  return (
    <main className="boot-loader" aria-label="Loading Omiryn" role="status">
      <div className="boot-mark-card" aria-hidden="true">
        <img className="boot-logo-image" src={loaderMark} alt="" />
        <span className="boot-word">Omiryn</span>
      </div>
    </main>
  );
}

export function App() {
  // An "ask my AI" link (/s/<token>) is for visitors. It never waits for sign-in and never
  // starts it, also when the person is signed in to Omiryn in this browser.
  const [sharePath] = useState(() => (isSharePath(window.location.pathname) ? window.location.pathname : null));
  if (sharePath !== null) return <SharePage token={shareTokenFromPath(sharePath)} />;
  return <AccountApp />;
}

function AccountApp() {
  const [authState, setAuthState] = useState<AuthState>("checking");
  const [profileState, setProfileState] = useState<ProfileState>("checking");
  const [authError, setAuthError] = useState<string | null>(null);
  const [isSigningIn, setIsSigningIn] = useState(false);
  // /try: the read of a chat before sign-in. Signed in, the chat is the place for it.
  const [onTryPage, setOnTryPage] = useState(() => isTryPath(window.location.pathname));

  useEffect(() => {
    const follow = () => setOnTryPage(isTryPath(window.location.pathname));
    window.addEventListener("popstate", follow);
    return () => window.removeEventListener("popstate", follow);
  }, []);

  useEffect(() => {
    if (authState === "signed_in" && isTryPath(window.location.pathname)) window.history.replaceState(null, "", "/");
  }, [authState]);

  function goTo(path: string) {
    window.history.pushState(null, "", path);
    setAuthError(null);
    setOnTryPage(isTryPath(path));
  }

  useEffect(() => {
    let cancelled = false;
    const requireAuth = () => {
      setAuthState("signed_out");
      setProfileState("checking");
    };
    window.addEventListener("omiryn:auth-required", requireAuth);
    ensureAuthenticatedSession()
      .then((ready) => {
        trackSignInReturn(ready);
        if (!cancelled) setAuthState(ready ? "signed_in" : "signed_out");
      })
      .catch((caught: unknown) => {
        trackSignInFailed("session_restore_failed");
        if (!cancelled) {
          setAuthError(caught instanceof Error ? caught.message : "Could not check sign in.");
          setAuthState("signed_out");
        }
      });
    return () => {
      cancelled = true;
      window.removeEventListener("omiryn:auth-required", requireAuth);
    };
  }, []);

  useEffect(() => {
    if (authState === "signed_out") trackSignInScreen();
  }, [authState]);

  useEffect(() => {
    if (authState !== "signed_in") return;
    let cancelled = false;
    // Setup done is remembered in this browser: a server that is down must not send someone who
    // finished setup back to it. Only the server's own answer can say setup is not done.
    const knownComplete = () => {
      try {
        return window.localStorage.getItem("omiryn.basicsComplete") === "1";
      } catch {
        return false;
      }
    };
    apiFetch("/api/me/basics")
      .then(async (response) => {
        if (response.status >= 500) return { complete: knownComplete() };
        return response.ok ? response.json() : { complete: false };
      })
      .then((data) => {
        try {
          if (data.complete) window.localStorage.setItem("omiryn.basicsComplete", "1");
        } catch {
          // Not remembered; nothing else changes.
        }
        if (!cancelled) setProfileState(data.complete ? "complete" : "incomplete");
      })
      .catch(() => {
        if (!cancelled) setProfileState(knownComplete() ? "complete" : "incomplete");
      });
    return () => { cancelled = true; };
  }, [authState]);

  async function beginGoogleSignIn() {
    if (isSigningIn) return;
    setAuthError(null);
    setIsSigningIn(true);
    trackSignInStarted();
    try {
      await signInWithGoogle();
    } catch (caught) {
      trackSignInFailed("start_failed");
      setAuthError(caught instanceof Error ? caught.message : "Could not start Google sign-in.");
      setIsSigningIn(false);
    }
  }

  if (authState === "checking" || (authState === "signed_in" && profileState === "checking")) {
    return <AppLoader />;
  }

  if (authState === "signed_out" && onTryPage) {
    return <TryReadPage onSignIn={beginGoogleSignIn} signingIn={isSigningIn} authError={authError} onClose={() => goTo("/")} />;
  }

  if (authState === "signed_out") {
    return (
      <main className="auth-screen-page">
        <div className="auth-layout">
          <section className="auth-intro" aria-labelledby="auth-intro-title">
            <OmirynLogo />
            <div className="auth-intro-copy">
              <span className="auth-intro-orb"><AgentOrb state="idle" /></span>
              <h1 id="auth-intro-title">Someone to text,<br /><em>any time.</em></h1>
              <ol className="auth-steps">
                <li><MessageCircle aria-hidden="true" />Text Omi, in Hinglish or English</li>
                <li><Sparkles aria-hidden="true" />It remembers your life</li>
                <li><Coffee aria-hidden="true" />It helps with the small stuff</li>
              </ol>
            </div>
          </section>
          <section className="auth-card" aria-label="Sign in">
            <h2>Sign in to Omiryn</h2>
            <button className="google-signin-button" type="button" onClick={() => void beginGoogleSignIn()} disabled={isSigningIn}>
              <span className="google-mark" aria-hidden="true">G</span>
              {isSigningIn ? "Opening Google..." : "Continue with Google"}
            </button>
            {authError ? <p className="auth-error" role="alert">{authError}</p> : null}
            <a className="auth-try" href={TRY_PATH} onClick={(event) => { event.preventDefault(); goTo(TRY_PATH); }}>
              <span><strong>Try it first</strong>See what a WhatsApp chat says about you two. No sign in.</span>
              <ArrowRight aria-hidden="true" size={18} />
            </a>
            <small>By continuing, you agree to Omiryn's <a href="https://omiryn.com/terms">Terms</a> and <a href="https://omiryn.com/privacy">Privacy Policy</a>.</small>
          </section>
        </div>
      </main>
    );
  }

  if (profileState === "incomplete") return <QuickSetup />;
  return <MainApp initialConversationId={conversationIdFromUrl()} />;
}
