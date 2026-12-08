import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./ui/App";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/app-base.css";
import "./styles/chat.css";
import "./styles/onboarding.css";
import "./styles/vibe.css";
import "./styles/brand-theme.css";
import "./styles/states.css";
import "./styles/profile.css";
import "./styles/memories.css";
import "./styles/dialogs.css";
import "./styles/shell.css";
import "./styles/auth-polish.css";
import "./styles/contact.css";
import "./styles/matches.css";
import "./styles/people.css";
import "./styles/read.css";
import "./styles/share.css";
import "./styles/card.css";
import "./styles/readability.css";

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <App />
  </StrictMode>
);
