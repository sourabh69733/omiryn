# Track 1: Who already does "an AI that represents a person to other people", and what happened

Research date: 5 December 2026. Written for a product decision, so failures are included.

## 0. How to read this file

Evidence labels used on every claim:

- **[F]** = I opened the page today (5 Dec 2026) and read the claim there.
- **[S]** = seen only in a search-result summary today; the page itself was not opened or refused the fetch. Treat as a lead, not a fact.
- **[M]** = from model memory, not rechecked today. Treat as unverified.
- **Inference** = my own reading, not a sourced fact.

Limits of this run:

- The shared web-search budget for this session ran out part way through. About 35 searches ran; everything after that came from opening known URLs directly. Some items in the brief could not be searched at all. They are listed under "Could not verify".
- Most traction numbers below are company claims repeated by press. None are audited.
- Aggregators (Dealroom, CB Insights, PitchBook, Tracxn) disagree with each other. Where I use them I say so.
- The earlier report (8 Nov 2026) did not cover this track. Only overlap: Character.ai Chapter 11 (12 Oct 2026) and "1:1 AI matchmaking pivoted or never shipped". Not repeated here.

## 1. Table of players

| Name | What it actually does | Who pays, price | Traction (with date) | Status | Source |
|---|---|---|---|---|---|
| **Delphi** | "Digital mind" of an expert, trained on their content. Visitors chat or call it. Access Groups give different audiences different data and limits. In 2026 the home page became a consumer Q&A place: "Get perspectives from people who get it". Blog pushes sharing the link in email signature, LinkedIn, job applications. | The owner pays. Pricing page today: Scaler $5k/yr, Scaler+API $10k/yr, Immortal custom. No free plan listed (FAQ mentions "a free Delphi"). Owners can paywall their Delphi. Third-party reviews in 2026 quote a free tier and $79 to $349/mo tiers [S], which conflicts with the live page. | $2.7M seed (Sep 2023), $16M Series A led by Sequoia (24 Jun 2025). "Thousands of creators with active digital minds" (Jun 2025). One creator: 2.5M+ questions answered, 1.2M+ minutes (Jun 2025). Dealroom: 36 staff, team down 25% in a year, revenue estimate under $1M, 280K site visits a month (2026, estimates). No total user or conversation count published. | Alive. Moving up-market on price and toward a consumer "library of minds". | [F] https://www.delphi.co/pricing (5 Dec 2026); [F] https://www.delphi.co/blog (post list with dates); [F] https://www.delphi.co/blog/how-matthew-hussey-scaled-his-expertise (26 Jun 2025); [F] https://tbpn-digest.vercel.app/story/2025-06-24/delphi-ceo-on-digital-clones-that-scale-personal-expertise-coaches-and-authors-generating-7-figure-revenues (24 Jun 2025); [F] https://dealroom.co/companies/delphi/ (2026); [F] https://sequoiacap.com/podcast/training-data-dara-ladjevardian (4 Dec 2026) |
| **Personal.ai** | Began as a consumer "personal AI / memory" you could message with. Now sells a model deployed inside a telecom operator's network. | Enterprises and carriers. Pricing page today says "Book a Carrier Briefing", no consumer price. Old consumer page still online. | Founder podcast: enterprise shift decided late 2023 [S]. CB Insights: $27.23M over 6 rounds, latest $14.13M Series A on 18 Dec 2025 [S]. | Alive, pivoted away from consumers. | [F] https://www.personal.ai/pricing (5 Dec 2026); [F] https://www.personal.ai/your-true-personal-ai; [S] https://frontlines.io/podcasts/suman-kanuganti; [S] https://www.cbinsights.com/company/personal-ai |
| **Sensay** | 2024: consumer "digital replicas" of people, dementia care angle, crypto token. 2026: interviews departing employees in Slack or Teams and turns their knowledge into an assistant. | 2026: companies. Price not shown. | 2024 company PR: 25,000 monthly users, $3M token sale (Mar to Apr 2024) [S]. 2026 site: "over 200 companies" [F]. | Alive, pivoted from consumer clones to enterprise offboarding. | [F] https://sensay.io/ (page dated 15 Nov 2026); [S] https://cryptoslate.com/press-releases/sensay-secures-3-million-in-groundbreaking-public-sale-outshining-competitors-with-launch-of-snsy-token/ (2 Apr 2024) |
| **Mindverse: Me.bot, Second Me** | Open-source "AI self" trained on your data (Mar 2025). Mobile app "Second Me - Your Digital Mind": an AI avatar with your voice and face that talks to people for you. Listing names hiring, sales, dating, consulting as "breaking the ice" uses. Share by QR. This is the nearest thing to the founder's idea that is live. | Owner pays. Pro $10/mo, Max $43/mo, plus "diamonds". | GitHub: 15.7k stars, 1.2k forks, last commit on master 19 Sep 2025 (repo looks stalled). US App Store: 4.6 from 153 ratings; another storefront shows "not enough ratings". Seed $5M (Apr 2024). Dealroom lists a $50M Series A in Jun 2026 led by Meituan; I could not confirm that from any primary source. No user count published. | Alive. Low visible traction (inference from rating counts). | [F] https://apps.apple.com/app/id6475769640; [F] https://apps.apple.com/ye/app/me-bot-ai-notes-chat/id6475769640; [F] https://github.com/mindverse/Second-Me and /commits/master/; [F] https://dealroom.co/companies/mindverse/; [F] https://arxiv.org/abs/2503.08102 (11 Mar 2025) |
| **Meta AI Studio creator AIs** | A creator's AI replies to fans' Instagram DMs and story replies, labelled as AI. | Free. Meta pays. | No usage number ever published that I could find. | Frozen. Meta update 10 Aug 2026: no new AI characters, no edits; existing ones stay. Earlier celebrity personas (Sep 2023) mostly shut by summer 2024; remaining AI profiles removed after a backlash (Jan 2025 [M] for the month). | [F] https://about.fb.com/news/2024/07/create-your-own-custom-ai-with-ai-studio/ (update dated 10 Aug 2026); [F] https://www.engadget.com/instagram-creators-can-now-make-ai-doppelgangers-to-chat-with-their-followers-220052768.html (29 Jul 2024); [F] https://en.ammonnews.net/print.php?id=77792 |
| **Tavus** | API for real-time talking video replicas. Also a consumer companion ("PAL"). | Developers and businesses: $0 to $975/mo, about $0.26 to $0.37 per minute. PAL $0 to $50/mo. | Site claims "2B+ interactions", "150,000+ users building" (5 Dec 2026). | Alive. Infrastructure, not a consumer "ask my AI" product. | [F] https://www.tavus.io/pricing |
| **HeyGen** | Avatar video generation. | Businesses. | $60M at $500M valuation, about $35M ARR, 40,000+ customers (Jun 2024). Later figures not checked. | Alive. Not a peer-to-peer product. | [F] https://en.wikipedia.org/wiki/HeyGen |
| **CarynAI (Forever Voices)** | Voice clone of an influencer as a paid "girlfriend". | Fans, $1 per minute. | $71,610 in the first week of beta, 1,000+ paying users (May 2023). | Dead. Company collapsed in late 2023 after the CEO's arrest [M]. | [F] https://fortune.com/2023/05/09/snapchat-influencer-launches-carynai-virtual-girlfriend-bot-openai-gpt4/ (9 May 2023) |
| **Viven** | Enterprise: each employee gets a twin built from email, Slack, docs. Coworkers ask it when the person is away. "Pairwise context and privacy" decides what each asker may see. Owner sees the full query log. | Employers. | $35M seed (15 Oct 2025). Named customers: Genpact, Eightfold. No 2026 numbers found. | Alive, early. | [F] https://techcrunch.com/2025/10/15/eightfold-co-founders-raise-35m-for-viven-an-ai-digital-twin-startup-for-querying-unavailable-coworkers |
| **Linktree** | Link in bio. AI features are for the creator only (Insights Chat reads their analytics). No visitor-facing "ask the creator's AI". | Creators, Pro and Premium plans. | 70M+ users (26 Mar 2026). | Alive. Has not shipped the visitor-side idea. | [F] https://www.netinfluencer.com/linktree-updates-ai-chat-tool-to-analyze-creators-own-performance-data-across-instagram-tiktok-and-youtube/ |
| **Popl, Blinq, HiHello** | Digital business cards. AI is on the owner's side (badge scan, contact enrichment). No visitor-facing assistant found. | Teams, per seat. | Not checked. | Alive. | [S] vendor comparison blogs, e.g. https://bl1nk.co/best-digital-business-cards (Nov 2026). Popl, Blinq, HiHello's own pages not opened. |
| **Bl1nk, Parsley, PingRep** | Small card vendors that do put an AI assistant on the card: it answers visitors from files and links the owner gave it, cites the source, collects the visitor's contact. | Bl1nk: free for one person; Pro $5 per person a month. | No user or engagement numbers. Bl1nk says most customers are in Lebanon, UAE, Saudi, Qatar. | Alive, tiny. | [F] https://bl1nk.co/digital-business-card (Nov 2026); Parsley and PingRep [S] |
| **Tobira** | For businesses mainly. Also offers "a personal agent with a public address where people and AI agents can reach you". | Businesses, $0 to $799/mo. | Own blog: 729 agents, 1,000+ signups (Sep 2026). | Alive, tiny. | [F] https://tobira.ai/; [F] https://blog.tobira.ai/agent-registry-landscape-2026/ (10 Jul 2026, reviewed 16 Oct 2026) |
| **Kiid AI, Meettap** | App Store listings found by search: each user has an AI that reflects them; "you decide who can talk to your AI". | Unknown. | Unknown. | Unknown. Both App Store pages returned 404 on 5 Dec 2026. | [S] https://apps.apple.com/app/id6752310161 ; https://apps.apple.com/il/app/meettap-your-ai-friends/id6753843105 |
| **Teaser AI** | Dating app. Each user got a personal AI that answered questions from potential matches. This is the founder's idea inside dating. | Free. | Launched Jun 2023 (Australia first). Pulled about 3 months later. | Dead (Sep 2023). CEO: "people were uncomfortable with the notion of the AI representing themselves"; "People just didn't understand who was who"; retention never healthy. Rebuilt as Mila, a compatibility-quiz coach. | [F] https://www.bestdatingapps.com/blog/teaser-ai-dating-app-pulls-plug/ (22 Sep 2023; secondary site quoting the CEO) |
| **Volar** | Dating app. Your bot chats with the other person's bot as a "first date"; both humans then read the transcript. | Free. | Launched Austin, Dec 2023, "over 3,000 users" at launch. About $2M seed [S]. | Dead (2024). One source says shut Sep 2024 for lack of funding [S]. | [F] https://www.scientificamerican.com/article/the-rise-of-ai-chatfishing-in-online-dating-poses-a-modern-turing-test/ (23 Oct 2025); [F] https://onlinepersonalswatch.com/category/volar/ (cites WSJ, Aug 2026: "a now-closed AI dating app") |
| **Boardy** | Voice and text "AI superconnector". It interviews you, keeps a private file, and proposes double opt-in intros. Founder says it "doesn't work for anybody"; it is a third party, not your agent. | Unclear. Jan 2026 deck: businesses "hire Boardy" at $10k/mo. Jun 2026: Boardy Pro (free for life to first 5,000) [S]. Sep 2026: founder says he dislikes subscriptions; sells "Boardy Qualified Meetings". | $3M pre-seed (Oct 2024), $8M seed (Jan 2025). Deck: 100,000 people talked to it (Jan 2026); "$4.4M ARR added in last four weeks of 2025" (deck claim, not verified). Sep 2026: 237,000 people talked to it; about 1,500 intros a day; about 20% of intros lead to a meeting both find useful. No Series A close found. | Alive. Monetisation still changing. | [F] https://www.eomag.io/article/boardy-launching (28 Sep 2026); [F] https://getleadwave.io/pitch-decks/boardy-pitch-deck; [F] https://techcrunch.com/2024/10/24/ai-networking-startup-boardy-raises-3m-pre-seed (24 Oct 2024); [F] https://www.upstartsmedia.com/p/would-you-trust-ai-to-help-raise (6 Jan 2026, says claims need "a healthy dose of salt") |
| **Series** | AI social network inside iMessage. You text who you are and who you want; it sends a carousel of people; you open a private chat. | No price found. | $5.1M pre-seed (24 Apr 2026). 750+ campuses. "82% day-30 retention of activated users" (company claim). | Alive. | [F] https://techcrunch.com/2026/04/24/two-college-kids-raise-a-5-1-million-pre-seed-to-build-an-ai-social-network-in-imessage/ |
| **Ditto** | AI matchmaker over iMessage for colleges. One match every Wednesday with time and place. | No price found. | 150,000 signups; about 20% of matches lead to a date; $9.2M seed; 12 staff (6 Aug 2026, company figures). | Alive. | [F] https://techcrunch.com/2026/08/06/gen-z-dating-apps-like-ditto-ditch-swiping-in-favor-of-ai-matchmaking/ |
| **Known** | Voice interview with an AI matchmaker, one match at a time, it books the date. | User, $15 per confirmed date. | $10M+ (Forerunner, NFX, Pair). Launched Feb 2026, Bay Area only. 50% of proposed dates accepted (company claim). About 6,500 users mid-2026 [S]. | Alive. | [F] https://www.globaldatinginsights.com/featured/ai-voice-based-dating-app-known-raises-10-million/ (6 May 2026) |
| **Sitch** | AI matchmaker ("Hailey"), about 50 questions, opens a group chat when both accept, then leaves. | User, $89.99 for 3 setups up to $159.99 for 8. | $6.7M to $7M raised. "Tens of thousands" of users (Aug 2025). About 35,000 members in 5 US cities (company claim, Apr 2026). App Store complaints: few or no matches, AI forgets preferences. | Alive. | [F] https://www.globaldatinginsights.com/news/sitch-reaches-6-7m-in-funding-and-tens-of-thousands-of-users/ (11 Aug 2025); [F] https://techcrunch.com/2025/06/25/sitch-wants-to-fuse-human-personality-and-ai-for-matchmaking; [F] https://www.vidaselect.com/sitch-dating-app-review (19 Apr 2026; written by a competitor) |
| **Amata** | NYC AI matchmaker. Tell your story, it picks a person, sets time and venue, debriefs after. | Price not shown. | None published. | Site live with 2026 footer. | [F] https://www.amata.ai/ |
| **Overtone** | Hinge founder's AI and voice matchmaking "service". No profiles, no swipes. | Unknown. | Match Group backed (Dec 2025). $18M seed (Jul 2026) [S]. Not broadly launched as of Jul 2026 [S]. | Pre-launch. | [F] https://techcrunch.com/2025/12/09/hinge-ceo-steps-down-to-launch-overtone-an-ai-dating-app; [S] https://www.fastcompany.com/91574215/hinge-founders-new-dating-app-lets-ai-be-your-matchmaker-theres-already-a-waitlist-overtone |
| **Happenstance** | Search your own network in plain English ("who do I know at X"). Has an MCP server and API. Does not speak for you. | User, Pro $30/mo. | "500,000+ people" (own site, 2026). Funding small and unclear across sources. | Alive. | [F] https://happenstance.ai/about |
| **Clay, now Mesh** | Private relationship manager with an AI helper ("Nexus"). Does not speak for you. | User. | "192M relationships managed" (not users). Footer: Automattic. | Alive under Automattic. | [F] https://me.sh/ (clay.earth redirects there) |
| **Tinder "Chemistry"** | Curated daily matches from questions and, with consent, camera roll. A matchmaker, not an agent that speaks for you. | Match Group. | Unveiled broadly Mar 2026, US and Canada [S]. | Rolling out. | [S] https://www.globaldatinginsights.com/featured/dating-apps-turn-to-ai-to-reverse-swipe-fatigue-and-revive-growth/ (8 Jan 2026, [F] for "testing" status) |
| **Bumble "Bee"** | Private chat with an AI that learns you, then proposes a match with a reason. Not agent to agent. | Bumble. | Announced 12 Mar 2026, internal pilot. Bumble taken private for $1.3B in Oct 2026 and the founder left the CEO role [S]. | Pilot. The 2024 "your concierge dates other concierges" idea [M] has not shipped. | [F] https://techcrunch.com/2026/03/12/bumble-introduces-an-ai-dating-assistant-bee/; [S] https://dealroom.co/news/167556-bumble-goes-private-in-1-3b-ithaca-deal-as-founder-exits-ceo-role/ |
| **Grindr "Wingman"** | Chat assistant with tips. Early reports said one wingman might talk to another user's wingman. | Grindr. | Beta. A hands-on review found mostly canned tips [S]. | No evidence the agent-to-agent part shipped. | [S] https://tech.yahoo.com/ai/articles/grindr-upcoming-ai-wingman-chatbot-171544661.html (fetch refused) |
| **Rizz and other "wingman" reply helpers** | Suggest replies you send yourself. A coach, not a stand-in. | Users. | Rizz about 1.5M monthly users in 2024 (via Time). | Alive. | [F] https://www.scientificamerican.com/article/the-rise-of-ai-chatfishing-in-online-dating-poses-a-modern-turing-test/ |

