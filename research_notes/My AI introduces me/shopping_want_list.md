# Track 3: AI shopping agents and "lifestyle" lists, world and India (as of 5 Dec 2026)

## How to read this

- Research run on 5 Dec 2026. Earlier work read first: `reports/Personal AI agent for daily life.md` and `research_notes/Personal AI agent for daily life/transactions_and_integrations.md` (8 Nov 2026). This file does not repeat them. It says what changed and goes deeper on shopping.
- **Method limit (important):** the shared web search budget ran out after about 10 searches. Everything after that came from direct page fetches of primary pages (company docs, programme terms, regulator PDF) and of one trade aggregator (agenticcommercedaily.com, formerly stellagent.ai) used as an index. Items that rest only on that aggregator or on blogs are marked **[secondary]**. Items I could not open are listed under "Could not verify".
- **Fact** = stated on the cited page. **Inference** = my reading. They are kept apart.
- Dates in brackets are the source's date, or "fetched 5 Dec 2026" where the page shows no date.

---

## 0. What changed since 8 Nov 2026, and what the earlier report missed

| # | Item | Why it matters for this idea | Source |
|---|---|---|---|
| 1 | **Missed earlier:** Swiggy opened "Builders Club" (announced 23 Apr 2026). Its access page now has a **Developer track for "solo developers and indie hackers"**. Local development is self-serve and free; production needs an application and review. The earlier note quoted the old GitHub line "third-party app development is not permitted". | The one Indian shopping surface a solo developer can apply to today. | [Swiggy Builders access](https://mcp.swiggy.com/builders/access/), [developer quickstart](https://mcp.swiggy.com/builders/docs/start/developer/) (fetched 5 Dec 2026); launch date from [aggregator, 24 Apr 2026](https://agenticcommercedaily.com/swiggy-builders-club-ai-commerce-stack/) [secondary] |
| 2 | **Missed earlier:** Zepto has a public remote MCP at `https://mcp.zepto.co.in/mcp` with search, cart, real orders, order history. Payment: COD, UPI link, cards, Zepto Cash, UPI Reserve Pay. | Second quick-commerce surface with real tools. | [github.com/zeptonow/mcp](https://github.com/zeptonow/mcp) (fetched 5 Dec 2026) |
| 3 | **New (30 Nov 2026):** Amazon v. Perplexity. Judge Chesney let Amazon's CFAA claim go ahead for Comet on iPhone/iPad, because there "it is Perplexity's servers, not the user's iPhone or iPad, that are the direct point of contact with Amazon's servers" and the user's Amazon login is copied to Perplexity's cloud. The desktop CFAA claim was dismissed. California computer-fraud and contract-interference claims go ahead. Discovery stay lifted. Not a liability finding. | A mobile agent that logs into shopping apps from its own servers is exactly the architecture that survived dismissal. | [TechJack Solutions, 1 Dec 2026](https://techjacksolutions.com/ai-brief/amazon-perplexity-cfaa-ios-comet-ruling-proceeds/) [secondary, cites Courthouse News and Law360]; earlier steps: [EFF, Aug 2026](https://www.eff.org/deeplinks/2026/08/appeals-court-agrees-eff-building-web-browser-doesnt-violate-cfaa) |
| 4 | **New (24 Nov 2026):** Cashfree Wallet and "AgentPay MCP". Prepaid wallet under Cashfree's RBI PPI licence; user sets budget, count and validity once; agent pays without seeing card or UPI details. Only bill payments (BBPS) are live; e-commerce, food, grocery "under testing". Claim: 100+ personal agents and bot builders integrated. | A third Indian agent-payment rail with public docs, but not for shopping yet. | [Cashfree docs](https://www.cashfree.com/docs/tools-ai/agentpay-mcp/overview) (fetched 5 Dec 2026); [aggregator, 25 Nov 2026](https://agenticcommercedaily.com/cashfree-wallet-ai-agent-payments/) [secondary] |
| 5 | **Update:** NPCI's Unified Agent Protocol still has no public spec or launch date (as of 5 Nov 2026). It did not launch at GFF 2026. Narrow agent-payment pilots were reported there (Amazon Pay "Smart Wallet" with ixigo flights; L&T Finance with Pine Labs). | "Agent pays by UPI" is still partners-only. | [Appbrew, 20 Nov 2026](https://www.appbrew.com/blogs/ai-agents-and-upi) [secondary]; [RevRag, 25 Sep 2026](https://www.revrag.ai/resources/blog/npci-unified-agent-protocol-banking-apps) [secondary, vendor blog, no primary links] |
| 6 | **Missed earlier:** ASCI "Guidelines for Responsible Labelling of Synthetically Generated Content in Advertising" (signed 17 Sep 2026, released 29 Sep 2026). Clause 2F: AI used "for paid or sponsored product suggestions ... must specifically be labelled as 'sponsored by'". Its own example is a chatbot recommending a moisturiser. In force 3 months after publication (about 29 Dec 2026). | Direct rule on a chat agent that recommends products for money. | [ASCI PDF](https://www.ascionline.in/wp-content/uploads/2026/09/Guidelines-for-Responsible-Labelling-of-Synthetically-Generated-Content-in-Advertising.pdf) (read in full); [afaqs, 29 Sep 2026](https://www.afaqs.com/news/advertising/asci-releases-guidelines-for-responsible-labelling-of-ai-generated-ad-content-12589347) |
| 7 | **Missed earlier:** OpenAI retired the first Instant Checkout on 24 Mar 2026 and moved to discovery, with merchants using their own checkout. | The best-funded "buy in chat" attempt was pulled back within six months. | [OpenAI, 24 Mar 2026](https://openai.com/index/powering-product-discovery-in-chatgpt/) |
| 8 | **Missed earlier:** Google tested a Flipkart "Buy" button in Gemini and AI Mode in India (26 Sep 2026). Google Universal Cart launched 15 Oct 2026, US only, with price-drop and restock alerts across retailers. | The exact "one list across stores with price alerts" feature now ships free from Google (US). India is next in line through Flipkart. | [TechCrunch, 26 Sep 2026](https://techcrunch.com/2026/09/26/google-tests-buying-from-walmart-owned-flipkart-through-gemini-and-ai-mode-in-india/); [Google, 15 Oct 2026](https://blog.google/products-and-platforms/products/shopping/universal-cart-launch/) |
| 9 | **New (late Nov to 3 Dec 2026):** Black Friday agent data (agents at 55% of retailers but "well under 1%" of purchases); OpenAI "dots" agent opens to Plus users with Korean shopping partners; ChatGPT Wallet in the US (13 Nov); a Korean credential-based shopping agent (Pickle) topped app charts and got blocked by platforms within weeks. | Real usage is tiny; logged-in agents get blocked fast. | Aggregator pages dated 24 Nov to 4 Dec 2026, section 1 and 5 [secondary] |
| 10 | **Missed earlier:** Shopify's Global Catalog is reachable by any agent over MCP without an API key. Cuelinks (Indian affiliate network) has a public API and an MCP server for AI agents. | Two legal product/link sources a solo developer can use today. | [shopify.dev/docs/agents/catalog](https://shopify.dev/docs/agents/catalog); [developers.cuelinks.com](https://developers.cuelinks.com); [mcp.cuelinks.com](https://mcp.cuelinks.com) (all fetched 5 Dec 2026) |
| 11 | **Current:** Amazon India advertising fee schedule dated Nov 2026 (section 6). | Base for the money maths. | [Amazon Associates India fee page](https://affiliate-program.amazon.in/help/node/topic/GRXPHT8U84RAYDXZ) |

---

## 1. Where agentic commerce really stands (world)

### Summary table

| Player | Status on 5 Dec 2026 | Real numbers | What an outside small developer can plug into |
|---|---|---|---|
| **OpenAI / ChatGPT** | Instant Checkout v1 retired 24 Mar 2026: "did not offer the level of flexibility that we aspire to provide"; merchants use their own checkout; ACP extended to product feeds for discovery ([OpenAI, 24 Mar 2026](https://openai.com/index/powering-product-discovery-in-chatgpt/)). New agent "dots" launched 29 Sep 2026; ChatGPT Wallet in the US from 13 Nov 2026 (cards tokenised with Amex, Chase, Mastercard, Visa; user approves each purchase); dots opening to Plus users worldwide with 8 Korean partners on 3 Dec 2026, only Gmarket allowing logged-in buying, the rest recommend and hand off ([aggregator, 4 Dec 2026](https://agenticcommercedaily.com/openai-dots-korea-shopping-partners/) [secondary]). | Uptake of v1 was tiny: about 30 Shopify merchants live by Feb 2026 per Forrester, or "roughly a dozen" in another account ([search summary of trade blogs](https://www.digitalsilk.com/digital-trends/digital-trends-chatgpt-ecommerce/) [secondary, counts conflict]). OpenAI gave no usage numbers. | Nothing for a third-party agent. ACP is merchant-side (feeds). A small app can build a ChatGPT app, which helps distribution, not shopping. |
| **Google** | UCP announced 11 Jan 2026. UCP checkout in AI Mode and Gemini for "select merchants"; eligibility US, Canada, Australia. Universal Cart launched 15 Oct 2026, US only: cross-retailer cart, price-drop and restock alerts, Google Pay checkout or hand-off to the merchant cart ([Google, 15 Oct 2026](https://blog.google/products-and-platforms/products/shopping/universal-cart-launch/); [Cyberdunes, 17 Oct 2026](https://www.cyberdunes.com/blog/news/google-agentic-checkout-universal-cart/) [secondary]). | None published. Shopping Graph "60 billion listings" is a catalogue size. | UCP on Google is for merchants with a Merchant Center account, by waitlist ([Google developers](https://developers.google.com/merchant/ucp), fetched 5 Dec 2026). No path for an outside agent to use Google's cart. |
| **Amazon** | Closed to outside agents, open to its own. Rufus merged with Alexa+ as "Alexa for Shopping" for US users on 13 May 2026 [secondary]. Buy for Me: 100M+ products from 400,000+ merchants by Mar 2026, with 180+ brands complaining they were listed without consent ([aggregator, 4 Apr 2026](https://agenticcommercedaily.com/amazon-rufus-buy-for-me-alexa-plus/) [secondary]). robots.txt blocks 99 named bots including ChatGPT-User, PerplexityBot, ClaudeBot, GoogleAgent-Shopping (checked 25 Nov 2026); Amazon blocked Meta's Muse agent in Sep 2026; yet Amazon buys ads inside ChatGPT ([aggregator, 25 Nov 2026](https://agenticcommercedaily.com/amazon-chatgpt-ads-black-friday-crawler-block/) [secondary, cites Digiday 24 Nov 2026]). | Amazon's own claims: 300M customers used Rufus in 2025; about $12B incremental annualised sales (Q4 2025 call); MAU up 115% year on year (Q1 2026 call) [secondary summaries of earnings calls]. | Only the Associates programme (affiliate links, Creators API). No agent API. Automated access to accounts is being litigated. |
| **Amazon v. Perplexity** | Mar 2026 injunction; 4 Aug 2026 Ninth Circuit vacated it (the user, not Perplexity, accesses Amazon on desktop); 30 Nov 2026 district court: CFAA claim proceeds for iOS cloud browser, desktop CFAA dismissed, state and contract-interference claims proceed. Perplexity switched off agent features in Comet for iOS meanwhile. | n/a | Lesson only. See section 3. |
| **Perplexity** | Free shopping with "instant checkout with PayPal", US only ([Perplexity, 25 Nov 2025](https://www.perplexity.ai/hub/blog/shopping-that-puts-you-first)). No newer primary found. | None published. | Nothing. |
| **Shopify** | The most open. Global Catalog MCP at `https://catalog.shopify.com/api/ucp/mcp`, "no API key", search with `ships_to` country filter, product details with availability and **checkout links**, price data cacheable 10 minutes. "Completing checkout within your agent requires Shopify's permission." Approved developers can earn commission through promoted placements ([shopify.dev agents](https://shopify.dev/docs/agents), [catalog](https://shopify.dev/docs/agents/catalog), fetched 5 Dec 2026). Shop Pay is the checkout for Meta's Muse on all Shopify stores since 21 Sep 2026 [secondary]. | Shopify president on CNBC: sales through AI agents up about 3.3x year on year, base not given [secondary]. | **Yes, today:** keyless catalogue search plus checkout links. Rate limits apply and cannot be raised without a key. India coverage not verified. |
| **Walmart** | "Agent Gateway" MCP server for **approved** AI agents, announced 21 Oct 2026 ([aggregator, 25 Nov 2026](https://agenticcommercedaily.com/amazon-chatgpt-ads-black-friday-crawler-block/) [secondary, cites TechCrunch]). Walmart also in ChatGPT and in Google's Universal Cart. | An agent-readiness scanner scored Walmart's site 41/100 for agents on 3 Dec 2026 ([aggregator](https://agenticcommercedaily.com/ora-75m-agent-ready-web/) [secondary]). | Approval only. US. |
| **Visa, Mastercard** | Card tokens for agents are live inside ChatGPT Wallet (US). Mastercard testing bank-account agent payments in Thailand (2 Dec 2026). India: still demo or sandbox as in the earlier report; nothing newer found. | None. | Nothing for a solo developer in India. |
| **Stripe (Link)** | Checkout rail for Meta's Muse. Black Friday 27 Nov 2026 was the busiest agent-purchase day in Link data; trailing-week agent spend 99x its 1 Sep level; one third of agent shoppers were first-timers. No absolute numbers ([aggregator, 30 Nov 2026](https://agenticcommercedaily.com/stripe-black-friday-agentic-shopping-record/) [secondary, cites Stripe's chief economist on X, 28 Nov 2026]). | See left. | Not in India for this use. |
| **PayPal, Klarna** | PayPal joined Muse checkout 22 Sep 2026 [secondary]. Nothing new verified on Klarna. | None. | Nothing. |
| **Meta Muse** | Launched 8 Sep 2026 (US), UK 24 Nov 2026. Accertify: Muse was about 70% of detected agent orders on Black Friday. Forter: in the week of 23 Nov, 81% of agent orders were paid by the agent **filling in store checkout pages**. THG: 43% of Muse shoppers who reached checkout completed payment; 53% of Muse orders were new customers ([aggregator, 2 Dec 2026](https://agenticcommercedaily.com/thg-commerce-meta-muse-new-customers/) [secondary]). | See left. | Nothing. |

### What the numbers say (inference)

- Agent **buying** is real but very small: "well under 1% of all purchases" on Black Friday 2026 even though 55% of retailers saw some (Accertify via aggregator, 28 Nov 2026 [secondary]).
- Agent **advice** is large: Rufus 300M users; JD.com's assistant nearly 80M users on Singles Day 2026; about 5% of Douyin purchases in Oct 2026 came through chatbot links, over 20% for considered buys like supplements ([aggregator, 12 Nov 2026](https://agenticcommercedaily.com/china-singles-day-ai-shopping-chatbots-test/) [secondary, cites Reuters 11 Nov 2026]).
- The winners so far are (a) the store's own assistant and (b) platform agents with a payment partner. Independent agents that log in get blocked (Perplexity, Muse on Amazon, Pickle in Korea).
- The direction of travel for everyone except Amazon is "recommend, then hand off to the merchant's checkout". That is the same shape as the modest version in section 4.

---

## 2. India specifically

### Merchant by merchant

| Merchant | Agent surface | Who may use it | Payment | Source and date |
|---|---|---|---|---|
| **Swiggy (Food, Instamart, Dineout, Scenes)** | 4 MCP servers, 62 tools. Instamart has 16: `search_products` (by address or coordinates), `your_go_to_items` (frequent items), `get_cart`, `update_cart`, `get_payment_options`, `checkout`, `track_order`, `get_orders` and others. OAuth 2.1 with PKCE. | **Development: self-serve** ("You don't need approval to start"). **Production: application and review**, staging first. Two tracks: Developer ("solo developers and indie hackers") and Enterprise/Startup. Application asks for use case, redirect URIs, static IPs, security contact, data-handling declaration, demo video. | Earlier: COD only. Now `get_payment_options` plus a UPI status tool exist; exact modes not listed. | [what is Swiggy MCP](https://mcp.swiggy.com/builders/docs/start/what-is-swiggy-mcp/), [developer](https://mcp.swiggy.com/builders/docs/start/developer/), [access](https://mcp.swiggy.com/builders/access/), [Instamart reference](https://mcp.swiggy.com/builders/docs/reference/instamart/) (fetched 5 Dec 2026) |
| | **Not allowed** (access page): "Scraping or extracting data beyond what the APIs provide"; reselling access; "Aggregation layers that hide Swiggy's brand or confuse users"; "Using the APIs for competitive intelligence or benchmarking"; misrepresenting prices. | | | same |
| **Zepto** | Remote MCP: product search with live price and availability, cart, real orders, order history. | Any Zepto customer in a listed client (Claude, Cursor, VS Code, Claude Code). OAuth redirect URIs are whitelisted; "others can be requested via a GitHub issue". ChatGPT app "in beta pending approval". No stated policy on third-party apps. | COD, UPI link, cards, Zepto Cash, UPI Reserve Pay. | [zeptonow/mcp](https://github.com/zeptonow/mcp) (fetched 5 Dec 2026) |
| **Zomato** | MCP unchanged: ordering with QR payment. | "We are not allowing any third party apps to be built on top of Zomato MCP right now." Personal-use access by form. | QR pay. | [Zomato manifest](https://github.com/Zomato/mcp-server-manifest) (fetched 5 Dec 2026) |
| **Blinkit** | No remote MCP. A public `llms.txt` describes in-browser page tools (`document.modelContext`): search, cart, checkout hand-off inside the user's own browser session. | Whoever's browser supports it. Not callable from a server. | In the Blinkit page. | [Tru Commerce review, 26 Nov 2026](https://trucommerce.ai/insights/india-quick-commerce-agentic-mcp) [secondary]. I could not open blinkit.com/llms.txt (403). |
| **BigBasket** | Live in ChatGPT with Razorpay UPI (the Oct 2025 pilot). No public MCP or docs found. | Partner only. | UPI Reserve Pay. | [aggregator, 27 Apr 2026](https://agenticcommercedaily.com/india-agentic-commerce-fintech-payment/) [secondary, cites Economic Times] |
| **Flipkart** | Partner with Google: "Buy" button test inside Gemini and AI Mode for some users, select phones, electronics and accessories (26 Sep 2026); wider rollout was planned for October. Own AI storefronts "under construction" (Apr 2026). No public MCP. Community Flipkart MCP servers are unofficial scrapers. | Partner only (Google holds a stake in Flipkart). | Flipkart's own checkout inside Gemini. | [TechCrunch, 26 Sep 2026](https://techcrunch.com/2026/09/26/google-tests-buying-from-walmart-owned-flipkart-through-gemini-and-ai-mode-in-india/) |
| **Amazon India** | Nothing for outside agents. Associates programme only. Amazon listings showed in Gemini without a Buy button. | Associates terms (section 3). | n/a | same TechCrunch piece; [Associates India](https://affiliate-program.amazon.in/help/operating/policies) |
| **Myntra, Meesho, Nykaa, Ajio** | Nothing found: no MCP, no agent API, no assistant integration. Ajio "building AI storefront" (Apr 2026) [secondary]. | n/a | n/a | Not found in this run (search budget). |

### What happens when you try

- A journalist's test of Swiggy in ChatGPT (28 Jan 2026, updated 21 Mar 2026): menus failed to load for several cafes, Instamart checkout was not exposed, online payment "either blocked or failed at checkout", COD only ([MediaNama](https://www.medianama.com/2026/01/223-ordering-chatgpt-swiggy-services-working/)). Fact about early 2026; current reliability unknown.
- My own server-side check on 5 Dec 2026 of public search pages (plain GET, mobile browser user agent): Amazon.in, Flipkart, Myntra returned 200; Blinkit, BigBasket, Nykaa, Meesho, Ajio returned 403; Zepto 429; Swiggy Instamart 202. So five of ten sites already refuse a simple server fetch.

### ONDC and agents

- Nothing new found since the earlier report. No ONDC-run agent or MCP surface was found in this run (not searched for lack of budget). The earlier finding stands: ONDC gives protocol-level access without an incumbent's permission, costs 2 to 6 months of certification, and has thin selection against Amazon, Flipkart and quick commerce.

### UPI and payments for agents

| Rail | Status | Open to a solo developer? | Source |
|---|---|---|---|
| NPCI Unified Agent Protocol | Not launched; no public spec or date as of 5 Nov 2026. | No. | [Appbrew, 20 Nov 2026](https://www.appbrew.com/blogs/ai-agents-and-upi) [secondary] |
| UPI Reserve Pay (block funds, merchant debits later) | Live. Reported cap about ₹10,000 block for up to 90 days (Reuters, Sep 2026, via secondary). Used by Zepto's MCP and Razorpay pilots. | Only through a merchant or gateway. | same; [zeptonow/mcp](https://github.com/zeptonow/mcp) |
| Razorpay Agentic Payments | Pilots with 15 to 20 merchants (Apr 2026) [secondary]. I found no public self-serve docs (the docs URL I tried returned 404). | No. Partners. | [aggregator, 27 Apr 2026](https://agenticcommercedaily.com/india-agentic-commerce-fintech-payment/) |
| Pine Labs P3P | Free developer account and test credentials are self-serve. Production needs "Pine Labs merchant onboarding". Reserve Pay, One Time Mandate and cards "Available now". | Sandbox yes. Production only as an onboarded merchant, so it pays **you**, not Amazon or Flipkart. | [P3P quickstart](https://www.pinelabs.com/docs/online-payments/ai/p3p/quickstart.md) (fetched 5 Dec 2026) |
| Cashfree Wallet / AgentPay MCP | Live for bill payments through BBPS (24 Nov 2026). Shopping categories in testing, no date. | Docs are public; onboarding terms not stated. | [Cashfree docs](https://www.cashfree.com/docs/tools-ai/agentpay-mcp/overview) |

**Inference:** every Indian payment rail for agents pays a merchant that has integrated the rail. None lets an independent agent pay inside Amazon, Flipkart, Myntra or Blinkit for the user. For the founder's idea, "agent pays" is not available and is not needed for the modest version.

### What is open to a solo developer in practice (India, today)

1. Swiggy Instamart, Food, Dineout: build locally now; apply for production (Developer track). Rules forbid using it for price benchmarking against rivals.
2. Zepto MCP: works for a user's own account in listed clients; ask for a redirect URI by GitHub issue. No written third-party policy, so treat as unconfirmed for a consumer product.
3. Shopify Global Catalog MCP: keyless product search and checkout links (D2C brands on Shopify).
4. Cuelinks API and MCP: turn a product URL into a tracked link; campaign and offer data.
5. Amazon India Creators API: only after Associates acceptance and qualifying sales, and with heavy display rules.
6. Everything else (Flipkart, Myntra, Meesho, Nykaa, Blinkit, BigBasket, Amazon accounts): plain links only.

---

## 3. Legal and terms-of-service lines

### 3.1 Scraping and logged-in automation

| Source | What it says | Date |
|---|---|---|
| Flipkart Terms of Use | "You shall not use any 'deep-link', 'page-scrape', 'robot', 'spider' or other automatic device ..." to access, copy or monitor the platform; Flipkart may bar such activity. No clause on users' AI agents. | [flipkart.com/pages/terms](https://www.flipkart.com/pages/terms) (fetched 5 Dec 2026; page shows no date in the part read) |
| Swiggy Builders rules | No "scraping or extracting data beyond what the APIs provide", no competitive benchmarking. | [access page](https://mcp.swiggy.com/builders/access/) (fetched 5 Dec 2026) |
| Amazon (US stance, applied to Muse) | Popup told Muse users that access "by an unauthorized AI agent violates Amazon's Conditions of Use"; Amazon said the agent did not identify itself and appeared to store customer credentials. | [aggregator, 24 Sep 2026](https://agenticcommercedaily.com/meta-muse-shop-pay-paypal-agentic-checkout/) [secondary, cites GeekWire] |
| Amazon v. Perplexity, 30 Nov 2026 | CFAA claim survives where the **company's servers** hold the user's login and touch Amazon; a customer's permission does not help after the site owner said stop (court cites a 2016 Ninth Circuit ruling). Desktop (user's own browser) CFAA claim dismissed. | [TechJack, 1 Dec 2026](https://techjacksolutions.com/ai-brief/amazon-perplexity-cfaa-ios-comet-ruling-proceeds/) [secondary] |
| Korea, Nov 2026 | Pickle (YC W25) takes users' shopping passwords and orders for them. Coupang's policy is to block unauthorised third-party access; Kakao launched an integration on 11 Nov and halted it the next day; KORAIL blocked it. | [aggregator, 24 Nov 2026](https://agenticcommercedaily.com/pickle-ai-shopping-agent-korea-coupang-naver/) [secondary, cites Chosunbiz 23 Nov 2026] |

**Inference for this product:**
- A phone app cannot drive other apps on the device (Android gives no such access short of an accessibility service). So "act in the user's account" would mean holding the user's logins or cookies on your server. That is the architecture the 30 Nov ruling let Amazon sue over, and the one Coupang, Kakao and Amazon block.
- Indian law was not researched here (no Indian case found in either round). Contract terms alone (Flipkart's) are enough for an account ban and a cease-and-desist.
- Reading a page the **user** shares (link or screenshot) is a different thing from crawling. A screenshot the user sends is the user's own content. Fetching a shared URL once is low-volume, but it is still automated access under Flipkart's wording and five of ten sites block it anyway.

### 3.2 Affiliate programme rules and AI agents

**Amazon Associates India** (primary pages, fetched 5 Dec 2026; Operating Agreement marked "Updated: November, 2021"):

| Rule | Text or summary | Effect on a chat agent |
|---|---|---|
| Price alerts | Policies s.31: "Unless otherwise agreed by Amazon, your site must not have price tracking and/or price alerting functionality." | A price-drop watch that sends Amazon affiliate links breaks the programme. |
| Mobile apps | Policies s.7: no Special Links "on or in connection with any site or application designed or intended for use with a mobile phone or other handheld device". The Operating Agreement lets "Your site" include a "Mobile Application" only once Amazon accepts it as an "Approved Mobile Application"; apps "must not host or render Amazon web pages in WebViews". | An Android chat app needs Amazon's approval first. Unapproved app sales earn nothing. |
| Whose surface | Policies s.9: no tagged links on a site that is not yours. Via Cuelinks: "Mobile app promotion is not allowed", promotion must be on "open groups or domains", no cashback or incentives. | A private one-to-one chat is not an "open" surface. Risky via networks too. |
| Own purchases | s.29: no buying through your own links, and no asking friends or family to. | Founder and test users cannot seed sales. |
| Disclosure | Must state: "As an Amazon Associate I earn from qualifying purchases." | Must appear wherever links appear, chat included. |
| Session | Commission only on orders within 24 hours of the click (cart adds get up to 89 days). | Low capture. |
| Product data | Creators API "available only to associates who have referred qualified sales and have been accepted". US docs: at least 10 qualifying sales in the past 30 days, access paused if sales lapse [the India page gives no number]. US rules: cached data refreshed within 24 hours, date/time stamp next to prices. | No product API until you already sell. |
| AI | India pages: nothing on AI. US pages: no Program Content for training models; "No Agent may access, use, or interact with Program Content unless, at all times, it identifies itself". | India is silent, the US text shows where Amazon is heading. |

Sources: [policies](https://affiliate-program.amazon.in/help/operating/policies), [operating agreement](https://affiliate-program.amazon.in/help/operating/agreement), [Creators API registration](https://affiliate-program.amazon.in/creatorsapi/docs/en-us/onboarding/register-for-creators-api), [US policies](https://affiliate-program.amazon.com/help/operating/policies), [Cuelinks Amazon India campaign, Dec 2026](https://www.cuelinks.com/campaigns/amazon-india-affiliate-program).

**Flipkart Affiliate:** the site shows only a login; whether new sign-ups are open is unclear ([affiliate.flipkart.com](https://affiliate.flipkart.com/), fetched 5 Dec 2026). Via Cuelinks: 30-minute cookie; app sales tracked only through deeplink affiliate URLs; "Flipkart also doesn't allow affiliate links to be advertised as a cashback offer"; grocery, gift cards, recharges earn nothing ([Cuelinks Flipkart campaign](https://www.cuelinks.com/campaigns/flipkart-affiliate-program)). A third-party guide dated 5 Dec 2026 says the session ends 30 minutes after the click or when another affiliate link is clicked, and gives a ₹25,000 minimum payout for the direct programme ([Digital Vidya](https://www.digitalvidya.com/blog/flipkart-affiliate-marketing/) [secondary]).

**Cuelinks:** free publisher account; 1000+ programmes; minimum payout ₹500; keeps "a small portion" of commission (a blog says 5 to 25%, unverified). Public API (33 endpoints: `links/convert`, campaigns, transactions, missing-transaction claims) and an MCP server for "publishers and AI agents" with `convert_link`, `get_offers`, `search_campaigns`. Starter tier is free but read-only for campaigns; link conversion sits in the revenue-share tier. No policy text on AI agents. Per-merchant rules still apply (Myntra: no Telegram promotion, 1-day cookie; Nykaa: no email, 7-day cookie). Sources: [publishers](https://www.cuelinks.com/publishers), [developers](https://developers.cuelinks.com), [MCP](https://mcp.cuelinks.com), [Myntra](https://www.cuelinks.com/campaigns/myntra-affiliate-program), [Nykaa](https://www.cuelinks.com/campaigns/nykaa-affiliate-program) (all fetched 5 Dec 2026).

**EarnKaro and others:** not checked in this run.

**Can an agent earn affiliate income from links it suggests?**
- **Fact:** technically yes. Cuelinks ships tooling for exactly this, and Shopify pays commission on promoted placements to approved agent developers.
- **Fact:** Amazon India's rules block the three things this product would do with Amazon links: run inside an unapproved mobile app, send price alerts, and send links in a private channel.
- **Inference:** a small agent can earn on Myntra, Nykaa, Ajio-type merchants through a network if it follows each merchant's method list. It should assume no Amazon income until Amazon approves the app, and it must never combine Amazon links with price alerts.

### 3.3 Disclosure rules in India

- **ASCI, Sep 2026 (primary, read in full):** clause 2F and clause 4 as quoted in section 0. Scope is "advertisements"; the guideline does not define "paid or sponsored" and does not mention affiliate commission. **Inference:** a per-sale commission is a commercial influence on the recommendation, so the safe reading is to label any suggestion the agent earns from. ASCI is a self-regulator; its code is the yardstick the consumer authority tends to use.
- **CCPA / Department of Consumer Affairs:** I could not open the government pages (403). From memory, not re-verified today: the 2022 Guidelines on Misleading Advertisements and Endorsements and the Jan 2023 "Endorsements Know-hows" require clear disclosure of any material connection, with penalties under the Consumer Protection Act 2019. Treat as unverified here.
- **Amazon's own line** (above) must be shown in addition.
- **The Honey lesson (fact):** PayPal Honey lost about 8 million Chrome users by end of 2025 after it was shown to claim affiliate credit without adding value; Google changed Chrome Web Store policy in Mar 2025 to bar extensions from claiming commission without a discount; Rakuten Advertising removed Honey on 12 Jan 2026 ([Wikipedia: PayPal Honey](https://en.wikipedia.org/wiki/PayPal_Honey), fetched 5 Dec 2026, citing 9to5Google, The Verge, Washington Post). **Inference:** for a companion whose whole value is trust, an undisclosed or self-serving affiliate link is the fastest way to lose the user.

---

## 4. The modest version a solo founder can ship

Pieces, with what exists for each.

| Piece | Data source or API | Cost | Reliability | Terms risk |
|---|---|---|---|---|
| **A. Living list from chat and past mentions** | The agent's own memory. No outside dependency. | Model tokens only. | As good as the memory layer. | None. |
| **B. Capture from a shared link** | Android share sheet: declare an `ACTION_SEND` intent filter for `text/plain`; the URL arrives in `EXTRA_TEXT` ([Android docs](https://developer.android.com/training/sharing/receive), fetched 5 Dec 2026). Then either keep just the URL and title the user typed, or fetch the page once. | Free. | Share-in is solid. Server fetch of the page: 200 on Amazon.in, Flipkart, Myntra; 403 or 429 on Blinkit, Zepto, BigBasket, Nykaa, Meesho, Ajio (my test, 5 Dec 2026). | Fetching is "robot" access under Flipkart's terms. Keeping only the URL is clean. |
| **C. Capture from a screenshot** | Same intent filter for `image/*` (`EXTRA_STREAM`); Android can also pass the screenshot's URL in `EXTRA_TEXT`. A vision model reads name, variant, price, store. | One vision call per item. | Good for name and price; the price is a snapshot. | Clean: the user supplies the content. |
| **D. Find the item and price across apps** | (1) Shopify Global Catalog MCP: keyless, `ships_to` filter, price and availability, checkout links. (2) Swiggy Instamart `search_products` and Zepto MCP search: live, per address, need the user's own login and (Swiggy) production approval. (3) Amazon Creators API: only after qualifying sales. (4) Flipkart affiliate API: listed on the affiliate site, behind login, status unknown. (5) Everything else: no API. | (1) free with rate limits. (2) free. (3) free once eligible. | (1) good for D2C brands only. (2) good but Swiggy forbids "competitive intelligence or benchmarking" and "aggregation layers that hide Swiggy's brand". (3) weak for a newcomer. | **True cross-app price comparison has no sanctioned data source in India.** Incumbents that do it (Buyhatke) run on extensions, an accessibility overlay and their own tracking. |
| **E. Hand-off with a deep link** | Best: the exact product URL the user shared. Else a search URL: `https://www.amazon.in/s?k=...`, `https://www.flipkart.com/search?q=...`, `https://www.myntra.com/<query>` (all returned 200 on 5 Dec 2026). Patterns for Blinkit (`/s/?q=`), Zepto (`/search?query=`), Instamart (`/instamart/search?query=`), BigBasket (`/ps/?q=`), Nykaa (`/search/result/?q=`), Meesho (`/search?q=`), Ajio (`/search/?text=`) could not be confirmed from a server (bot-blocked); test on a phone. HTTPS links open the store app when installed (Android App Links). | Free. | High. One tap, user pays in the store app. | Flipkart's terms name "deep-link" among automated tools; ordinary hyperlinks are what its own affiliate programme hands out, so plain links are normal practice (inference). |
| **F. Reorder reminders** | Own scheduler plus memory ("you buy this every 3 weeks"). Swiggy `your_go_to_items` and Swiggy/Zepto order history exist if the user connects those accounts. | Free. | High for the nudge; the timing guess is the hard part. | None for own reminders. |
| **G. Price-drop watch** | No open API. Buyhatke: no API (claims "8M+ Active Users"). pricehistoryapp.com: "10+ Indian stores", "3M+ products", alerts by push, email, Telegram; no API. Keepa covers amazon.in; its API terms were not readable today. Amazon forbids price tracking or alerting on an Associate's site. | Scraping costs proxies and upkeep; not priced here. | Poor without scraping. | **High.** Also now a free Google feature in the US (Universal Cart), and likely in India later. |
| **H. Gift ideas for remembered dates** | Memory (dates, tastes) + model + links from D and E. | Model tokens. | Good for ideas; live stock and price only where D works. | Label any earning link. |

Sources for G: [buyhatke.com](https://buyhatke.com/), [pricehistoryapp.com](https://pricehistoryapp.com/), [HAULS comparison, read 2 Dec 2026](https://hauls.in/blog/price-tracker-extension-or-app-india) [secondary, a competitor's page], Amazon policies above.

**Inference: the honest product is A + B + C + E + F + H.** D is partial (Shopify brands, and quick commerce once approved, one store at a time, never ranked against each other with Swiggy data). G should not be built now.

What "price across apps" can honestly mean at launch: the agent shows the price the user captured, plus links that open the same search in two or three apps so the user sees live prices there. That is "one list, one tap to each store", not "the agent found the cheapest".

---

## 5. Evidence of demand and of failure

### Demand signals

| Evidence | Reading | Source |
|---|---|---|
| Karma (universal wishlist, price-drop alerts, coupons): claims 6.5M users, 80M items saved. | People do save items across stores, at least in the West, when a browser extension makes it one click. | [karmanow.com](https://www.karmanow.com/) (company claim, fetched 5 Dec 2026) |
| Buyhatke: claims "8M+ Active Users"; Chrome store 4.8 from 64K ratings; Android 4.7 from 47.1K ratings. Features: price history, alerts, compare, auto coupons, grocery and food comparison. | In India the pull is price (history, alerts, coupons), not list-keeping. | [buyhatke.com](https://buyhatke.com/) (company claim, fetched 5 Dec 2026) |
| Cart abandonment averages 70.22%; 42% of US shoppers have abandoned a cart because they were "just browsing / not ready to buy". | Carts are already used as wish lists. The habit exists inside each app. | [Baymard, updated 28 Oct 2026](https://baymard.com/lists/cart-abandonment-rate) |
| Google built Universal Cart with price-drop and restock alerts (15 Oct 2026). | A large player judges the cross-store list worth shipping. It also means the feature will be free and built in. | [Google, 15 Oct 2026](https://blog.google/products-and-platforms/products/shopping/universal-cart-launch/) |
| Swiggy ships `your_go_to_items`. | Repeat grocery baskets are a known pattern on quick commerce. | [Instamart reference](https://mcp.swiggy.com/builders/docs/reference/instamart/) |
| Store assistants: Kroger 2M users; Target says Ask Target users buy at about twice the rate. | Advice inside a store works. Self-reported. | [aggregator digest, 5 Dec 2026](https://agenticcommercedaily.com/ec-ai-news-digest-2026-12-05/) [secondary] |

### Choose versus buy (only items newer than, or absent from, the earlier report)

- Salesforce survey: 76% of holiday shoppers did not want an agent buying for them (cited by PPC Land, via [aggregator, 4 Dec 2026](https://agenticcommercedaily.com/openai-dots-korea-shopping-partners/)) [secondary, primary not opened].
- Shanghai Consumer Council survey, June 2026, 4,308 responses: 84.56% had tried AI product selection; only 16.06% said it matched their needs precisely; 38.79% said it pushed expensive items when they wanted cheap ([aggregator, 12 Nov 2026](https://agenticcommercedaily.com/china-singles-day-ai-shopping-chatbots-test/), cites TMTPost) [secondary].
- Behaviour, Black Friday 2026: agents under 1% of purchases; one third of agent buyers were first-timers (Stripe); 43% checkout completion for Muse shoppers at THG (sources in section 1) [secondary].
- A bot-protection test blocked an AI shopping agent at 29 of 200 UK and US retailers (14.5%) (Blend, via PPC Land, via the same aggregator page) [secondary].
- **Inference:** unchanged from the earlier report and now backed by behaviour data: people accept AI help to choose; few let it buy; and "it pushed pricier items" is the specific distrust an affiliate-funded agent would trigger.

### What died or was scaled back, and why

| Product | What happened | Why (as far as sourced) | Source |
|---|---|---|---|
| ChatGPT Instant Checkout v1 | Launched 29 Sep 2025, retired 24 Mar 2026. | OpenAI: lacked flexibility; merchants wanted their own checkout. Tiny merchant uptake [secondary]. | [OpenAI, 24 Mar 2026](https://openai.com/index/powering-product-discovery-in-chatgpt/) |
| Google Shopping Actions "universal cart" | Launched Mar 2018 across Assistant and Search; folded into Google Shopping in 2019. Google has now relaunched the idea (2026). | Page does not give the reason. | [Wikipedia: Google Shopping](https://en.wikipedia.org/wiki/Google_Shopping) (fetched 5 Dec 2026) |
| Amazon Dash Button | Launched 31 Mar 2015, ended 1 Mar 2019. A German court ruled it illegal for not showing price at the time of purchase. | Amazon: automatic reordering and subscriptions made it unnecessary. | [Wikipedia: Amazon Dash](https://en.wikipedia.org/wiki/Amazon_Dash) |
| PayPal Honey | Lost about 8M Chrome users in 2025; dropped by Rakuten Advertising in Jan 2026. | Claimed affiliate credit without value; hid better codes. | [Wikipedia: PayPal Honey](https://en.wikipedia.org/wiki/PayPal_Honey) |
| Swiggy in ChatGPT (early 2026) | Launched Jan 2026; a tester could not complete most flows. | Menus not loading, checkout not exposed, COD only. | [MediaNama, 28 Jan 2026, updated 21 Mar 2026](https://www.medianama.com/2026/01/223-ordering-chatgpt-swiggy-services-working/) |
| Perplexity Comet on iOS | Agent features switched off during the lawsuit. | Litigation. | Search-result summary of [eWeek](https://www.eweek.com/news/amazon-perplexity-comet-ios-cfaa-ruling/) (Dec 2026; page itself returned 403) [secondary] |
| Pickle (Korea) | Top of app charts in Nov 2026; Kakao integration halted after one day; KORAIL blocked it. | Unauthorised logged-in access. | [aggregator, 24 Nov 2026](https://agenticcommercedaily.com/pickle-ai-shopping-agent-korea-coupang-naver/) [secondary] |

**Inference: patterns in the failures**
1. Trying to own checkout fails; merchants pull it back to their own page.
2. Logging in as the user gets blocked or sued.
3. Reordering by gadget lost to subscriptions inside the store. In Indian metros, 10-minute delivery removes most of the pain of running out, so "reorder reminders" must earn their place (monthly items, medicines, pet food, protein), not milk.
4. Affiliate money that the user did not know about destroys trust when found.

---

## 6. Money

### Rates (facts)

**Amazon India advertising fees, schedule labelled Nov 2026** ([Amazon page](https://affiliate-program.amazon.in/help/node/topic/GRXPHT8U84RAYDXZ); some category-to-rate pairings on the page are ambiguous):

| Category | Rate |
|---|---|
| Beauty, luxury beauty | 6.4% |
| Apparel, accessories, luggage, bags | 5.63% |
| Shoes | 5.25% |
| Watches | 6% |
| Toys | 4.26% |
| Books, sports, baby, personal care appliances | 3.78% |
| Home, home improvement, office | 3.61% |
| Health and personal care, pet | 3.4% |
| Kitchen, furniture | 3.20% |
| Wireless accessories | 2.89% |
| Electronics, video games | 2.24% |
| PCs | 1.84% |
| Grocery, Amazon Fresh | 1.75% |
| Major appliances, home entertainment | 1.72% |
| Mobile phones | 1%, many models 0% or 0.5%; all iPhones 0% |
| Apple products; audio under ₹3,000 MRP | 0% |

**Others:**

| Merchant | Rate | Window | Source |
|---|---|---|---|
| Flipkart | Fashion 8%; books and general 5%; home, electronics, large appliances 3%; small appliances 2%; phones 0 to 1%; grocery and gift cards 0% (Dec 2026). Cuelinks header: "up to 7.20%". | 30 minutes, add to cart in session. | [Digital Vidya, 5 Dec 2026](https://www.digitalvidya.com/blog/flipkart-affiliate-marketing/) [secondary]; [Cuelinks](https://www.cuelinks.com/campaigns/flipkart-affiliate-program) |
| Myntra (via Cuelinks) | 7.5% new users, 3.75% existing users. Validation 60 days, payment 90 days after. | 1 day, last click to add-to-cart. | [Cuelinks, Dec 2026](https://www.cuelinks.com/campaigns/myntra-affiliate-program) |
| Nykaa (via Cuelinks) | Up to 5.04%. Validation 45 days, payment 60 days after. | 7 days. | [Cuelinks, Dec 2026](https://www.cuelinks.com/campaigns/nykaa-affiliate-program) |
| Amazon India (via Cuelinks) | Up to 3.80%; no apps, no cashback. | 1 day. | [Cuelinks, Dec 2026](https://www.cuelinks.com/campaigns/amazon-india-affiliate-program) |
| Swiggy Instamart (via Cuelinks) | Up to ₹36 per acquisition (install plus first order). **Paused by the advertiser.** | n/a | [Cuelinks, Dec 2026](https://www.cuelinks.com/campaigns/swiggy-instamart-affiliate-program) |
| Zepto, Blinkit, BigBasket, Meesho, Ajio | Not checked. | | |

Quick commerce and food, where an 18 to 27 year old spends most often, pay nothing recurring.

### Income per active user per month (inference; every input below is my assumption, not a sourced number)

Formula: monthly online spend on commissionable goods × share of that spend that goes through the agent's tracked link and still tracks × net commission rate after returns and the network's cut.

| Case | Commissionable spend per month | Share via agent link, tracked | Net rate | Income per user per month |
|---|---|---|---|---|
| Low | ₹1,500 | 5% | 1.5% | about ₹1 |
| Base | ₹3,000 | 10% | 2.5% | about ₹7.5 |
| High (keen fashion and beauty shopper, links used a lot) | ₹6,000 | 30% | 4% | about ₹72 |

Why the share and net rate are low: the user already has the apps and often opens them directly later; windows are 30 minutes (Flipkart) to 1 day (Amazon, Myntra); existing customers pay half (Myntra); phones and grocery pay 0 to 1.75%; fashion returns claw back commission; the network keeps a cut; Amazon may pay nothing in an unapproved app.

Cash timing (fact): validation 45 to 60 days plus payment 15 to 90 days, so money arrives 2 to 5 months after the purchase (Cuelinks pages above).

### Against model cost

- Founder's stated reply cost: about $0.61 per 1,000 replies. At an assumed ₹88 per dollar that is about ₹0.054 per reply.
- A companion user at 10 replies a day costs about ₹16 a month; at 30 a day about ₹48. Shopping turns that call tools or vision cost more than a plain reply.
- **Base case affiliate income (about ₹7.5) covers roughly half the cost of a light user and a sixth of a heavy one.** Only the high case covers cost, and it needs behaviour not yet seen.
- **Conclusion (inference):** affiliate income is a small offset, not a business model, for this audience. Do not let it shape recommendations. If it is added, add it late, labelled, and only on merchants whose rules allow an app and chat.

---

## 7. Plain recommendation

### Build first

A "want list" that lives in the agent's memory:
1. The agent adds an item when the person mentions wanting or running low on something, and confirms in one line.
2. The person can share a product link or a screenshot into the app (Android share target); the agent reads name, variant, store and the price seen.
3. Each item has "open in" links: the original product page, or a search link into the two or three apps the person actually uses.
4. Gentle follow-ups from memory: "you said the protein runs out about now", "your sister's birthday is in 9 days, you saved two ideas".
5. No money, no checkout, no affiliate tag at first. Price shown only as "₹X when you saved it".

This fits what the product already is (memory and follow-up), needs no permission from anyone, and matches where the whole market has settled: assist the choice, hand off the purchase.

Do in parallel, cheap: apply to Swiggy Builders Club (Developer track); ask Zepto for a redirect URI; open a Cuelinks publisher account; try the Shopify Global Catalog MCP for D2C gift ideas. These decide what the second step can be.

### Never build

1. Logging into shopping apps as the user, or storing their passwords or cookies. That is the pattern in the 30 Nov 2026 ruling and the one Amazon, Coupang and Kakao block.
2. Scraped price comparison or scraped price-drop alerts as a core promise. No sanctioned data, five of ten sites already block a plain fetch, Swiggy's rules forbid benchmarking, Amazon's forbid alerts for affiliates, and Google is shipping it free.
3. Checkout or payment inside the agent. No rail lets an independent agent pay Amazon, Flipkart or Blinkit; even OpenAI gave checkout back to merchants.
4. Unlabelled affiliate links, or any ranking influenced by commission. From about 29 Dec 2026 ASCI wants "Sponsored by [Brand]" on paid AI suggestions, and Honey shows the trust cost.
5. A promise of "cheapest across ten apps". It cannot be kept honestly.

### The one experiment

**Question:** will people keep their want list with the agent, and act from it?

- **Who:** 30 to 50 people from the target group, already chatting with the agent.
- **What:** the list above, for 3 weeks, with one line telling them it exists. Capture from chat, link and screenshot. "Open in" links. One reminder per item at most.
- **Measure:**
  1. Share of users who add 3 or more items without being asked again.
  2. Share of items where an "open in" link is tapped.
  3. Share of items marked bought within 14 days (ask once in chat).
  4. Share of users who add an item in week 3.
- **Pass (my suggested bar, not a sourced benchmark):** at least 40% add 3+ items; at least 25% of items get a tap; at least 30% still adding in week 3.
- **Fail means:** people keep lists in the store apps' own carts and wishlists (Baymard's 42% suggests many do), and the idea should stay a small memory feature, not a product line.
- **Add-on, same test:** ask each person which missing thing would make them use it more: live price, price-drop alert, or the agent placing the order. That ranks the costly next steps before any is built.

---

## Could not verify

- **Search budget:** only about 10 web searches ran; the rest is direct page reading. Coverage of Myntra, Meesho, Nykaa, Ajio, BigBasket, EarnKaro, Klarna, Visa and ONDC-and-agents is therefore thin. "Nothing found" for those means "not found in a limited run", not "does not exist".
- The 30 Nov 2026 Amazon v. Perplexity ruling: read only through a secondary write-up and search summaries; the order itself and Courthouse News were not opened.
- Blinkit's `llms.txt` (403) and Amazon.in Conditions of Use (503) could not be opened. Blinkit facts rest on one third-party review.
- Whether Swiggy has approved any consumer app by a solo developer, how long review takes, and which payment modes production apps get.
- Whether Zepto permits a third-party consumer app on its MCP (no written policy either way).
- Walmart Agent Gateway (21 Oct 2026), ChatGPT Wallet, OpenAI dots, Meta Muse numbers, Black Friday data, the Salesforce 76% survey and the Shanghai survey: all through one aggregator, primary pages not opened.
- Instant Checkout merchant counts (about 30 versus about a dozen): secondary and conflicting.
- NPCI Unified Agent Protocol status and the GFF 2026 pilots: secondary only; no NPCI page read.
- Razorpay Agentic Payments: no public docs found at the URL tried.
- Flipkart's direct affiliate programme: whether sign-up is open, its current rate card, its API, and the ₹25,000 minimum payout (one third-party guide).
- Cuelinks' exact cut and which tier allows link conversion for a new publisher.
- Government (CCPA / Department of Consumer Affairs) endorsement rules: page blocked; described from memory only.
- Keepa API pricing and amazon.in coverage through the API; any paid product-search API (Google Shopping via SERP providers) and its India pricing.
- Search URL patterns for Blinkit, Zepto, Instamart, BigBasket, Nykaa, Meesho, Ajio: not confirmable from a server; need a phone test.
- Shopify Global Catalog coverage of Indian merchants and INR prices.
- Whether Google widened the Flipkart Buy button in India after October 2026.
- Rufus or Buy for Me status in India in 2026.
- Any Indian data on wishlist use, subscribe-and-save, or online spend of 18 to 27 year olds. The money table uses my assumptions.
- Carted, Shop app and Pinterest numbers: not checked. Google's 2023 "Buy on Google" shutdown is from memory and not on the page read.
- The rupee-dollar rate (₹88 assumed).

## Open questions

1. Will Amazon India approve a chat companion as an "Approved Mobile Application", and does a private chat count as a permitted surface? Only Amazon can answer; ask before building anything on Amazon links.
2. Does Swiggy's "no aggregation layers / no benchmarking" rule forbid showing an Instamart price next to a Zepto price for the same item, or only hiding the Swiggy brand? Ask builders@swiggy.in in the application.
3. Does ASCI's "paid or sponsored" cover per-sale affiliate commission? Worth one email to ASCI or a short legal opinion before any monetised link ships.
4. Is the real job "keep my list" or "tell me the best price"? Buyhatke's scale suggests price is the Indian pull; the experiment's add-on question tests it.
5. For 18 to 27 year olds on quick commerce, is there any reorder pain left to solve, and for which items?
6. When Google's Universal Cart or the Flipkart Buy button reaches India broadly, what is left for an independent agent? Likely only what Google does not know: the person's life, dates and unstated wants. That argues for keeping this a memory feature.
7. Would users accept a clearly labelled "I earn a small commission if you buy here" line from a companion, or does it change how they read every suggestion? Testable later with two message variants.
8. Indian legal position on an agent acting in a user's account (IT Act, contract law): still not researched in either round.
