# Track 4: "One agent in front of many apps" (state at 5 December 2026)

Scope: how an agent can work with other apps, who is doing it, whether the thesis holds, and where a one-person team in India can and cannot play.
Builds on the 8 Nov 2026 report and notes. Does not repeat them. Where this track corrects them, it says so.

## 0. Method and limits

- About 45 web searches were run, then the shared search budget for this session ran out. After that, only direct fetches of known primary pages were used (vendor docs, release notes, policy pages, court coverage).
- Result: sections 1 and 2 are well sourced. Parts of section 3 (search behaviour surveys, new NN/g studies) and India incumbents (Flipkart, Airtel) are thin. These are listed under "Could not verify".
- "Fact" lines carry a source and its date. "Inference" lines are my reading.
- Vendor benchmarks are marked as vendor-run.

## 1. What changed since 8 Nov 2026, and what the earlier report missed

### New in the last four weeks

| Date | Change | Source |
|---|---|---|
| 10 Nov 2026 | Gemini "screen automation" (Gemini drives other Android apps in a virtual window) extended to India, UK, Japan. Beta. 18+, personal account, English (also Japanese, Korean, Spanish). Only on Pixel 10/11, Galaxy S26, Z Flip 8, Z Fold 8, Tab S12, Motorola Signature 27. User does the last step (confirm ride, place order). No Indian app list published. | [ppc.land, 10 Nov 2026](https://ppc.land/googles-gemini-can-now-use-food-and-ride-apps-for-people-in-3-more-countries/); [Google help page, read 5 Dec 2026](https://support.google.com/gemini/answer/16940971?hl=en) |
| 17 Nov 2026 | Gemini Tasks (background multi-step and recurring jobs, daily brief from mail and calendar) made free in India, US, Canada, Australia, Japan, Korea. Same day, US only: Google Pay checkout with one-tap approval per purchase, texting Gemini over Google Messages or iMessage, emailing gemini@google.com, Gemini calling businesses. | [Gemini release notes, 2026.11.17](https://gemini.google/release-notes/) |
| 13 Nov 2026 | ChatGPT Wallet: dots can buy for US Pro users after biometric approval. | [ChatGPT release notes](https://help.openai.com/en/articles/6825453-chatgpt-release-notes) |
| 20 Nov to 2 Dec 2026 | Dots (always-on agents) tested with Plus, then "expand to Plus in supported regions". Dots reach "over 4,000 apps" through plugins. No user numbers. No India mention. | [Engadget, 20 Nov 2026](https://www.engadget.com/2322656/openai-is-testing-dots-personal-agents-on-its-20-month-plus-tier/); [ChatGPT release notes, 2 Dec 2026](https://help.openai.com/en/articles/6825453-chatgpt-release-notes) |
| 1 Dec 2026 | ChatGPT movie showtimes and live events: purchase is completed on Fandango or the provider site. The lab itself uses hand-off, not in-chat payment. | [ChatGPT release notes, 1 Dec 2026](https://help.openai.com/en/articles/6825453-chatgpt-release-notes) |
| 9 to 10 Nov 2026 | Meta Muse in India: waitlist only, not in Indian app stores. Rupee prices seen (₹1,799 and ₹8,999). Card payment authorisation does not work for India. Meta has given no date. | [Elets CIO citing The Hindu, 10 Nov 2026](https://cio.eletsonline.com/artificial-intelligence/meta-muse-india-pricing/76827/) |
| 3 Nov 2026 | Apple opened a Siri AI developer preview (iOS 27.3 beta): any app can build Siri AI integrations with App Intents and "app skills". Public rollout "in the spring". | [9to5Mac, 3 Nov 2026](https://9to5mac.com/2026/11/03/developers-can-now-create-advanced-app-skills-for-siri-ai) |
| 24 Nov 2026 | Claude: MCP servers can ship skills, MCP tools can start background tasks, MCP elicitation GA on paid consumer plans. | [Claude changelog](https://claude.com/changelog) |
| 1 Dec 2026 | Study of 193 US retail robots.txt files: Amazon disallows 99 named crawlers and agents. Only 1.0 to 1.6% of sites block live shopper agents. Agent checkouts were under 0.2% of one vendor's Black Friday orders. | [Lumian, 2 Dec 2026](https://lumian.ai/resources/blogs/amazon-ai-shopping-agents-robots-txt) |
| 1 Dec 2026 | Account Aggregator: 178 FIPs, 1,000+ FIUs. Only regulated entities can be FIUs. | [Sahamati FAQ, read 5 Dec 2026](https://sahamati.org.in/faq/) |

### Things before 8 Nov that the earlier report missed or got wrong

1. **ChatGPT did have group chats, and retired them.** Launched 13 Nov 2025 (pilot), global 20 Nov 2025, up to 20 people. Personal memory was never used in group chats. From 9 July 2026 users can no longer create or join group chats. The earlier report said ChatGPT "structurally lacks multi-user context". The truer statement: OpenAI tried the group surface and withdrew it. Sources: [OpenAI, 13 Nov 2025](https://openai.com/index/group-chats-in-chatgpt/); [ChatGPT release notes, 9 Jul 2026](https://help.openai.com/en/articles/6825453-chatgpt-release-notes). Reason for retirement: not found.
2. **Swiggy is open to solo developers.** Builders Club (announced 17 Apr 2026) now lists 4 MCP servers and 62 tools, with a separate track for "solo developers and indie hackers". Review looks at security, use case, redirect URIs and static IPs. Sources: [Swiggy builders page](https://mcp.swiggy.com/builders); [access page](https://mcp.swiggy.com/builders/access/), both read 5 Dec 2026. The earlier line "third-party apps are not permitted yet" now holds only for Zomato, whose README still says it is "not allowing any third party apps" ([Zomato manifest](https://github.com/Zomato/mcp-server-manifest), read 5 Dec 2026).
3. **Android AppFunctions cannot be called by a third-party agent.** Google's doc: calling other apps' functions needs `EXECUTE_APP_FUNCTIONS`, "which Android grants only to authorized system assistants" ([Android docs](https://developer.android.com/ai/appfunctions), read 5 Dec 2026).
4. **Google Connected Apps Platform** opened in preview on 28 Oct 2026: one cloud MCP server (OAuth 2.1) or Android AppFunctions gets an app into Gemini and Search. Over 50 third-party connected apps live. Access in phases. Sources: [9to5Google, 28 Oct 2026](https://9to5google.com/2026/10/28/gemini-google-connected-apps-platform); [Google developers](https://developers.google.com/connected-apps).
5. **Amazon v. Perplexity:** the Ninth Circuit also denied Amazon's en banc petition (reported 10 Sep 2026). See 2(d).
6. **Memory import is already a lab feature:** Gemini since 26 Mar 2026 (paste a summary or upload a ZIP of chat history), Claude on all plans including Free. See section 5.

## 2. Routes for an agent to work with other apps

### (a) MCP servers and registries

Facts
- Official registry size: 53,075 records at 1 Nov 2026, 35,571 with a remote endpoint URL. Only 70 records have "official publisher evidence". URLs were not tested. No usage data. [API Tracker snapshot, 1 Nov 2026](https://apitracker.io/mcp-statistics).
- 10 Sep 2026 analysis: 30,375 unique servers. 67.2% under personal GitHub namespaces. One publisher has 1,505 micro-tools. 62% have exactly one version. The registry stores no auth method, uptime or install count. [dev.to, 11 Sep 2026](https://dev.to/amareswer/the-mcp-registry-by-the-numbers-38nc).
- Consumer-grade connectors in the assistants: Claude directory "over 200" (Apr 2026); 15 everyday connectors launched 23 Apr 2026 (Uber, Uber Eats, Instacart, Booking.com, Resy, Spotify, StubHub, Taskrabbit, Thumbtack, Tripadvisor, Viator, AllTrails, Audible, Credit Karma, TurboTax). None Indian. [Anthropic, 23 Apr 2026](https://claude.com/blog/connectors-for-everyday-life). Gemini: 50+ third-party connected apps, "some" available in India, not named ([Gemini release notes, 13 Oct 2026](https://gemini.google/release-notes/)). ChatGPT: "over 4,000 apps" via plugins ([Engadget, 20 Nov 2026](https://www.engadget.com/2322656/openai-is-testing-dots-personal-agents-on-its-20-month-plus-tier/)).
- India, consumer: Swiggy (Food, Instamart, Dineout, Scenes; gated but open to individuals). Zomato (no third parties). Zepto has only an unofficial developer tool that uses Playwright ([AIM](https://analyticsindiamag.com/ai-news-updates/zepto-cafe-now-lets-you-order-via-ai-models)). Zerodha, Razorpay and Cashfree have MCP integrations (secondary mentions). Nothing found for MakeMyTrip, PhonePe, Paytm, BookMyShow, Rapido.
- Google's Connected Apps reportedly supports MCP only up to the 2025-11-25 spec, while the current spec is 2026-07-28 (secondary source, not checked in Google docs).

Assessment
- Maturity: protocol is mature and moving. Catalogue is mostly noise.
- Cost: free to call. Normal token cost.
- Reliability: unknown. Nobody measures uptime.
- Who controls access: the app owner. Zomato whitelists OAuth redirect URIs per client. Swiggy asks for static IPs and can revoke.

Inference: "50,000 MCP servers" is the wrong number to plan on. Consumer servers tied to real user accounts are in the dozens worldwide. In India a solo developer can get official access to about one (Swiggy).

### (b) Apps inside assistants (guest), and being a host

Facts
- ChatGPT plugin rules ([OpenAI guidelines](https://developers.openai.com/apps-sdk/app-submission-guidelines), read 5 Dec 2026): must offer something "not natively supported"; "Do not request or reconstruct full conversation histories"; no selling of digital products or subscriptions; no ads; commerce "only for physical goods"; must suit ages 13 to 17; verified developer; demo account; plugins that need extra sign-up steps are rejected.
- Results for guests so far are weak: Bloomberg, 30 Mar 2026: about 300 integrations, hard to find, "little traffic" to partners, slow approval, no usage data ([Bloomberg](https://www.bloomberg.com/news/articles/2026-03-30/openai-s-chatgpt-app-store-took-aim-at-apple-but-results-lag-so-far)). Forum posts report 1 to 2 users a day ([OpenAI forum](https://community.openai.com/t/when-do-our-apps-surface-to-users-clarification-requested/1379612)). No newer numbers found.
- Gemini guest path: Connected Apps preview, phased, review in Connected Console (see section 1).
- Host path: any app can be an MCP client; the protocol has open "build clients" docs ([MCP docs](https://modelcontextprotocol.io/clients)). But each server owner decides which clients may connect (Zomato, Swiggy above).

Can a small product be both?
- Technically yes. One stateless MCP server makes it a guest in ChatGPT, Claude and Gemini. An MCP client makes it a host.
- Inference, guest side: a companion that lives inside ChatGPT loses its two assets. It cannot keep chat history (rule 6.4), and cannot sell a subscription there. Only a narrow tool fits as a guest (for example "plan with my group", "remember this"). Expect little traffic.
- Inference, host side: being a host is only useful where a server lets you in. Today that is Swiggy plus public and developer-type servers.

### (c) OS-level hooks

Android, facts
- AppFunctions (Android 16+, experimental): an app can expose functions. Calling other apps' functions is reserved for "authorized system assistants". Gemini use needs the Connected Apps preview. [Android docs](https://developer.android.com/ai/appfunctions).
- Accessibility API: Play policy prohibits use that lets an app "autonomously initiate, plan, and execute actions or decisions". Rule-based, human-scripted automation is allowed. Only disability tools are exempt, and "assistants" are named as not qualifying. [Play policy](https://support.google.com/googleplay/android-developer/answer/10964491?hl=en); [automation guidance](https://support.google.com/googleplay/android-developer/answer/16585319). A 29 Oct 2026 policy update added an AppFunctions policy, clarified `isAccessibilityTool`, and added guidance on Payments policy for "AI or agentic experiences" ([Play Console, 29 Oct 2026](https://support.google.com/googleplay/android-developer/answer/18100766)).
- SMS: `READ_SMS` only for default SMS, Phone or Assistant handlers, or narrow exceptions such as "SMS-based money management". Budget apps "may not exfiltrate or share non-financial or personal SMS history". [Play policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en).
- Notification access: allowed with a user grant, but since Android 15 OTP notifications are redacted for untrusted listeners ([Android 15 changes](https://developer.android.com/about/versions/15/behavior-changes-all)).
- Default assistant slot: a third-party app can be the user-selected assistant through `VoiceInteractionService` ([Android reference](https://developer.android.com/reference/android/service/voice/VoiceInteractionService)).
- Share targets and intents: open to every app. No review beyond normal Play rules.
- Gemini's own screen automation runs only on flagship devices (see section 1). Gemini Intelligence needs 12GB RAM and Android 17 ([ppc.land, 10 Nov 2026](https://ppc.land/googles-gemini-can-now-use-food-and-ride-apps-for-people-in-3-more-countries/)).

Apple, facts
- Siri AI shipped with iOS 27 on 14 Sep 2026 as a waitlisted beta, English only, not in the EU or China ([TNW](https://thenextweb.com/news/apple-ios-27-siri-ai-release-icloud-plus-child-safety); [The Decoder](https://the-decoder.com/apple-brings-a-fully-revamped-siri-built-on-googles-gemini-but-not-to-the-eu/)).
- Third-party App Intents for Siri AI are in developer preview, public in spring 2027 (section 1).
- A developer forum question on agent-style entry points and review rules has no Apple reply ([Apple forums, Jun 2026](https://developer.apple.com/forums/thread/833643)).

Inference
- On both platforms a third-party app can be a tool for the system assistant. It cannot be the orchestrator of other apps. That seat belongs to Gemini and Siri.
- What stays open on Android for a small app: share-in, intents out, notification listener (minus OTPs), default-assistant slot, own AppFunctions.
- Gemini automation in India today reaches only premium phones. Share of Indian users covered was not measured here.

### (d) Browser and computer-use agents

Measured numbers (all 2026)

| Benchmark | Result | Cost and speed | Who ran it |
|---|---|---|---|
| Browser Use Bench v2.1, 180 tasks on live sites, 29 Oct 2026 | Best 81.3/100 (GPT-6.1 Sol). Cheap models 69 to 75. | Best: $1.92 and 14.3 min per task. Cheap: $0.18 to $0.46 and 14 to 17 min. Vendor's own fast agent: 72.9 at $0.11 and 9.2 min. Token cost only. | Vendor ([Browser Use](https://browser-use.com/benchmarks/agents)) |
| Browser Use production data | Typical successful task $0.70 to $1.64, 1 to 5 minutes | | Vendor ([docs](https://docs.browser-use.com/cloud/choosing-an-agent)) |
| Online-Mind2Web, 300 tasks | Self-reported 90 to 98%. Human-graded scores for lab agents were 55 to 69% (late 2025). ChatGPT Atlas agent mode 71% (OpenAI-reported, Mar 2026). Same agent: 88.0% with the official judge, 98.7% with a vendor judge. | No cost data | Mixed ([Steel leaderboard](https://leaderboard.steel.dev/leaderboards/online-mind2web/); [AutoCua repo](https://github.com/ComputerUseAgent/Mind2Web-Benchmark)) |
| AndroidDaily, 350 tasks in 94 closed-source daily apps, May 2026 | Best model 62.0% | Not reported | Academic ([arXiv 2605.27761](https://arxiv.org/abs/2605.27761)) |
| OSWorld 2.0 | Best 48.7% (from the earlier report). Human median about 1.6 hours per task, 500-step budget. | | [Epoch](https://epoch.ai/benchmarks/osworld-2) |

- Speed context: an older study found top agents take 1.4 to 2.7 times more steps than needed, with a 12 minute run for a 30 second human task ([OSWorld-Human, 2025](https://arxiv.org/html/2506.16042v1)).

Inference on cost: the founder's budget is about $0.61 per 1,000 messages, so $0.0006 per message. One browser task at $0.11 equals about 180 messages. One at $1.92 equals about 3,100 messages. A single task can cost more than a user's whole month.

Legal and terms position, facts
- 4 Aug 2026: Ninth Circuit vacated the injunction against Comet. Reasoning: the user, not Perplexity, "accessed" Amazon; the agent is "a tool, not a person". The panel said it does not set a new regime for agentic AI and did not decide tort or other theories. [Eric Goldman blog, 6 Aug 2026](https://blog.ericgoldman.org/?p=29133); [ABA](https://www.americanbar.org/groups/litigation/resources/newsletters/privacy-data-security/ninth-circuit-holds-human-user-not-developer-ai-agent-responsible-websites-accessed/).
- En banc rehearing denied, reported 10 Sep 2026 ([MLex](https://www.mlex.com/mlex/articles/2523861)). Case is back in the district court. No later ruling found.
- The ruling does not stop sites from enforcing terms against their own users or from blocking technically (same Goldman post).
- Blocking in practice: Amazon blocked Muse (Sep 2026) and reportedly Grok; JPMorgan and Schwab block outside agents on accounts; Delta rejects agent bookings; Yelp licenses data instead ([OfficeChai, 18 Oct 2026](https://officechai.com/ai/amazon-jpmorgan-schwab-and-delta-are-all-blocking-ai-agents-heres-why/), secondary, citing TechCrunch and Bloomberg TV).
- India: no ruling found (same as the earlier report). Play policy separately bans autonomous accessibility agents, so an on-device version cannot ship on Play.

Assessment: maturity medium, cost high, speed slow, reliability 60 to 80% on real sites, access controlled by the target site and by Google Play. Not a route for a solo founder.

### (e) Plain deep links and intents

- Covered in the earlier report (Uber, Ola, wa.me, OTA search links). Nothing changed.
- New support: the labs do the same. ChatGPT sends ticket buyers to Fandango (1 Dec 2026). Gemini screen automation stops before the final step. Zomato's MCP ends in a QR payment.
- Assessment: fully mature, zero cost, high reliability, no gatekeeper. The agent prepares, the user taps.

### (f) Reading the user's own data

| Source | Gate | Source |
|---|---|---|
| Gmail by API | Restricted scopes need Google verification plus a CASA security assessment by a Google-empanelled assessor when data touches a server, repeated every 12 months. "Several weeks". | [Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification) |
| SMS on Android | Play allows only default handlers or the money-management exception. Non-financial SMS may not leave the device. | [Play policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en) |
| Notifications | User grant. OTPs redacted. | [Android 15](https://developer.android.com/about/versions/15/behavior-changes-all) |
| Bank and investment data (Account Aggregator) | Only regulated entities can be FIUs. | [Sahamati](https://sahamati.org.in/faq/) |
| Screenshots, shared links, forwarded messages, chat exports, PDFs the user uploads | None. The user pushes the data. | Android share target and Telegram forwarding are standard platform features |

- Signal: Google now offers "email gemini@google.com" to hand it threads and PDFs (US only, 17 Nov 2026). The lab validates the push pattern but has not shipped it in India.

Inference: user-pushed data is the only data route that needs nobody's approval, no audit and no special permission. It also keeps the privacy story simple.

## 3. Who is doing "one agent for everything" for consumers

### Labs

| Player | State and numbers | Source |
|---|---|---|
| ChatGPT | Dots since 29 Sep 2026; Plus in supported regions 2 Dec; Wallet US only. Pulse retired 17 Jun 2026 in favour of scheduled tasks (max once an hour). Group chats retired 9 Jul 2026. No India-specific release note from Jul to Dec 2026. India Go free promo ended 21 Jan 2026. | [Release notes](https://help.openai.com/en/articles/6825453-chatgpt-release-notes) |
| Gemini | Tasks free in India (17 Nov). Screen automation in India on flagships (10 Nov). Personal Intelligence (Gmail, Photos, YouTube, Search) in India since 14 Apr 2026, paid tiers first. Memory import since 26 Mar 2026. | [Release notes](https://gemini.google/release-notes/); [Google India blog, 14 Apr 2026](https://blog.google/intl/en-in/products/personal-intelligence-launches-in-the-gemini-app-in-india/) |
| Claude | Connectors on all plans, mobile in beta, US services. Memory "focuses on work-related topics". Recent changelog is work-heavy. | [Anthropic](https://claude.com/blog/connectors-for-everyday-life); [Claude help, 2 Nov 2026](https://support.claude.com/en/articles/12123587-importing-and-exporting-your-memory-from-claude) |
| Meta Muse | US launch 8 Sep 2026. 10M downloads in about two months. About 25% daily use (Meta claim via secondary). India on waitlist; "priority for 2027" (secondary). Zuckerberg blames compute cost for the slow rollout (secondary). Blocked by Amazon, JPMorgan, Schwab. | [MediaNama, 9 Sep 2026](https://www.medianama.com/2026/09/223-meta-muse-personal-ai-agent-india/); [Elets, 10 Nov 2026](https://cio.eletsonline.com/artificial-intelligence/meta-muse-india-pricing/76827/); [NewsBytes](https://www.newsbytesapp.com/news/science/why-meta-s-muse-is-facing-launch-hurdles-in-india-globally/story) |
| Alexa+ | India early access 16 Sep 2026, free, Hindi and Hinglish. No engagement numbers. | [Amazon India](https://www.aboutamazon.in/news/devices-and-alexa/alexa-plus-launch-india) |
| Perplexity | Comet about 18M MAU at end of Q1 2026 (third-party estimate, not updated). Company does not publish MAU. | [getairefs, Jun 2026](https://getairefs.com/blog/perplexity-statistics-june-2026/) |
| Apple Siri AI | Waitlisted beta, English. Third-party actions in spring 2027. | Section 1 |

### Startups

| Player | State and numbers | Source |
|---|---|---|
| Poke | "Hundreds of thousands" of users, 100M+ messages in three months. Co-founder: expensive to run, hard to profit. Sold to Cognition for low nine figures (23 Jul 2026). No retention data. | [TechCrunch, 24 Jul 2026](https://techcrunch.com/2026/07/24/why-cognition-bought-poke-ai-personality-is-becoming-a-competitive-advantage/) |
| Manus | $100M ARR (Dec 2025). Meta purchase blocked by China (Apr 2026). Churn unknown. | [Manus](https://www.manus.im/blog/manus-100m-arr); [Dealroom, 30 Sep 2026](https://dealroom.co/charts/personal-ai-agent-startups) |
| Genspark | About $250M annualised (Mar 2026, Sacra estimate). Users skew to work roles. | [Sacra](https://sacra.com/research/genspark); [36Kr, Jun 2026](https://eu.36kr.com/en/p/3855891603035398) |
| Instinct | $1.4B raised Aug to Sep 2026, $10B valuation. Shopping and travel purchases. | [Dealroom](https://dealroom.co/charts/personal-ai-agent-startups) |
| Town, Lindy, Please, Martin | Active. Small or undisclosed numbers. | [Dealroom](https://dealroom.co/charts/personal-ai-agent-startups) |
| Gone or absorbed | Dot (shut Oct 2025), Vy (shut after Anthropic bought Vercept, Feb 2026), Sky (OpenAI), Convergence (Salesforce), Poke (Cognition), Kruti (pulled Apr 2026) | [Dealroom](https://dealroom.co/charts/personal-ai-agent-startups); [TechCrunch, 5 May 2026](https://techcrunch.com/2026/05/05/indias-first-genai-unicorn-shifts-to-cloud-services-as-ai-model-ambitions-face-reality/) |
| Nov 2026 entrants | Atlas by Voyage Labs (travel and local plans, $12M), Roleo (career agent, €2.9M), Second (portable personal model). From aggregator listings, not checked. | [launcharchive](https://launcharchive.ai/categories/ai-agents/2026/november) |

### India

| Player | State | Source |
|---|---|---|
| Jio Call Agent | Announced 19 Jun 2026. Network-level, joins calls on "Hey Jio", books cabs and food. "Later this year". Launch not confirmed. | [Business Today, 19 Jun 2026](https://www.businesstoday.in/technology/artificial-intelligence/story/jio-call-agent-to-bring-ai-assistant-into-phone-calls-for-over-500-million-users-538095-2026-06-19) |
| Swiggy | MCP inside ChatGPT, Claude, Gemini since Jan 2026. Builders Club for outside developers. | [YourStory, Jan 2026](https://yourstory.com/2026/01/swiggy-lets-users-order-through-chatgpt-claude-gemini); [Swiggy](https://mcp.swiggy.com/builders) |
| PhonePe | AI natural-language search in app (Feb 2026). CTO says cautious on consumer-facing AI. | [Inc42](https://inc42.com/buzz/how-ai-is-helping-phonepe-improve-efficiency-cut-costs/) |
| Truecaller | 500M monthly users; AI call assistant; India growth slowing. | [TechRepublic, 2026](https://www.techrepublic.com/article/news-truecaller-india-growth-slows-apac/) |
| Sarvam Indus | Beta since Feb 2026. No user numbers. | [TechCrunch, 20 Feb 2026](https://techcrunch.com/2026/02/20/indias-sarvam-launches-indus-ai-chat-app-as-competition-heats-up/) |
| Hulp | $2.6M seed (Aug 2026). WhatsApp plus app. 50-person operations team does the tasks. No user numbers. | [Inc42](https://inc42.com/buzz/ai-concierge-startup-hulp-raises-2-6-mn-from-sparrow-capital-bitkraft/) |
| Krutrim Kruti | Pulled Apr 2026. | TechCrunch above |

Pattern (inference)
- Growing: lab agents with their own distribution, and narrow purchase agents (Instinct).
- Dying or sold: general assistants without distribution. Stated causes: running cost (Poke, Muse rollout), platform blocks (Amazon), buyers wanting the team.
- New entrants in Nov 2026 are narrow (travel, career), not general.
- In India no lab agent can complete a paid transaction end to end today except through Swiggy MCP and the Razorpay pilots. Muse cannot take cards here. Gemini checkout and ChatGPT Wallet are US only. This gap is real but temporary.

## 4. Evidence for and against the thesis

### For

- Time is moving to assistants: 48B hours in generative AI apps in 2025 (3.6x 2024), over 1 trillion sessions ([Sensor Tower, Jan 2026](https://sensortower.com/blog/state-of-mobile-2026)).
- Search answers reduce clicks: 8% of visits click a result when an AI summary shows, 15% without ([Pew, 22 Jul 2025](https://www.pewresearch.org/short-reads/2025/07/22/google-users-are-less-likely-to-click-on-links-when-an-ai-summary-appears-in-the-results/)).
- People install about 80 apps, use about 10 a day and about 34 a month (secondary summaries of Sensor Tower, not seen in the primary text).
- Strategy view: "Agents are the ultimate Aggregators"; apps become "a means, not an ends" ([Stratechery, 28 Sep 2026](https://stratechery.com/2026/apps-agents-and-aggregation/)).
- Early pull: Muse 10M downloads; Poke 100M messages in a quarter.

### Against

- The "10 apps a day, 30 a month" pattern dates from the 2010s. Unused apps are old news and did not move people to one app before.
- The same Stratechery piece says the agent owner is the gatekeeper, that "most people and companies will only have one agent", and that distribution decides it. That favours Meta, Google, Microsoft, OpenAI, Apple. It is an argument against a second, small general agent.
- Apps with leverage block or meter agents (Amazon, JPMorgan, Schwab, Delta, Yelp). Small merchants mostly do not block (1 to 1.6% in robots.txt), but 24% of sites refused an unknown client outright ([Lumian, 2 Dec 2026](https://lumian.ai/resources/blogs/amazon-ai-shopping-agents-robots-txt)).
- Actual agent commerce is tiny: under 0.2% of one vendor's Black Friday orders (same source).
- Chat is not always better than a screen:
  - NN/g: prompts are "cognitively taxing"; they recommend hybrid interfaces ([NN/g, 13 Aug 2023](https://www.nngroup.com/articles/ai-articulation-barrier/)). NN/g's WeChat study found people mostly use the graphical parts, not the chat line ([NN/g](https://www.nngroup.com/articles/wechat-integrated-ux/)).
  - Experiment with 134 decision-makers: chat was faster on simple tasks, the gain shrank with complexity, no accuracy gain, and people did not want chat as the only basis ([arXiv 2605.31287, May 2026](https://arxiv.org/abs/2605.31287)).
  - The labs are adding screens back: "GPT-6 with Intelligent UI" (7 Oct 2026), cards in Claude mobile (24 Nov 2026).
- Agents are slow: 9 to 17 minutes per web task in section 2(d). Booking a cab by hand takes under a minute.
- Super-apps outside China: Tata Digital lost ₹4,974 crore in FY26 and is narrowing Neu to finance and loyalty; critics say it lacks a "core use case" ([Inc42](https://inc42.com/buzz/tata-digital-posts-nearly-%e2%82%b95000-cr-loss-in-fy26-as-bigbasket-bleeds/)). Hike shut in Jan 2021 ([AIM, 16 Jan 2023](https://analyticsindiamag.com/ai-features/destined-for-doom-why-superapps-will-be-super-flops-in-india)).
- Even labs retire surfaces: Pulse, group chats, Operator, Mariner, Instant Checkout.
- Rabbit and Humane: covered in the earlier report (about 5,000 daily users on 100,000 units; assets sold below capital raised).
- The OS owners keep the orchestrator seat for themselves (section 2c).

Verdict (inference)
- Direction of the thesis: likely right. People will ask one thing first.
- Who wins that seat: the phone OS and the big assistants. A small product cannot hold "in front of all apps".
- Do apps cooperate or block? Both. Big demand-owners block or charge. Everyone else exposes an MCP server to the big assistants, not to small ones.
- So the small player's question is not "how do I sit in front of every app" but "which job do the big agents leave undone".

## 5. Where a small player has an edge when labs are free in India

| Claimed edge | Evidence for | Evidence against | Rating |
|---|---|---|---|
| Deep personal memory | Claude's memory "focuses on work-related topics" and may drop personal details ([Claude help, 2 Nov 2026](https://support.claude.com/en/articles/12123587-importing-and-exporting-your-memory-from-claude)). ChatGPT never used memory in groups. Tolan's retention lift from memory (earlier report). | ChatGPT memory is automatic with double capacity for paid (Jun 2026). Gemini reads Gmail, Photos, YouTube, Search in India. Import between assistants is a paste. | Weak as "we remember facts". Possible as "we follow up on what you told us". |
| Local language | 87% of small-town youth say AI does not fit local needs (earlier report). | Alexa+ ships Hindi and Hinglish; Gemini release notes are in Hindi; Sarvam Indus shows no traction numbers. | Thin and shrinking. |
| Local rails | No lab agent pays in India yet (section 3). Swiggy lets individuals in. | Swiggy is also inside ChatGPT, Claude and Gemini. Labs will add UPI. | Real for 6 to 12 months (guess). |
| Narrow job end to end | Money and survival sit with narrow agents (Instinct, Hulp, Nov entrants). General Poke was sold. | Hulp needs 50 humans. | Real, but must be very narrow. |
| Multi-person job | OpenAI retired group chats. Lab memory is per user. Snap built Plans for group chats (earlier report). | The retirement may also mean low demand for a generic AI in a group. Meta AI in WhatsApp groups not checked. | Best structural gap, demand unproven. |
| Trust | None found for small players. | Bank-backed agents are trusted more than independent ones (earlier report). | Not an edge. |

### Is personal context becoming a commodity?

Facts
- Gemini: import chats and memory from other AI apps by pasting a summary or uploading a ZIP (26 Mar 2026, [release notes](https://gemini.google/release-notes/)).
- Claude: import by asking the other assistant to list memories, then paste. Export by asking Claude to write memories out. All plans. Experimental. ([Claude help](https://support.claude.com/en/articles/12123587-importing-and-exporting-your-memory-from-claude); [import page](https://claude.com/import-memory))
- Supermemory sells "one single memory across every agent you use", claims 100,000+ organisations and developers ([supermemory.ai](https://supermemory.ai), read 5 Dec 2026).
- mem0's OpenMemory is now described as a memory layer "for AI coding agents" ([mem0](https://mem0.ai/openmemory), dated 1 Dec 2026). Letta's site now leads with Letta Code ([letta.com](https://www.letta.com)).
- No ChatGPT memory import or export entry found in release notes from Jun to Dec 2026.

Inference
- Stated facts about a person (name, job, preferences) are now a commodity. They move between assistants with one paste.
- The portable-memory startups have drifted to developers and coding. Consumer portable memory did not become a product people seek.
- What is not a commodity: acting on memory over time (follow-ups), memory shared by a group, and knowing which two users should meet. None of these can be imported.

## 6. Smallest wedges seen working, 2025 to 2026

| Wedge | Example | Numbers | Caveat |
|---|---|---|---|
| Text an assistant that nudges you | Poke | 100M+ messages in 3 months, hundreds of thousands of users ([TechCrunch](https://techcrunch.com/2026/07/24/why-cognition-bought-poke-ai-personality-is-becoming-a-competitive-advantage/)) | Costly to run, sold, no retention data |
| Buy and book for me | Instinct | 100,000 users in 3 weeks, about 40% link a card (earlier report) | Needs US payment rails and capital |
| One photo in, one answer out | Cal AI | Earlier report | Not an agent, but the cleanest "one job" shape |
| Companion with memory | Tolan | $1M a month revenue, then a 76% download drop after buggy updates (earlier report) | Fragile |
| Human-backed errands on chat | Hulp | $2.6M seed, 50 operators | Labour, not software |
| Daily brief and recurring tasks | Gemini Tasks, ChatGPT scheduled tasks | Free in India since 17 Nov 2026 | Now a free lab feature, so not a wedge for others |
| Small-group meetups | Pie, Timeleft, Series | Earlier report | No retention published |
| One OS-level job | Truecaller (who is calling) | 500M monthly users | Not an agent; shows how far one narrow hook can go in India |

Honest gap: no source gives retention for any consumer agent wedge except Muse (earlier report). Message counts and downloads are not retention.

## 7. Route × what a solo founder can ship in 4 weeks × risk

| Route | Shippable in 4 weeks | Risk |
|---|---|---|
| Share-in (Android share target, Telegram forward, screenshot or PDF upload) | "Send it anything" capture: link, screenshot, message, ticket. The agent files it, remembers it, sets a follow-up. | Low. No gatekeeper. Main risk is weak extraction on a cheap model. |
| Deep links and intents out | Prefilled Uber or Ola ride, wa.me to a business bot, UPI intent, OTA search link, calendar and alarm intents | Low. User taps to finish. Links can change. |
| Notification listener (Android) | Opt-in "what did I miss" digest and reminders from notifications | Medium. Needs strong disclosure. OTPs hidden. Privacy optics. Play review. |
| Own MCP client to a sanctioned server (Swiggy) | Apply to Builders Club in week 1. If approved: reorder, group order, table booking, ending in Swiggy's own payment. | Medium. Approval time unknown. Needs static IPs. Access can be withdrawn. Same server is already in ChatGPT, Claude, Gemini. |
| Own MCP server as a guest (ChatGPT plugin, Gemini connected app, Claude connector) | One narrow tool exposed, submitted for review | Low cost, low yield. Little traffic reported. No history, no subscription upsell. Preview access is phased. |
| Own AppFunctions | Expose 2 or 3 functions (add reminder, save note) so Gemini can call the app later | Low cost. Pays off only when the Connected Apps preview admits the app. |
| Default assistant slot on Android | Technically possible | High effort for one person. Competes head-on with Gemini. |
| Gmail read | Not in 4 weeks | High. Verification plus yearly security assessment. |
| SMS read | Not unless the app is a money manager with on-device parsing | High. Play policy. |
| Account Aggregator | No | Blocked. Regulated entities only. |
| Accessibility-driven control of other apps | No | Blocked on Play. Removal risk. |
| Hosted browser agent | Possible to wire up as one tool | High. $0.1 to $2 and 9 to 17 minutes per task, 60 to 80% success, site blocks, unsettled terms position. |
| Calling other apps' AppFunctions or App Intents | No | Blocked. System assistants only. |

## 8. What a one-person team should not attempt

1. A general "one agent for all apps". The seat is taken by Gemini, Siri, ChatGPT and Muse, and the OS keeps the keys.
2. Any browser or computer-use stack, own or hosted, as a core feature.
3. Accessibility-service automation of other apps.
4. Autonomous payments. Even the labs hand off or ask per purchase.
5. Reading Gmail, SMS or bank data in the first year.
6. Competing on "we remember your facts" or on a daily brief. Both are free lab features in India now.
7. Building the product as a guest inside ChatGPT or Gemini. A guest tool is fine as an experiment; the home must be owned.
8. Human-in-the-loop concierge at Hulp's scale.
9. Being a memory layer for other assistants. That market moved to developers.
10. Relying on Hindi or Hinglish alone as the difference.

## 9. Most promising wedges for this founder

Given: a companion that remembers, web plus Android plus Telegram, cheap model, one builder, finding people to talk to as a stated main job.

**Wedge A: "Send it to me and I will not let it drop" (share-in plus follow-up plus hand-off)**
- What: the user shares anything into the agent (Android share sheet, Telegram forward, screenshot). The agent stores it, ties it to what it knows, comes back at the right time, and ends with a prefilled link the user taps.
- Why: it uses the only routes with no gatekeeper (2e, 2f). It costs chat-level tokens, not agent-level. Google has the push idea (email-in) but only in the US. It builds on the memory and background jobs already in place.
- What it must not be: a generic morning brief. Gemini gives that away since 17 Nov.
- Risk: lab feature creep. Extraction quality on a cheap model.

**Wedge B: one small-group job, finished end to end**
- What: in a Telegram group (or a shared link on web), turn "let's do something" into a fixed time and place, remember the group's habits, and close with one sanctioned action: a Swiggy Dineout table or a group food order, each person paying in Swiggy.
- Why: group memory is the one kind of context the labs do not hold, and OpenAI left the surface in July 2026. Swiggy is the one Indian rail a solo developer can officially reach. The narrow-job pattern is where startups survive.
- Risk: demand is unproven. OpenAI's exit can be read as "nobody wanted it". Swiggy approval is not guaranteed. Test with deep links first so the wedge does not wait on Swiggy.

**Wedge C (keep small, tie to B): introductions**
- What: "add someone you would get along with" inside a plan, double opt-in.
- Why: it needs a cross-user graph, which no single-user assistant has and no memory import can supply.
- Risk: the weakest evidence of the three. No retention numbers anywhere. Treat as an experiment inside B, not a launch feature.

Order: A first (ships in weeks, no permissions), B second (apply to Swiggy now), C only inside B.

## Could not verify

- Why OpenAI retired group chats in July 2026, and how much they were used.
- Meta AI's current abilities inside WhatsApp groups in India.
- Whether Jio Call Agent has launched, and with which partners.
- Any agent product from Flipkart or Airtel. Nothing found before the search budget ended.
- Usage or retention for Dots, Gemini Tasks, Alexa+ India, Sarvam Indus, Hulp, M.
- Muse: the 25% daily figure, the "2027" India statement and the list of live countries come from secondary sources that disagree.
- Which Indian apps Gemini screen automation supports, and which connected apps Gemini offers in India.
- What share of Indian Android users own a device that can run Gemini automation.
- Whether Swiggy has approved any consumer-facing third-party agent, its review time, and its rate limits.
- The exact date of the en banc denial (reported 10 Sep 2026), and any district court step after it. The court order and two law-firm pages returned 403.
- NPCI's Unified Agent Protocol: still only press reports. NPCI's AiNxt and AtOM platforms (10 Sep 2026) were seen in one secondary article.
- Current ChatGPT directory size: sources say 300 (Mar 2026), 4,000+ and 15,000.
- CASA assessment cost. Google's page does not state it.
- Apple: whether a third-party app can invoke other apps' intents. One search summary said no such API exists; the forum thread I read has no Apple reply.
- "About 80 apps installed, 10 used daily": secondary only. The eMarketer chart returned 403.
- 2026 survey data on people starting searches in assistants instead of apps, for India or globally. Not searched.
- New NN/g research in 2026 comparing chat and screens. Only the 2023 and older pieces were read.
- ChatGPT installs in India falling 21% in Q3 2026: one outlet (YourStory), not confirmed.
- Google Connected Apps supporting MCP only up to the 2025-11-25 spec: secondary.

## Open questions

1. Will Swiggy approve a consumer companion on the individual track, and on what terms about branding and data?
2. Does a group actually want an agent in its chat? A two-week Telegram test with five real groups would answer more than any source found.
3. When do Gemini checkout, ChatGPT Wallet or Muse payments reach India? That date ends the "local rails" edge.
4. How fast does Gemini screen automation spread beyond flagship phones in India?
5. Will Google admit a small Indian app to the Connected Apps preview, and does a connected app get any traffic?
6. How will Play review treat a notification-listener companion, given the 29 Oct 2026 policy update?
7. Does the district court in Amazon v. Perplexity reach contract and trespass claims, and does any Indian court take up agent access?
8. Do shared items plus follow-ups (Wedge A) lift day-30 return? Nobody has published this.
9. Is there any demand signal for portable memory among Indian consumers, or is it a developer-only need?