## 2. Notes by group

### 2.1 Digital minds and clones

Facts:

- Every clone company that started with ordinary consumers has moved to a paying organisation. Personal.ai now sells to telecom carriers [F]. Sensay now sells employee offboarding to companies [F]. Viven started enterprise-only [F].
- Delphi is the one that kept the "person as a chat page" product, and it sells to people with an audience. Lowest listed price today is $5,000 a year [F]. CEO positioning (17 Nov 2025): built for "people whose relationships and opportunities depend on what they know and how they think" [F].
- Delphi is clearly reaching toward the founder's use case. Blog posts: "How to Share Your Delphi" (9 Mar 2026: put the link in meeting invites, email signature, LinkedIn) [F]; "How to Use Your Delphi to Stand Out When Applying for a Job" (30 Mar 2026) [F]; "Access Groups" (19 Aug 2025: Just Me, Insiders, registered users, anonymous users, each with its own data and limits) [F]. On 4 Dec 2026 the CEO said he wants everyone to have a digital mind, that it could replace a personal website, a LinkedIn profile or a cold email, and that a job candidate had talked to his Delphi before the interview [F].
- None of those Delphi posts contains a single number on whether recipients actually chat [F]. The job-application post has no recruiter data or testimonial [F].
- Delphi's early reception: three cease-and-desist letters, critics called it immoral; some owners worry it makes them look inauthentic or that it will say something wrong (CEO, 4 Dec 2026) [F]. A celebrity launch in 2026 drew comments like "a magic 8 ball" and "a black mirror episode" (reported by a competitor's blog, 11 May 2026) [F: https://dewey-labs.beehiiv.com/p/delphi-alternatives].
- Meta gave every creator a free "AI me" for DMs in Jul 2024, then froze creation and editing on 10 Aug 2026 [F]. Meta never published adoption.
- Second Me (Mindverse) is the only live product I found whose store listing sells an AI stand-in to ordinary people for first contact ("breaking the ice": hiring, sales, dating, consulting), shared by QR [F]. Its open-source repo has had no commit on master since 19 Sep 2025 [F].
- Link-in-bio and business-card leaders have not added a visitor-facing AI. Linktree's AI is creator-side only [F]. Only very small card vendors put a chatbot on the card [F, S].

Inference:

- A free, distribution-rich version (Meta) and a well-funded premium version (Delphi) both exist, and neither has produced a public visitor-engagement number. If the numbers were good they would probably be in the marketing.
- Delphi going up to $5k a year suggests cheap self-serve owners did not pay off. Dealroom's 25% team shrink and sub-$1M revenue estimate point the same way, but those are aggregator estimates.

### 2.2 AI networkers and matchmakers

Facts:

- The products with funding and growth in 2026 (Boardy, Series, Ditto, Known, Sitch, Amata, Overtone) all use the same shape: one AI interviews each person privately, holds what it learned, and proposes a double opt-in introduction. The AI is a go-between, not a stand-in. Boardy's founder says it "doesn't work for anybody" and uses discretion about what it shares (28 Sep 2026) [F].
- The two products that let a personal AI speak for a user to another user both died fast: Teaser AI (Jun to Sep 2023) and Volar (Dec 2023 to 2024) [F].
- Teaser's stated reasons are the most relevant evidence in this file: users could not tell who was speaking, were uncomfortable being represented by an AI, expected a coach, and did not come back [F, secondary source].
- No big dating app has shipped agent-to-agent conversation. Tinder Chemistry and Bumble Bee are private-interview matchmakers [F, S].
- Outcome numbers, all company claims: Boardy about 20% of intros lead to a useful meeting [F]; Ditto about 20% of matches lead to a date [F]; Known 50% of proposed dates accepted [F]; Series 82% day-30 retention of activated users [F].
- Who pays: per introduction or per date (Known $15, Sitch about $20 to $30 per setup), or a business buyer (Boardy). Nobody charges the person being represented a subscription and shows it working. Boardy's founder: "I philosophically don't like the idea of charging every user a subscription fee" [F].

### 2.3 Agent-to-agent standards

**Google A2A and agent cards.** Announced Apr 2025, moved to the Linux Foundation Jun 2025 [F: https://en.wikipedia.org/wiki/Agent2Agent]. Stable v1.0 in Mar 2026 with signed Agent Cards; joined the Agentic AI Foundation in Aug 2026 [F: https://credal.ai/blog/what-happened-to-a2a-protocol, updated Nov 2026]. Project site lists "170+" partners [F: https://a2a-protocol.org/latest/]. Microsoft (Azure AI Foundry, Copilot Studio) and AWS (Bedrock AgentCore) support it; OpenAI had not announced native support as of Nov 2026 [F, credal]. Real use is enterprise agent-to-agent inside and between companies. The site says nothing about agents that represent an individual person [F]. No count of production deployments is published.

**MCP.** Launched by Anthropic 25 Nov 2024; adopted by OpenAI (Mar 2025) and Google (Apr 2025); donated to the Agentic AI Foundation in Dec 2025. Mid-2026: more than 10,000 servers in production and 97M+ SDK downloads a month; new spec revision 28 Jul 2026 [F: https://en.wikipedia.org/wiki/Model_Context_Protocol]. The official registry held about 9,652 server records in late May 2026 [F: https://blog.tobira.ai/agent-registry-landscape-2026/]. MCP connects an assistant to a tool or data source. It is by far the most adopted of the three. It is the practical way to let someone else's assistant "ask about me" today (Happenstance already ships an MCP server [F]; Second Me announced MCP support in 2025 [S]). It has no notion of a personal profile or per-asker privacy; that would be the app's job.

**NANDA (MIT).** A research-led design for a decentralised "index" of agents with signed "AgentFacts" [F: https://arxiv.org/abs/2508.03095, v3 20 Oct 2025]. First public summit reported for 9 to 11 Apr 2026 [S]. A hackathon node I opened showed 0 registered agents [F: https://nandaatlas.link/]. I found no production adoption. Status: research and hackathons.

**Agent identity and "personal agent profile" proposals.** OpenID Foundation whitepaper "Identity Management for Agentic AI" (Oct 2025) says agents today often impersonate the user and that this should be replaced by explicit "on-behalf-of" delegation where the agent stays identifiable as distinct from the person; it calls consumer consent via OAuth 2.1 the base [F: https://openid.net/wp-content/uploads/2025/10/Identity-Management-for-Agentic-AI.pdf]. A Jul 2026 survey counts 15+ unconnected registries (A2A cards, MCP registry, NANDA, AGNTCY, GoDaddy's Agent Name Service, DNS-AID, ERC-8004, Microsoft Entra Agent ID, Google and AWS registries); in an ERC-8004 field study only 3 to 15% of registrations had a valid file and live endpoint [F: https://blog.tobira.ai/agent-registry-landscape-2026/]. I found no adopted standard for "a personal agent profile that answers questions about its owner under the owner's privacy rules". All registries are about services and enterprise agents.

Inference: "my agent answers your agent" is technically possible now (an MCP server or an A2A card per user). There is no standard to wait for and no demand signal from the standards side. Build it for humans first; an MCP endpoint is a cheap add-on later.

### 2.4 Research

**How accurately can an AI answer as a specific person?**

- Park et al., "Generative Agent Simulations of 1,000 People", v1 15 Nov 2024; retitled "AI Simulations Grounded in Rich Self-Reports Increase Accuracy and Reduce Distortion", v4 16 Nov 2026. 1,052 US adults, two-hour interviews. General Social Survey accuracy: demographics-only 60.4%, interview-based 69.4%, interview plus survey 72.8%, fine-tuned open model 75.2%. The people themselves agreed with their own answers two weeks later 79.5% of the time. Interviews helped with attitudes and personality, not with incentivised economic choices [F: https://arxiv.org/abs/2411.10109].
- Peng, Toubia et al., "Digital Twins as Funhouse Mirrors" (v1 23 Sep 2025, v5 19 Apr 2026). 19 pre-registered studies, 164 outcomes, twins built from 500+ answers per person. Average correlation with the real person r = 0.20; only modestly better than a generic model. Five distortions: too little individuality, stereotyping, representation bias, ideological bias, hyper-rationality. Authors advise against early deployment [F: https://arxiv.org/abs/2509.19088].
- Pew Research Center, "Can AI Stand In for Human Survey-Takers? Not Really" (30 Sep 2026). Twins of real panelists using their demographics and prior survey answers. Average error 12.4 points across nearly 300 questions; over 15 points on about 28% of questions; stereotyping (model said 97% of Hispanic adults likely to follow the World Cup, real 43%) [F: https://www.pewresearch.org/wp-content/uploads/sites/20/2026/09/pl_2026.09.30_silicon-samples_report.pdf, pages 1 to 7]. Note this is group-level error, not per-person accuracy.
- Ye et al., "Can Your AI Twin Meet People for You?" (v1 21 Nov 2026, v2 1 Dec 2026). Twins of 710 real people from the CANDOR conversation corpus, 5,680 simulated first conversations. A twin-to-twin conversation predicted whether the real pair liked each other at ρ = 0.277, against 0.321 from the real conversation. Copying the person's speaking style (steering, LoRA) did not help and in one round hurt. A persona-prompted twin did not capture its owner's judgment [F: https://arxiv.org/abs/2611.28692]. Preprint, not peer reviewed.

Inference from these four: a twin is fairly good at stated facts and attitudes the person has already told it, weak at predicting new opinions or choices, and drifts toward stereotypes. For "ask my AI about me" this argues for answering only from what the owner actually said, saying "I don't know, ask them" otherwise, and never guessing opinions.

**How do people feel about talking to someone's AI, or being represented by one?**

- Hu et al., "When Your Boss Is an AI Bot" (CHI 2026; 23 participants in design workshops). Trust in a clone is borrowed from trust in the person and is fragile. Being sent to a clone for a one-to-one reads as "you are not worth my time" ("If you can't be bothered to work with me at all, then why would I respect you?"). Accepted for quick facts, filling gaps when the person is away, and prep; rejected where impression or emotion matters. Less human-looking forms (text, orb) felt less deceptive [F: https://arxiv.org/html/2509.10993]. Small, speculative, workplace only.
- Purcell et al., iScience (20 Nov 2025), N = 1,637. In one-shot trust games, disclosing that a message was AI-assisted did not significantly lower trust; AI-assisted messages were slightly less authentic in tone [F: https://pmc.ncbi.nlm.nih.gov/articles/PMC12765382/]. Low-stakes and transactional only.
- Teaser AI's field result (2023): users were uncomfortable with an AI representing them [F, secondary].
- Dating surveys (via Scientific American, 23 Oct 2025): 26% of US singles used AI to help with dating in 2025 (Match and Kinsey); six in ten dating-app users think they have met an AI-written conversation (Norton) [F]. Earlier report: 64% would not date someone who regularly uses AI.
- Older anchors, not rechecked today [M]: Jakesch et al., CHI 2019 (profiles suspected of being AI-written are trusted less when mixed with human ones); Hohenstein et al., Scientific Reports 2023 (suspecting a partner of using AI replies lowers how they are judged); Lee et al., CSCW 2023, "Speculating on Risks of AI Clones" (interviewees fear clones misrepresenting them and fragmenting their identity).
- I did not find a Pew or similar survey that asks people directly whether they would let an AI represent them to other people, or whether they would talk to an acquaintance's AI.

## 3. Plain answers

### 3.1 Is anyone doing the plain consumer, peer-to-peer version?

Fact: I found no product at scale where an ordinary person shares a link and a new acquaintance asks their AI about them.

Closest live attempts:

1. Second Me app (Mindverse): sells exactly this framing ("breaking the ice"), QR share, $10 to $43 a month. Low visible traction: 153 US ratings, stalled open-source repo [F].
2. Delphi: same mechanics, but priced and positioned for experts ($5k a year). Now nudging professionals to share the link with contacts and recruiters. No engagement data [F].
3. Small card vendors (Bl1nk, Parsley, PingRep) for business contacts. No data [F, S].
4. Tobira "personal agent with a public address". 729 agents in total [F].

Tried and failed, or tried and left:

- Teaser AI (dating, 2023): the same idea, dead in 3 months. Owner discomfort and visitor confusion [F].
- Volar (dating, 2023 to 2024): agent talks to agent, dead in about a year [F].
- Personal.ai and Sensay: began with consumer personal AIs, left for enterprise [F].
- Meta creator AIs: free, in the world's largest DM product, frozen after two years with no numbers [F].

So the honest answer is "both". The plain acquaintance version has not had a clean, well-run test. But every neighbouring version has been tried, and the ones aimed at ordinary people either died or pivoted. The reasons that show up in the evidence are: owners uneasy about being represented, visitors unsure who they are talking to, weak repeat use, and no payer.

Inference: the idea is not undiscovered. It is unproven, with two warning precedents (Teaser, Volar) and one large competitor (Delphi) openly heading toward it from above.

### 3.2 Visitor side: do people who get such a link actually chat?

Fact: no one publishes open rate, share of visitors who send a message, messages per visitor, or drop-off. I looked at Delphi's pricing page, home page, six blog posts and a CEO interview, Meta's announcement and update, and the Second Me listing. None has it.

What exists:

- Delphi CEO (4 Dec 2026): a "top-of-funnel" Delphi may get "a couple questions"; a coaching Delphi has had a six-hour call. Voice-first users are "5x more likely to return" [F]. These are anecdotes.
- One Delphi creator with 12M+ followers: 2.5M+ questions, 1.2M+ minutes (Jun 2025) [F]. That is fan demand for advice, not acquaintances asking about a person.
- Second Me listing: one candidate "chatted with it for 19 minutes" [F]. Marketing anecdote.
- CarynAI: fans paid $71,610 in a week at $1 a minute (2023) [F]. Parasocial demand, not acquaintance demand.
- Matchmaker outcomes (20% useful, 20% date, 50% accept) measure the go-between model, not the link model [F].

Inference: depth of use tracks how much the visitor already wants something from the owner (advice from an expert, attention from a celebrity, a job from a hiring manager). A new acquaintance has weak pull. This is the single biggest unknown for the founder's idea, and it can only be answered by a test with real links.

### 3.3 What the survivors share, what the dead share

Survivors (alive and funded or paid):

- The asker has a strong reason to ask: the owner is an expert, a coach, a hiring manager, or a colleague who is away (Delphi, Viven, Sensay 2026).
- Or the AI is a neutral go-between that interviews both sides and only connects on double opt-in (Boardy, Series, Ditto, Known, Sitch). It never speaks as the person.
- A payer who gets a clear return: the expert, the employer, or a fee per date or meeting.
- The AI works as coach or matchmaker. Reply helpers like Rizz reached 1.5M users; stand-ins did not.

Dead or pivoted:

- AI speaks as an ordinary person to a peer (Teaser, Volar).
- Consumer clone with no payer and no reason for others to visit (Personal.ai's and Sensay's first versions).
- Supply pushed by a platform without pull from visitors (Meta personas and creator AIs).
- Novelty revenue with no retention or governance (CarynAI).

### 3.4 Closest competitors and the open gap

1. **Delphi.** Same mechanics (link, chat, per-audience access, owner sees what people ask). Different owner (expert with content), different price ($5k a year), and the owner must upload content. Risk: it moves down-market; it already markets job-seeker and "replace your LinkedIn" uses.
2. **Second Me (Mindverse).** Same pitch to ordinary people, avatar and voice first. Low visible traction. Shows the pitch alone does not pull users.
3. **Boardy and Series.** Not the same product, but they own the job "meet relevant new people through an AI that knows me", with a model (third-party go-between, double opt-in) that has evidence behind it.
4. **Viven.** The enterprise twin. Best public design for privacy: rules per asker-and-owner pair, and the owner can read every question asked. Worth copying.
5. **Teaser AI and Volar.** Dead, but they are the nearest true tests of "my AI answers for me to a peer".

Open gap (inference, not fact): nobody combines (a) an ordinary person, (b) a profile that builds itself from ordinary companion chats instead of uploads, (c) per-asker privacy with an owner-visible question log, (d) a link the visitor can use with no app, at consumer price. The founder's product already has (b), which Delphi and Second Me lack. What the gap does not have is any evidence that visitors want it. The evidence on the other side (Teaser, the CHI 2026 study) says an AI that answers factual, low-stakes questions and then hands off to the human is tolerated, and an AI that replaces the first real conversation is resented.

## Could not verify

- Any visitor-side funnel number (open rate, share who chat, messages per visitor) for any product. None is public.
- Delphi's current free tier and mid-price plans. Reviews say they exist; the live pricing page lists only $5k and $10k a year and "Immortal".
- Delphi's total users, conversations, revenue. Dealroom's "under $1M revenue" and "team down 25%" are estimates.
- Mindverse's $50M Series A (Jun 2026) and any Second Me user count. Only Dealroom lists the round; one search summary attached an odd detail to it. The Dec 2025 "Second Me social network" press release would not load.
- Whether Meta's 10 Aug 2026 freeze also covers creator AIs in DMs. The update text only says "AI characters".
- Personal.ai's funding totals and the reason for its pivot (podcast page returned 429; CB Insights returned 403).
- Boardy's "$4.4M ARR added in four weeks", its Series A, the Boardy Pro price, and Boardy Ventures. Deck and founder posts only.
- Series' 82% day-30 retention, Ditto's 150,000 signups, Known's 50% acceptance, Sitch's 35,000 members. All company claims.
- Teaser AI's shutdown reasons from a primary outlet. I only have a secondary site quoting the CEO.
- Volar's exact shutdown date and reason, and Snack's AI-avatar status.
- Bumble take-private terms, Tinder Chemistry rollout and results, Grindr Wingman's agent-to-agent status. Search summaries only.
- Not researched at all because the search budget ran out: LinkedIn's 2026 AI features, Gigi, Intro-type apps, Bento, Beacons, MyTwin-type products, Character-style personas of real people, "chat with my resume" bots, Kiid AI and Meettap (App Store pages now 404), whether ChatGPT, Gemini or Meta Muse have any "let others ask my AI" feature.
- The [M] items in this file: CarynAI's collapse, Wolfe Herd's 2024 "concierge dates concierge" remark, the month Meta removed its AI profiles, and the Jakesch, Hohenstein and Lee papers.
- NANDA's real adoption. I saw one hackathon node with 0 agents; the official site was not opened.

## Open questions

1. Of 100 people who receive an "ask my AI" link from a new acquaintance, how many open it, how many send one message, how many send three? No public benchmark exists. A small real-link test is the only way to know.
2. What does the visitor get that a two-line bio or a LinkedIn page does not? In every surviving product the visitor wants something specific from the owner.
3. Do owners feel exposed? Teaser's users did. Would a visible question log and "ask me directly" fallback fix that, as Viven assumes?
4. Would the go-between shape (the agent knows both people and introduces them on double opt-in) do the founder's actual job better than a public link? It is the shape with 2026 evidence, and the founder's product already has matching.
5. Who pays? Per-intro and per-date fees and business buyers are the only models seen working. No one shows a consumer paying to be represented.
6. How far down-market will Delphi go, and will LinkedIn or a large assistant add "ask about this person"? Not checked in this run.
7. Does answer accuracy matter to visitors as much as tone? Research says twins are decent on stated facts and poor on new opinions. Should the agent refuse to guess?
8. Is there any India-specific signal? Every player above is US, Singapore or Middle East. I found nothing on Indian users and AI stand-ins.
