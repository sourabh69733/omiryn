# T6: Reaching the first users, platform rules, and self-spreading links

Research date: 5 December 2026. Scope: how a solo founder in India with no audience gets the first 50 to 100 testers for a "my AI introduces me" link, what Instagram, X and other platforms allow, and how a shared link can spread by itself.

Method note (read this first)
- The web search budget for this run was used up after about 40 searches (a shared 200-call limit). After that I could only fetch pages by known URL. Sections 3 (Reddit, Discord, Peerlist, Indian communities) and 5 (waitlist conversion, cold DM reply rates) are thinner than planned. Every such gap is marked "NOT VERIFIED".
- Tags used: [FACT] = stated by the cited source. [VENDOR] = from a tool vendor or self-reported founder number, treat as weak. [INFERENCE] = my reasoning. [BACKGROUND] = from my own prior knowledge, not re-checked today.
- Not repeated from the 8 Nov 2026 research: creator clips, group admins, Telegram as chat surface, WhatsApp API pricing, campus ambassadors.
- help.x.com, Reddit help, Discord support, Indie Hackers, Peerlist and Instagram Help Center pages returned 403 or empty bodies. Where I rely on a secondary summary of those pages, I say so.

---

## 1. Instagram

### 1.1 What the official messaging API allows (late 2026)

Who can use it
- [FACT] Only Instagram Professional accounts (Business or Creator). Source: Meta, Instagram Messaging overview, fetched 5 Dec 2026, no page date. https://developers.facebook.com/documentation/business-messaging/instagram-messaging/overview
- [FACT] Personal accounts cannot be connected to automation tools. Source: ManyChat help, undated. https://manychat.freshdesk.com/support/solutions/articles/36000323062-how-to-connect-instagram-to-manychat
- [BACKGROUND] Any user can switch a personal account to a Creator account for free in settings. Not re-checked today.

Who can be messaged
- [FACT] "Your app can only message a user after that user has messaged your app user's account first." No group chats. Text limit 1,000 bytes. Source: Meta, Messaging API (Instagram Login), fetched 5 Dec 2026, sample code shows API v27.0. https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/messaging-api
- [FACT] Messages from non-followers land in the Requests folder. Replies sent through a third-party app move the chat to the General folder. Requests inactive for 30 days are not returned by the API. Same Meta overview page.

The reply window
- [FACT] Standard window is 24 hours from the user's last action (message, reaction, button click). Promotional content is allowed inside the window. After a Click-to-Direct ad the window "may last up to 7 days". Source: Meta, Messenger Platform and IG Messaging API policy, fetched 5 Dec 2026 (search index dates the page 28 Sep 2026). https://developers.facebook.com/documentation/business-messaging/messenger-platform/policy
- [VENDOR] The 7-day ad window started 28 Sep 2026. Source: CreatorFlow, updated 19 Nov 2026. https://creatorflow.so/blog/instagram-dm-compliance-meta-rules/
- [FACT] Human Agent tag: a human may reply manually for up to 7 days after the user's message. It is for human replies, needs a custom inbox, and is added automatically when the messaging permission is requested. Using it for bot replies breaks the rules. Sources: Meta policy page above; Meta app review docs (search summary, Oct 2026). https://developers.facebook.com/documentation/business-messaging/instagram-messaging/app-review/apps-for-other-businesses
- [FACT] Other message tags (CONFIRMED_EVENT_UPDATE, ACCOUNT_UPDATE, POST_PURCHASE_UPDATE) were removed on 10 Feb 2026 and return error 100 from 27 Apr 2026. Source: Meta docs via search summary; CreatorFlow. So there is no way for a bot to message outside the window.

Comment-to-DM (private replies)
- [FACT] One private reply per comment, within 7 days of the comment. A follow-up is allowed only if the person answers, and then inside 24 hours. For Live, only during the broadcast. The reply shows in Inbox if they follow you, else in Requests. Source: Meta, Private Replies, fetched 5 Dec 2026. https://developers.facebook.com/documentation/instagram-platform/private-replies
- [FACT] Rate limit: 750 calls per hour per professional account for private replies on posts and reels; 100 per second for Live comments. Source: Meta, Messenger Platform rate limits, fetched 5 Dec 2026. https://developers.facebook.com/documentation/business-messaging/messenger-platform/overview/rate-limiting

Story mentions and story replies
- [FACT] A story mention arrives as a messaging webhook event with an attachment of type story_mention. Mentions from private accounts arrive only if that account follows you. Media must not be stored. Source: Meta, Story Mention, fetched 5 Dec 2026. https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/story-mention
- [FACT] A story reply arrives as a normal message event with a reply_to story reference. Source: Meta webhooks docs via search summary. https://developers.facebook.com/documentation/business-messaging/instagram-messaging/webhooks
- [INFERENCE] Both are inbound messages, so they open the standard 24-hour window and an automated answer is allowed. Vendors list both as allowed triggers (CreatorFlow, above). Meta's story-mention page itself does not spell out the reply rule.

Other rate limits
- [FACT] Send API 300 calls per second for text, 10 per second for audio or video; Conversations API 2 calls per second; all per professional account. Source: Meta rate limits page above.
- [VENDOR] CreatorFlow gives 100 calls per second for the Instagram Login API. Conflict with Meta's 300. Neither matters at our scale.
- [VENDOR] "200 DMs per hour" is a tool convention, not a Meta rule (CreatorFlow; superprofile.bio guide).

Rules for automated chats
- [FACT] Bots must answer within 30 seconds. Where law requires (the page names California and Germany), the chat must disclose it is automated at the start, after a long gap, and when moving from human to bot. Disclosure is "recommended" elsewhere. An escalation path to a human is required. Source: Meta policy and overview pages above.
- [FACT] The Meta policy page has no AI-specific rule and no ban on AI providers. (Checked 5 Dec 2026.) This differs from WhatsApp.

App review
- [FACT] Standard Access (no App Review) is enough if the app only serves an account you own or manage. To serve other people's accounts you need Advanced Access, which needs App Review; search results of Meta's docs add Business Verification and a Tech Provider confirmation. Review needs a screencast per permission, a privacy policy URL and test instructions. Sources: Meta, App Review for Instagram API, fetched 5 Dec 2026. https://developers.facebook.com/documentation/instagram-platform/app-review ; https://developers.facebook.com/documentation/development/create-an-app/instagram-use-case
- [VENDOR] Meta retired "Access Verification" for Tech Provider apps on 9 Oct 2026; Business Verification and App Review still apply (CreatorFlow citing a Meta developer blog post).
- [FACT, anecdote] A developer reported Business Verification "in review" for 22+ business days from 1 Oct 2026, blocking Advanced Access. https://communityforums.atmeta.com/questions-and-discussions-26/business-verification-in-review-since-oct-1-2026-22-business-days-blocking-advanced-access-for-an-instagram-publishing-app-181550
- NOT VERIFIED: whether an individual without a registered business entity can pass Business Verification. Meta's page does not say.

### 1.2 Can a product let someone's AI answer their Instagram DMs?

- [INFERENCE from the facts above] For a creator or business (Professional account): yes, technically and within the rules, if (a) the product is a reviewed app with Advanced Access, (b) the AI only answers people who messaged first, inside 24 hours, (c) the chat says it is automated, (d) a human can take over. This is what ManyChat-type tools already do.
- For an ordinary personal account: no. The API does not serve personal accounts.
- Platform risk: [INFERENCE] Meta banned general AI assistants from the WhatsApp Business API from 15 Jan 2026 (see the 8 Nov research). Instagram has no such published rule today, but Meta ships its own tools in the same slot, so a later restriction is plausible. Do not make Instagram DMs the home of the product.

### 1.3 Meta's own tools in this space

- [FACT] AI Studio (29 Jul 2024, US): creators could set up "an AI as an extension of themselves" to answer common DM questions and story replies, with labelled replies and an on/off switch in the professional dashboard. Update 10 Aug 2026: "People will no longer be able to create new AI characters or edit existing ones as part of AI Studio"; existing ones stay active. Source: Meta newsroom. https://about.fb.com/news/2024/07/create-your-own-custom-ai-with-ai-studio/amp/
  - NOT VERIFIED: whether creator-AI auto-replies specifically are still offered after Aug 2026, and whether they ever launched in India.
- [FACT] Meta Business Agent: global launch 3 Jun 2026 in WhatsApp Business, also "available within Instagram DMs"; answers questions, books, qualifies leads, hands off to a person. Tested about two years in India and Mexico. For businesses. Sources: TechCrunch 3 Jun 2026 https://www.techcrunch.com/2026/06/03/metas-ai-agent-for-whatsapp-business-is-now-available-globally/ ; Business Today 3 Jun 2026 https://www.businesstoday.in/amp/technology/artificial-intelligence/story/meta-unveils-ai-business-agent-platform-for-whatsapp-instagram-and-messenger-534739-2026-06-03
- [FACT] Meta deleted its own AI character profiles in Jan 2025 after backlash, and pulled a "Muse" image feature in July 2026 after three days of backlash. Sources: Axios 3 Jan 2025 https://www.axios.com/2025/01/03/meta-liv-social-media-ai-profiles ; The National 11 Jul 2026 https://www.thenationalnews.com/future/technology/2026/07/11/meta-forced-to-pull-muse-ai-image-tool-amid-backlash-over-privacy/
- [INFERENCE] Meta tried "AI clone answers a creator's DMs" in 2024 and froze it in 2026. That is a weak signal on demand, and a warning that users react badly to AI speaking as a person without clear labels.

### 1.4 What is forbidden, and real cases

- Cold DMs through the API: impossible by design (user must message first). [FACT, Meta doc above]
- Unofficial automation (browser extensions, bots that click in the web app, tools that ask for your Instagram password): [VENDOR] listed as "hard ban" triggers; detection compares scripted timing with real input (CreatorFlow, Nov 2026). [BACKGROUND] Instagram's Terms of Use bar accessing or collecting information "in an automated way without our express permission". I could not fetch the Terms page today (empty body), so the exact current wording is NOT VERIFIED.
- [FACT] Meta publishes no numeric DM caps; restrictions are described by behaviour. Third-party numbers (30 to 100 cold DMs a day) conflict and have no primary source. Source: search summary of vendor blogs, 2026. https://blog.chatplace.io/en/instagram-limits/
- Cases:
  - [FACT, anecdote] Sept 2026: a ManyChat community user reports the account suspended for "robotic activity / automated behavior" and says they had to sue in Brazil to get it back. https://community.manychat.com/perguntas-e-respostas-pt-61/instagram-account-suspended-due-to-automation-10861 Note: this was with an official-API tool, so even allowed automation carries some risk.
  - [FACT] 2025 to 2026 wave of mistaken Instagram bans; a petition of 60,000+ users asked for human review. Not specific to automation. Source: The Next Web, 22 Jul 2026. https://thenextweb.com/news/meta-ai-moderation-account-bans?type=AI
  - [FACT] Meta sued makers of browser extensions that scraped Instagram and Facebook (2020 to 2022 cases, settled with permanent bans). Those were scraping cases, not DM cases. Source: TechCrunch 3 Oct 2022. https://techcrunch.com/2022/10/03/meta-settles-lawsuit-for-significant-sum-against-businesses-scraping-facebook-and-instagram-data
  - [FACT] 2018: Instagram flagged all Linktree links as spam; users logged 41,000 complaints; reinstated within an hour. Source: Linktree's own account. https://linktr.ee/blog/we-are-linktree Lesson: a new domain shared by many accounts can trip spam filters.
  - NOT VERIFIED: a named 2026 enforcement action against a mass-DM Chrome extension. None found.

### 1.5 Answer: "an Instagram extension that messages people"

- Not possible within the rules. A browser extension that sends DMs or comments is unofficial automation. The official API cannot start a conversation. A founder sending many cold DMs by hand is not automation but is treated as spam by behaviour, with no published safe number.
- The allowed versions, in order of usefulness for this product:
  1. The link itself. A user puts their "ask my AI" URL in a story link sticker or in the bio. [VENDOR] Link stickers are open to every public account, no follower minimum since Oct 2021; brand-new accounts may wait 7 to 14 days; one sticker per slide; some shorteners are blocked, so use the real domain (CreatorFlow, 2026). https://creatorflow.so/blog/instagram-story-link-sticker/ This needs no API, no review and carries no account risk.
  2. Auto-reply to people who message first (story reply, DM keyword, story mention) on a Professional account: the AI or a simple flow sends the link.
  3. Comment-to-DM on your own posts: "comment ASK and I will DM you my AI". One private reply per comment, 750 per hour.
  4. Click-to-Direct ads, which open a 7-day window.
  5. Later, as a reviewed Tech Provider app: "connect your creator account and your AI answers your DMs".
- [INFERENCE] For the first 50 users only option 1 is needed. Options 2 and 3 can be done with the founder's own account at Standard Access (no review) or through an existing tool.

---

## 2. X

### 2.1 API access and price (checked 5 Dec 2026)

- [FACT] Pay-per-use, no subscriptions, credits bought upfront. Prices: post create $0.015 per request; post create with a URL $0.20; post create "summoned" $0.010; post read $0.005; user read $0.010; DM event read $0.010; DM create $0.015; reading mentions of your own account $0.001 each. Cap 3 million post reads per month, above that Enterprise. No free tier on the page, only promo credits. Prices "subject to change". Source: X docs pricing page, no date shown. https://docs.x.com/x-api/getting-started/pricing
- [FACT] Pay-per-use became the default on 6 Feb 2026; new signups cannot buy the old $200 Basic tier; legacy Basic users were moved after 1 Jun 2026. Sources: Gigazine 9 Feb 2026 https://gigazine.net/gsc_news/en/20260209-x-api-pay-per-use ; Open Terms Archive memo https://opentermsarchive.org/en/memos/x-replaces-its-dollar200-entry-level-api-plan-with-a-pay-per-use-model/
- [INFERENCE] A summoned-reply bot is cheap to run: about 1 to 2 cents per reply without a link. A reply that contains a URL costs $0.20, so put the link in the bot's bio or let the reply be text only.

### 2.2 Automation rules on replies and mentions, and what changed

- [FACT] 23 Feb 2026: X restricted API replies. A reply through the API is accepted only if the original author @mentioned your account or quoted your post. Covers Free, Basic, Pro and pay-per-use; Enterprise and public-utility apps exempt. X's head of product Nikita Bier called it "Operation Kill the bots". Hand-typed replies are not restricted. Source: PiunikaWeb, 24 Feb 2026. https://piunikaweb.com/2026/02/24/x-api-blocks-automated-spam-replies/
- [FACT] X Developer Guidelines (fetched 5 Dec 2026, no date): replies "Only if user engaged first. Max 1 reply per interaction." DMs "Only after user DMs you first." Not allowed: auto-replies to keyword mentions, auto-DM to new followers, bulk DMs, uninvited @mentions. "Non-API automation (scraping, browser automation) results in permanent suspension." Bots must turn on the "Automated" label, say who runs them, and "cannot impersonate humans". https://docs.x.com/developer-guidelines
- Conflict to note: the Developer Guidelines page says no written approval from X is needed if the rules are followed. A vendor summary of the Help Center automation rules (updated April 2026) says AI reply bots need "prior written and explicit approval from X". I could not open help.x.com (403). Treat approval as possibly required. Source of the summary: OpenTweet, 10 Oct 2026. https://opentweet.io/answers/does-x-allow-ai-generated-content
- [FACT] May 2026: X suspended accounts that used AI agents to reply while posing as humans (about four named, including @heygurisingh). Bier reportedly said AI for proofreading is fine and summoning a bot such as Grok or AskPerplexity is fine. Penalty was full suspension. Source: PiunikaWeb, 28 May 2026 (single secondary source). https://piunikaweb.com/2026/05/28/x-suspend-accounts-ai-replies/

### 2.3 Which patterns are allowed

| Pattern | Status | Source |
|---|---|---|
| Bot account that replies only when a user tags it | Allowed. It is now the only reply pattern the self-serve API accepts. Needs the Automated label. | PiunikaWeb 24 Feb 2026; X Developer Guidelines |
| Bot that replies to keywords or to random posts | Not allowed; also blocked at the API | same |
| Auto-DM to followers or to people who liked a post | Not allowed | X Developer Guidelines |
| Founder replying by hand | Allowed | same |
| AI drafts, founder reads and posts by hand, low volume | Grey. Undisclosed AI replies at volume led to suspensions | PiunikaWeb 28 May 2026 |
| Browser extension or script that posts replies | Not allowed; permanent suspension | X Developer Guidelines |

### 2.4 How founders use replies and build-in-public, with numbers

- Evidence is weak. I found no verified case of "first 100 users from X replies". Indie Hackers posts were blocked (403); I only have search summaries: one founder reports about 18 posts and 250+ replies on the most active day; one reports 560K impressions in 10 days from zero followers but sells this as a service; one reports 30 to 1,000 followers in 14 days. None reports signups. [VENDOR, self-reported] https://www.indiehackers.com/post/how-i-got-560k-impressions-on-x-in-10-days-with-zero-followers-and-zero-ad-spend-33c1e4d720
- Reach rules are also unverified: blogs reading X's open-sourced ranking code say author replies carry high weight, replies from accounts under 1,000 followers pass an extra spam screen, and Premium accounts rank higher in replies; the "links are down-ranked" claim is contested. Sources: Hackernoon 2026 https://hackernoon.com/i-read-xs-open-source-algorithm-heres-what-actually-matters-in-2026 ; Sprout Social https://sproutsocial.com/insights/twitter-algorithm/
- Views do not equal users: Cluely's launch video had 13.2M X views (20 Apr 2025) and the company reached about 100,000 users by July 2025, but one UGC video with 49M views produced fewer than 100 downloads by the founder's own account. Source: viral.app, Oct 2026 (vendor blog). https://viral.app/blog/cluely-viral-strategy
- When X works, it is because the artifact is about the poster: Wordware's "roast my Twitter" page (public URL per handle) reached about 7M users in 10 days to 3 weeks from 2 Aug 2024, seeded by the founder's tweets and investors with large followings; it cost about $45K in the first three days. Source: founder's write-up, Aug 2024. https://kozera.substack.com/p/story-of-the-legendary-launch-wordware Receiptify: one tweet on 20 Sep 2020 with about 31,000 retweets, over 1M uses in the first months. Source: Heavy, Sept 2020 https://heavy.com/news/2020/09/receiptify-spotify ; CMU interview https://studioforcreativeinquiry.org/wp-content/uploads/2021/06/Interview_with_Michelle_Liu_The_Tartan.pdf
- [INFERENCE] For a founder with no audience, three weeks of daily hand replies should be planned as 5 to 20 testers, not 100. X is better for a single shareable demo than for reply volume.

### 2.5 Answer: "reaching people through comments on X"

- By hand: allowed. Useful, slow.
- Automated: only the summoned-bot form is allowed. A natural fit: a user tags the bot under their own post or the bot answers "ask me about @user" only when @user has opted in and tagged it. Never reply uninvited.

---

## 3. Other surfaces (India-first)

| Surface | What is allowed | Cost | Expected yield for first 50 (my estimate unless sourced) |
|---|---|---|---|
| WhatsApp personal sharing (chats, groups, Status) | A user sharing a URL is ordinary use. [FACT] Updates tab (Status and Channels) is used by 1.5B people a day (Meta, 16 Jun 2025). https://about.fb.com/news/2025/06/helping-you-find-more-channels-businesses-on-whatsapp/ | Free | Highest in India. Status is the Indian story. Depends on the link preview card. |
| WhatsApp Channels | One-way broadcast; guidelines last updated 16 Feb 2024; avoid too many or low-quality updates. https://www.whatsapp.com/legal/channels-guidelines | Free | Near zero without an audience. |
| WhatsApp Business API bot | [FACT] Must have the person's number and opt-in (policy updated 23 Sep 2026). https://whatsappbusiness.com/policy/ General AI assistants barred since 15 Jan 2026 (see 8 Nov research). | Per message | Not available for this product. |
| WhatsApp bulk or unofficial tools | [BACKGROUND] Banned; WhatsApp bans accounts for automated or bulk messaging. The FAQ page did not load, NOT VERIFIED today. | n/a | Do not use. |
| Telegram | [FACT] "Bots can't start conversations with users. A user must either add them to a group or send them a message first." 30 messages per second free broadcast. https://core.telegram.org/bots ; https://core.telegram.org/bots/faq | Free | Covered on 8 Nov. Good as a chat surface, weak as a sharing surface for mainstream Indian users. |
| LinkedIn by hand | [FACT] LinkedIn bans "any third party software, including crawlers, bots, browser plug-ins, or browser extensions" that scrape or automate; accounts get restricted or shut. https://www.linkedin.com/help/linkedin/answer/a1341387 By hand: posts, comments, the Featured link on the profile. | Free | 10 to 50 if one post lands. Best evidence of any channel for this product type: Boardy and Series both grew from LinkedIn posts (section 6). |
| Reddit | NOT VERIFIED today (rules pages blocked). [BACKGROUND] Site-wide spam rule plus each subreddit's own self-promotion rule; r/SideProject and showcase threads allow it; many Indian subs remove it. [VENDOR] One founder got 60 of the first 100 users from one post (Indie Hackers, unverified). | Free | 0 to 30 per post; high variance; removal risk. |
| Discord | NOT VERIFIED today (403). [BACKGROUND] Self-bots (automating a user account) are banned; servers have promo channels. | Free | 0 to 10 per server. |
| Product Hunt | [FACT] H1 2026: 3,869 launches; solo launches averaged 123 upvotes vs about 227 for teams. https://www.producthunt.com/p/anysite/who-actually-launched-on-product-hunt-in-2026 Anecdotes 2026: 6 upvotes and 0 users after two weeks https://dev.to/aritomofukuda/2-weeks-after-product-hunt-the-numbers-nobody-shows-you-1m2b ; "400 signups, 1 paying customer"; "Top 50, zero signups" (Indie Hackers titles via search). | Free | 0 to a few hundred signups, mostly makers outside India. Not for the first 50. |
| Peerlist Launchpad | NOT VERIFIED today (403). [BACKGROUND] Free weekly launch board, India-heavy maker and designer crowd, profile-centric users. | Free | 5 to 30 (guess). Audience fits "a link that introduces me". |
| Hacker News (Show HN) | [FACT] 28,302 Show HN posts in 2025, an estimated 200+ a day in 2026; median score 2 points; 50+ points is the top 6%. https://danfking.github.io/blog/2026/04/23/show-hn-by-the-numbers/ [VENDOR] Front page: 5,000 to 30,000 visits and 50 to 400 signups; anecdotes: 10K views and 60 signups; 390 visits and 21 signups. https://hub.causo.ai/guides/show-hn-launch-playbook-technical-founders-2026 | Free | Most likely 0. Consumer AI is a hard sell there. |
| Indian founder and student communities | NOT VERIFIED today (no searches left). The 8 Nov research covers group admins and campus programmes. | Free | See playbook; treat as warm-intro sources, not broadcast targets. |
| Small paid test (Instagram, India) | [VENDOR] CPM Rs 45 to 400; CPC Rs 4 to 55; Reel CPM Rs 45 to 140; Story CPM Rs 80 to 200; Rs 500 a day is a workable floor (Upgrowth, Apr 2026, estimates labelled Sep 2026). https://upgrowth.in/instagram-ads-pricing-india-2026/ | Rs 3,000 to 5,000 | [INFERENCE] 100 to 800 clicks; at 5 to 10 percent activation, 5 to 80 testers. Good for testing hook wording, poor for feedback quality. |

---

## 4. Self-spreading links

### 4.1 Case numbers

Anonymous question links
- NGL. [FACT] Launched Dec 2021; under about 1,000 downloads a week until June 2022; then weekly downloads rose 41,500 percent and it reached nearly 3M devices in one week and No. 1 on the US App Store (Appfigures, 17 and 24 Jun 2022). https://appfigures.com/resources/insights/20220624/1-ngl-is-still-the-hottest-app-in-the-us-but-is-it-making-money 15M installs by 11 Jul 2022; India about 1.5M (10 percent), Indonesia 3.1M; $2.4M spent in-app; installs fell 41 percent from late June to early July. TechCrunch posted the link in a story, removed it almost at once, and still received "questions". https://techcrunch.com/2022/07/11/anonymous-social-ngl-tops-15m-installs-2-4m-in-revenue-as-users-complain-about-being-scammed
  - What went wrong. [FACT] FTC and Los Angeles DA, 9 Jul 2024: $5M ($4.5M redress, $500K penalty); banned from offering the app to under-18s (first such FTC ban); NGL sent computer-generated messages such as "are you straight?" and "I know what you did" that looked like they came from friends; sold "hints" at up to $9.99 a week that did not reveal senders; falsely claimed AI moderation stopped bullying; executives told staff to recruit popular high-school students through school Instagram pages. https://www.ftc.gov/news-events/news/press-releases/2024/07/ftc-order-will-ban-ngl-labs-its-founders-offering-anonymous-messaging-apps-kids-under-18-halt
  - How it spreads. [BACKGROUND, consistent with the sources] The poster shares a link sticker in a story; viewers answer on a web page with no install; the poster reposts each answer as a new story, so every answer is a new ad for the link.
- Sendit. [FACT] FTC and DOJ complaint announced 29 Sep 2025: fake messages generated by the company, over 116,000 users reporting an age under 13 in 2022, "tens of millions" in subscription revenue. Pending. https://www.ftc.gov/news-events/news/press-releases/2025/09/ftc-alleges-sendit-app-its-ceo-unlawfully-collected-personal-data-children-deceived-users-about
- Sarahah. [FACT] About 300M registered accounts (not actives); after Snapchat allowed links in July 2017 it reportedly went from rank 1,500 to 1 in 12 days; Apple and Google removed it in Feb 2018 after a bullying petition with about 470,000 signatures; "millions" of monthly actives by 2019; closed 2021. https://en.wikipedia.org/wiki/Sarahah ; https://techcrunch.com/2019/01/31/after-bans-from-apple-and-google-sarahah-debuts-enoff-for-anonymous-feedback-at-work
- Tellonym. [FACT] 700,000 registered (May 2017), 2M (June 2018), 10M+ (June 2020); repeated bullying and suicide-incitement concerns. https://en.wikipedia.org/wiki/Tellonym
- tbh and Gas (compliment polls, not links, but the same teen loop). [FACT] tbh: acquired by Facebook 16 Oct 2017, shut July 2018 for "low usage"; one secondary source says 5M downloads and 2.5M DAU in 9 weeks. Gas: launched Aug 2022; 1M+ active users and about 300,000 downloads a day in Oct 2022; 5.1M downloads by early Nov; a false trafficking rumour made 3 percent of users uninstall in a day; bought by Discord 17 Jan 2023; shut 7 Nov 2023 after a "steep decline". https://en.wikipedia.org/wiki/Gas_(app) ; https://techcrunch.com/2023/10/19/discord-kills-gas-anonymous-compliments-app-bought-nine-months-ago

Utility links
- Linktree. [FACT] Built 2016; 3,000+ signups overnight after an unplanned Product Hunt post; 50M users by May 2024; company says growth was word of mouth with no paid marketing past about 4M users. https://linktr.ee/blog/we-are-linktree ; https://en.wikipedia.org/wiki/Linktree
- Calendly. [FACT] 10M+ users by 2021, ARR $270M by end of 2023 (Sacra estimate), growth credited to invitees seeing the booking page. The invitee-to-signup rate is not public. https://sacra.com/c/calendly
- Typeform. [VENDOR, secondhand] "Every two new sign-ups generated an additional sign-up" (K about 0.5). [FACT] Changing the footer to "Create your own typeform" lifted click-through by 200 percent (Typeform, 2017). About 50M form landings a month in 2018. https://thenextweb.com/news/why-typeform-is-awesome ; https://kylepoyar.substack.com/p/typeforms-viral-growth-and-its-disruption
- Loom. [FACT] About 3,000 users from Product Hunt launch days, then 3,000 to 20,000 through champions inside companies. https://www.lennysnewsletter.com/p/how-the-biggest-consumer-apps-got (12 May 2020)
- Partiful. [FACT] 500,000 MAU in Q1 2025 (Sensor Tower, up 400 percent year on year); 2M new users in 2025; guests RSVP from the link with no install. https://www.nbcwashington.com/news/business/money-report/meet-partiful-the-gen-z-party-planning-staple-thats-taking-on-apple/3895482/ ; https://sacra.com/research/partiful

Shareable results
- Wordle. [FACT] 90 players on 1 Nov 2021, 300,000 on 2 Jan 2022, over 2M a week later; the emoji share grid was added in Dec 2021; the maker said most players do not post results. https://www.weforum.org/stories/all/wordle-game-new-york-times-business-plan/
- Spotify Wrapped. [FACT] Redesigned in 2019 on the story format to ease Instagram sharing; 1.2M Twitter posts in Dec 2019. https://en.wikipedia.org/wiki/Spotify_Wrapped Later engagement and share counts NOT VERIFIED today.
- Receiptify and Wordware roast: see section 2.4.
- 16Personalities. [FACT, self-reported counter] 1,383M+ tests taken in total, 99K+ "today" (homepage, Dec 2026). https://16personalities.com/
- "How well do you know me" quiz links: a common WhatsApp format in India (Gizbot explainer) but I found no traffic numbers. NOT VERIFIED. https://www.gizbot.com/apps/features/friendship-quiz-how-to-play-share-friendship-quiz-on-whatsapp-072500.html
- Bumble and Hinge prompts: no numbers gathered. NOT VERIFIED.

### 4.2 Viral coefficients and tap rates

- Published K values are rare. Typeform about 0.5 (secondhand). A waitlist vendor claims 1.1 to 1.5 for successful consumer products (8 Nov research; weak). OpenView: the fastest-growing product-led companies get 2x the share of signups from product referrals (Kyle Poyar, 6 Apr 2022). https://www.growthunhinged.com/p/your-guide-to-product-virality
- [INFERENCE] Plan for K well under 1. A link loop multiplies whatever other channel feeds it; it rarely replaces one. The apps that went above 1 (NGL, Sarahah, Gas) did so for weeks, with teens, and then collapsed.
- Story link taps: no primary benchmark exists. Anecdotes: 1 to 5 percent of viewers tap a link sticker; interactive stickers (poll, question, quiz) get 12 to 18 percent; small accounts reach about 6 to 20 percent of followers per story. Source: CreatorFlow, 2026, citing Socialinsider and Hootsuite. https://creatorflow.so/blog/instagram-story-link-sticker/
- [INFERENCE] Worked example: a user with 500 followers gets 50 to 100 story viewers and 1 to 5 link taps from a plain "ask my AI" sticker. That is too few to spread by itself. The anonymous apps beat this because (a) the viewer gets to say something to or about the poster, and (b) the poster reposts each answer as a new story, many times.

### 4.3 What makes a recipient tap, and what makes them create their own

[INFERENCE, drawn from the cases above]

Tap
1. It is about the viewer or the relationship, not only about the poster ("would we get along?", "what does my AI say about you?"). NGL, tbh, quizzes.
2. It is safe curiosity: ask what you would not ask directly, with no install and no login (NGL, Sarahah, Partiful).
3. There is a visible result others already got: reposted answers act as proof and as prompts (NGL reposts, Wordle grids, roast pages).
4. There is a score or a game (quiz links, Wordle).
5. The preview is specific. A named, personal card beats a generic logo.

Create their own
1. The "make yours" button appears right after the answer, at the moment of interest. Typeform's "Create your own" wording tripled clicks.
2. Creation takes under a minute and needs no app (Linktree, Receiptify, the roast page).
3. The output is identity content the creator is proud or amused to post (Wrapped, Receiptify, 16Personalities).
4. The visitor has already invested (asked questions), so the product can offer "your AI already knows three things about you".

What killed the anonymous apps, and the matching rule for this product
- Fake engagement (NGL, Sendit): never generate questions that look like they came from a real visitor. If sample questions are shown, label them as samples.
- Bullying: here the visitor talks to an AI, and the owner sees what was asked. The new risk is the AI saying something false or private about the owner. Owner approval of facts and a "things my AI will not discuss" list are needed.
- Minors: NGL was banned for under-18s. Use an 18+ gate. [BACKGROUND] India's DPDP Act requires verifiable parental consent for under-18 data; details NOT VERIFIED today.
- Paywalled "who asked": the FTC treated NGL's hints as deception. Tell visitors up front whether the owner can see their questions and identity.
- Fad decay: Gas went from 1M actives to shutdown in 13 months. A novelty loop needs a lasting use behind it (the resume, LinkedIn and email-signature cases below).

### 4.4 Design options for "ask my AI about me"

All use the plain link, so all are within platform rules. Hook wording is my suggestion to be tested, not sourced.

| Placement | Mechanics | Hook wording to test | Notes |
|---|---|---|---|
| Instagram story, link sticker | Slide 1: hook plus sticker. Later slides: reposted Q&A cards (question, AI answer, link). The repost is the engine. | "Ask my AI anything about me. It is more honest than my bio." / "Ask my AI if we would get along." / "3 questions. My AI answers. I do not see your name." (only if true) | Change sticker text from the default to "ASK". New accounts may wait 7 to 14 days for stickers. Page must work inside Instagram's in-app browser with no login. |
| Instagram story, question sticker first | Use the native question or poll sticker ("What should I ask my AI about me?"), then answer with AI cards and the link. | "Send a question. My AI answers the best ones." | Interactive stickers get 12 to 18 percent interaction vs under 5 percent for links (vendor figure). The link comes second. |
| Instagram bio link | Permanent link. | "Ask my AI →" | Low volume, steady. |
| WhatsApp Status | Image card plus link in caption; link preview card must show the person's name and photo. | "Mere baare mein kuch bhi pucho. Mera AI jawab dega." / "Ask my AI what I am really like." | The Indian default. Viewers are close contacts, so curiosity is higher and abuse lower. |
| WhatsApp group or 1:1 | Friend-to-friend dare. | "Ask my AI one thing about me and send me the screenshot." | Screenshot-back creates conversation and the next share. |
| LinkedIn Featured link and post | Featured section link; a post with a 30-second screen recording. | "Skip the intro call. Ask my AI about my work." / "Hiring? Ask my AI about any project I have done." | Lasting use case. Fits how Boardy and Series spread. |
| X bio and pinned post | Link in bio; pinned demo clip; optional summoned bot. | "Do not DM me 'tell me about yourself'. Ask my AI." | Put the link in the bio, not in bot replies ($0.20 per post with a URL). |
| Email signature | One line under the name. | "Want the 2-minute version of me? Ask my AI: [link]" | Slow, high intent. |
| QR on a resume | QR beside the header. | "Recruiter? Scan and ask my AI about anything on this page." | Strong for students in placement season; the AI must refuse what the owner has not approved. |

---

## 5. First 50 to 100 testers with no audience

### 5.1 What named products did at the start

| Product | Week-one or early move | Numbers | Source and date |
|---|---|---|---|
| Poke (Interaction Co.) | Beta from April 2025 on one phone line with a small test group, then about 20 lines, then hundreds. The waitlist was a chat in iMessage where people argued with the bot for access and haggled the price ($10 to $30 a month). | 6,000 testers and 200,000 messages a month in beta (search summary); 10,000 messages in a day soon after scaling; "hundreds of thousands" of users and 100M messages in three months by July 2026. | Linq customer story https://linqapp.com/blog/poke-customer-story ; TechCrunch 8 Apr 2026 https://techcrunch.com/2026/04/08/poke-makes-ai-agents-as-easy-as-sending-a-text/ ; TechCrunch 24 Jul 2026 https://techcrunch.com/2026/07/24/why-cognition-bought-poke-ai-personality-is-becoming-a-competitive-advantage/ |
| Boardy | Launched Oct 2024 as a phone call with an AI. Users posted about the call on LinkedIn. The founder emailed everyone who had tried it. | 10,000+ calls and 9,000+ connections soon after launch; 10,000+ users by Jan 2025; 25,000+ users, 38,000 LinkedIn followers, 1,000+ calls a day by 12 Feb 2025; zero revenue. | Kitsune VC note, 12 Feb 2025 https://kitsune-vc.beehiiv.com/p/boardy ; TechCrunch 24 Oct 2024 https://techcrunch.com/2024/10/24/ai-networking-startup-boardy-raises-3m-pre-seed |
| Series | A LinkedIn launch video shot overnight and posted the same day; seeded through the founders' Yale network and a founder podcast (500K views). | Claims 750+ campuses and 82 percent day-30 retention of activated users (company claims, April 2026). No user count. | TechCrunch 24 Apr 2026 https://techcrunch.com/2026/04/24/two-college-kids-raise-a-5-1-million-pre-seed-to-build-an-ai-social-network-in-imessage/ |
| Wordware roast | Founder tweets plus pings to investors with large followings; public page per handle; Product Hunt the same day. | About 7M users, 272K registrations by 14 Aug 2024. | Founder write-up, Aug 2024 (link in 2.4) |
| Sitch | Team contacted people one by one weeks before each city launch (single App Store review anecdote); every profile checked by hand. | "Tens of thousands" of users in three cities by July 2025. | Global Dating Insights, Jul 2025 https://www.globaldatinginsights.com/news/sitch-reaches-6-7m-in-funding-and-tens-of-thousands-of-users/ |
| Product Hunt (2013) | First 30 users from a supporter email list on day one. | 100 users by the end of week one. | Lenny Rachitsky, 12 May 2020 (link above) |
| Facebook (2004) | One dorm mailing list of about 300 people. | 1,200 to 1,500 registrations in 24 hours. | same |
| Twitter (2006) | One blogger's post. | 250+ signups the next day when the service had under 600 users. | same |

[INFERENCE] Pattern: the first users came from a dense, reachable group the founder already touched (a dorm list, a campus, a founder network), one artifact worth reposting (a call, a roast, a video), and direct personal contact. None started with cold automation.

### 5.2 Cold outreach that is not spam

- [FACT] Cold email baseline: 8.5 percent of outreach emails get a reply; a personalised body lifts replies 32.7 percent; one follow-up lifts replies 65.8 percent (Backlinko and Pitchbox, 12M emails, 2019). https://backlinko.com/email-outreach-study
- NOT VERIFIED: 2025 to 2026 reply rates for cold Instagram, LinkedIn or X DMs. No searches left.
- [INFERENCE] Working numbers to plan with, to be replaced by the founder's own data in week one:
  - People who know the founder: 30 to 50 percent will set it up when asked 1:1.
  - Friends of friends with an intro: 15 to 30 percent.
  - Cold but personalised (refers to their post or project, offers to set it up for them): 5 to 15 percent reply, 2 to 5 percent activate.
  - So 50 activated testers needs roughly 60 to 80 warm asks plus 300 to 500 cold personalised messages. By hand that is about 20 to 25 messages a day for three weeks, spread over WhatsApp, LinkedIn, Instagram and X.
- What keeps it on the right side: one message per person, written for that person, no link in the first cold message on Instagram (ask first, send the link when they answer), stop on no reply, no tools that send for you.

### 5.3 Waitlists

- NOT VERIFIED: real waitlist-to-active conversion rates. No dependable source gathered.
- [FACT] Known waitlist sizes are about demand theatre, not testers: Mailbox about 700,000 queued; Robinhood about 600 concurrent visitors after reaching No. 3 on Hacker News; Superhuman 5,000+ signups in four days from one post (Lenny, 2020).
- [INFERENCE] For 50 testers a waitlist only adds delay. Give access at once. Poke's version is the useful one: the "waitlist" was itself a chat with the product.

### 5.4 Small paid tests in India

- [VENDOR] Costs in section 3. Rs 3,000 to 5,000 buys a clean test of three hook wordings on story or reel placements at Rs 500 a day each.
- [VENDOR] Nano creators cost Rs 500 to 5,000 a reel (8 Nov research). For this product a creator is also a user: their AI link is the content.
- [INFERENCE] Use paid only to learn which hook gets taps. Do not count paid installs as testers for product feedback.

### 5.5 Ethics and ban risk

- Never automate sending on Instagram, X, LinkedIn or WhatsApp outside official APIs. All four name suspension as the penalty (sections 1 to 3). The founder's personal accounts are also the product's only distribution asset, so a ban is costly.
- Disclose AI. X suspended AI replies posing as people (May 2026). Meta requires bot disclosure where the law does and recommends it elsewhere.
- No fake questions or fake visitors (NGL, Sendit).
- Third-party data: an AI that answers about a person will be asked about other people (friends, exes, employers). It should not answer about anyone but its owner.
- 18+ only at the start.

---

## 6. How the closest products grew (case notes)

- Boardy (AI that calls you and makes introductions). Launched Oct 2024. $3M pre-seed (Oct 2024), $8M seed led by Creandum (14 Jan 2025). 10,000+ users by Jan 2025; 25,000+ by Feb 2025; growth "mostly from user-generated content and LinkedIn"; campaigns like "30 Days of Boardy"; founder emailed all users and over 100 invested. Revenue zero in Feb 2025. Sources: Kitsune VC 12 Feb 2025; Creandum 14 Jan 2025 https://creandum.com/stories/backing-boardy-ai Lesson: the experience (a phone call from an AI) was itself the post.
- Series (AI friend in iMessage that introduces students). Founded early 2025 by two Yale students; $3.1M in 14 days (Apr 2025); $5.1M pre-seed reported 24 Apr 2026; claims 750+ campuses and 82 percent D30 retention of activated users (unverified company claims). Spread: LinkedIn launch video, founder podcast, Ivy network. Source: TechCrunch 24 Apr 2026. Lesson: one fast video on LinkedIn plus a dense campus network.
- Delphi (AI clone of an expert that answers for them; the closest product). $16M Series A led by Sequoia, announced 24 Jun 2025; "thousands of creators with active digital minds"; goal of 100,000 to 1M people using it as their main personal page; some creators earn seven figures from clones (company claim); Builder plan $79 a month. Sources: TBPN digest 24 Jun 2025 https://tbpn-digest.vercel.app/story/2025-06-24/delphi-ceo-on-digital-clones-that-scale-personal-expertise-coaches-and-authors-generating-7-figure-revenues ; Fast Company 2025 https://www.fastcompany.com/91356476/delphi-ai-digital-mind [INFERENCE] Delphi sells to people who already have an audience, who then show the clone to that audience. It has not shown that ordinary people's clone links spread. NOT VERIFIED: its share mechanics and current user count.
- Poke (assistant in iMessage). Beta from April 2025 with access gated by a negotiating bot; public launch reported as March 2026; signups up 10x in two months; creators paid $0.10 to $1 per signup through shared "recipes"; first AI agent approved on Apple Messages for Business (4 Jun 2026); bought by Cognition at "low nine figures" (24 Jul 2026); "hundreds of thousands" of users. Cut off from WhatsApp by Meta's ban except some markets. Sources: TechCrunch 8 Apr and 24 Jul 2026; AppleInsider 4 Jun 2026 https://appleinsider.com/articles/26/06/04/first-ai-agent-for-messages-business-chat-approved-by-apple Date conflict: the 8 Nov research shows Poke was already named in Oct 2025 coverage of the WhatsApp ban, so "first launched March 2026" likely means general availability.
- Sitch (AI matchmaker). Launched Dec 2024; $2M pre-seed (Apr 2025), $5M seed led by M13 and a16z speedrun (Jun 2025); pay per setup, $89.99 for three; "tens of thousands" of users in New York, San Francisco and Los Angeles (Jul 2025). First users: personal outreach before each city launch (one anecdote). Sources: TechCrunch 25 Jun 2025 https://techcrunch.com/2025/06/25/sitch-wants-to-fuse-human-personality-and-ai-for-matchmaking ; Global Dating Insights Jul 2025.
- Friend (AI pendant). Over $1M on New York subway ads from late Aug 2025 (11,000 car cards, 1,000 platform posters); ads were widely defaced; about 3,000 units sold and 1,000 shipped by early Oct 2025, about 5,000 by Nov 2025; CEO claimed 200,000 users on 9 Oct 2025 (undefined, unverified). Sources: TechCrunch 27 Sep 2025 https://techcrunch.com/2025/09/27/ai-startup-friend-spent-more-than-1m-on-all-those-subway-ads ; Fortune 1 Oct 2025 https://fortune.com/2025/10/01/who-is-avi-schiffmann-friend-ai-pendant-necklace/ ; CNN via KVIA 16 Nov 2025 https://kvia.com/news/business-technology/cnn-business-consumer/2025/11/16/how-this-tiny-device-became-a-symbol-for-the-backlash-against-ai/ Lesson: outrage buys attention, not buyers; not an option on a tiny budget anyway.
- Cluely. Launch video 20 Apr 2025 (13.2M X views); $5.3M seed next day; $15M a16z round 20 Jun 2025; 700+ paid clippers and 60+ creators by July 2025; about 100,000 users (July 2025); founder retracted a $7M ARR claim on 5 Mar 2026 (corrected: $5.2M ARR in June 2025); repositioned as a meeting note-taker on 5 Nov 2025. One 49M-view video gave under 100 downloads. Source: viral.app, Oct 2026 (vendor blog, mostly the founder's own numbers).
- NGL. See 4.1. 15M installs in about four weeks of mid-2022, India 10 percent of them, then a $5M FTC settlement and a ban on serving minors.

---

## 7. Ranked table of channels (for the first 50 testers)

Yield figures are my estimates for three weeks unless a source is given above.

| Rank | Channel | Allowed? | Effort | Cost | Expected yield | Risk |
|---|---|---|---|---|---|---|
| 1 | 1:1 asks to people the founder knows (WhatsApp, Instagram DM, calls), with setup help | Yes | Medium | 0 | 20 to 35 owners | None |
| 2 | Those owners sharing their link in WhatsApp Status and Instagram stories, with reposted Q&A cards | Yes | Low for founder | 0 | 1 to 5 visitors per plain share; more with reposts; a few new owners | AI says something wrong about an owner |
| 3 | LinkedIn by hand: one demo video post, Featured link, comments | Yes | Medium | 0 | 10 to 50 if a post lands; 0 to 5 if not | None |
| 4 | X by hand: pinned demo, build-in-public posts, replies | Yes | High, daily | 0 (Premium optional) | 5 to 20 | Low |
| 5 | Maker and student communities that allow showcases (Peerlist, permitted subreddits, founder groups through an admin) | Yes, per community rules | Medium | 0 | 5 to 30 | Post removal |
| 6 | Small Instagram ad test of three hooks | Yes | Low | Rs 3,000 to 5,000 | 5 to 80 low-intent testers; clear hook data | Wasted money |
| 7 | 2 to 3 nano creators who set up their own AI and post it | Yes (paid posts need a disclosure label) | Medium | Rs 0 to 10,000 | 10 to 50 visitors each; unknown owners | Low |
| 8 | Comment-to-DM and story-reply auto-reply on the founder's own Professional account | Yes | Medium | 0 or a tool fee | Needs reach first; small now | Low; rare false flags |
| 9 | Summoned bot on X (answers only when tagged) | Yes, labelled; approval may be needed | Medium | About $0.01 to $0.02 per reply; $0.20 with a link | Unknown; later | Policy shift |
| 10 | Product Hunt, Show HN | Yes | Medium, one-off | 0 | 0 to a few hundred signups, wrong audience | None |
| 11 | "Your AI answers your Instagram DMs" as a reviewed app | Yes, after App Review and Business Verification | High, weeks | 0 plus company paperwork | Later feature for creators | Meta may restrict AI as on WhatsApp |
| 12 | Telegram bot | Yes; user must start | Low | 0 | Small for mainstream Indian users | Low |
| 13 | Many cold DMs by hand on Instagram | Not automation, but spam by behaviour | High | 0 | 2 to 5 percent | Restriction of the founder's account |
| 14 | WhatsApp Business API bot | No (AI provider ban) | n/a | n/a | n/a | n/a |
| 15 | Browser extension that sends Instagram DMs or comments; scripts that post X replies; LinkedIn automation; WhatsApp bulk tools | No | n/a | n/a | n/a | Account suspension, permanent on X |

---

## 8. Clear answers

Instagram extension to message people
- No. It breaks Instagram's rules on unofficial automation, and the official API cannot message anyone who has not messaged first. Also not needed: the product is a link, and a link sticker or bio link is fully allowed for every public account. If automation is wanted later, the allowed forms are auto-replies to story replies, DMs and comments, on Professional accounts, inside 24 hours.

Reaching people through comments on X
- By hand: yes, and worth one hour a day, but plan for 5 to 20 testers in three weeks.
- By bot: only a labelled bot that answers when tagged. Since 23 Feb 2026 the API rejects every other kind of reply, and in May 2026 X suspended accounts using AI to reply as if human.

The bigger point
- The link will not spread from a plain "ask my AI about me" post: a 500-follower account gets about 1 to 5 taps per story. The apps that spread did it by reposting each answer and by making the visit about the visitor. The first test is whether owners repost Q&A cards without being asked, and whether visitors create their own. Measure that before any launch.

---

## 9. "First 50 users in 3 weeks" playbook

Before day 1 (2 to 3 days of build; all UI-level)
- The link page opens and works inside Instagram's and WhatsApp's in-app browsers with no login and no install for the visitor.
- A link preview card with the owner's name and photo.
- After each answer: a "Make your own" button; and for the owner, a one-tap share card (question, answer, link) sized for stories and Status.
- Owner controls: topics the AI will not discuss, a view of what was asked, an off switch. Clear line to visitors on what the owner can see. 18+ gate. No generated "sample" questions shown as real.
- Three counters per owner: visitors per share, questions per visitor, new owners per 100 visitors.

Week 1: 15 owners, by hand
- Pick 15 people the founder knows: 6 friends who post stories or Status often, 5 builders or designers active on LinkedIn or X, 4 students near placement season.
- Set each one up on a call or in person (15 minutes). Watch where they hesitate.
- Each posts the link once, with the hook they choose from 4.4. The founder posts too.
- Read every visitor question daily. Fix wrong or awkward answers the same day.
- End-of-week check: visitors per share (aim 5+), questions per visitor (aim 2+), any owner reposting a Q&A card unasked (the key sign).

Week 2: to 35 owners
- Ask every week-one owner for two intros and one reposted Q&A card.
- One LinkedIn post and one X post from the founder: a 30-second screen recording of a real person asking the AI a real question and getting a specific answer. Featured link and bio link set.
- 20 personal messages a day by hand to people who reacted, commented or visited. One message each, no follow-up spam.
- One hour a day of hand-written replies on X and LinkedIn under posts about resumes, intros, networking, "tell me about yourself".
- Post in two communities that allow showcases, after reading their rules.

Week 3: to 50 to 70 owners, and a decision
- Rs 3,000 to 5,000 Instagram test: three hooks, same page, Rs 500 a day each, to learn which wording gets taps.
- Two or three nano creators or campus page admins set up their own AI and post it.
- Optional: Peerlist or a permitted subreddit showcase.
- Decide from the counters:
  - New owners per 100 visitors at 3 or more, and owners reposting cards: the loop has life. Invest in the share card and the "about us" hooks.
  - Under 1 per 100 and no reposts: it is not self-spreading. Position it as a utility for resumes, LinkedIn and email signatures, and grow through LinkedIn and placement-season students instead.

Not in the playbook on purpose: any extension or script that sends messages, a WhatsApp bot, a waitlist, Product Hunt, Show HN.

---

## Could not verify

- X Help Center automation rules (help.x.com returned 403): the exact April 2026 wording, and whether AI reply bots need prior written approval. Two secondary sources conflict.
- Instagram Terms of Use and Help Center wording on automation (pages returned empty bodies).
- Whether Meta's creator-AI DM auto-replies still exist after the 10 Aug 2026 AI Studio change, and whether they were ever offered in India.
- Whether an individual without a registered company can pass Meta Business Verification for Advanced Access; real review timelines.
- The official start date of the 7-day window for ad-started chats (only a vendor gives 28 Sep 2026; Meta's policy text confirms the rule, not the date).
- Any named 2026 case of an account banned for a mass-DM browser extension.
- Reddit, Discord and Peerlist rules and yields as of Dec 2026 (pages blocked; no searches left).
- Indian founder and student communities: none researched in this run.
- Reply rates for cold DMs on Instagram, LinkedIn and X in 2025 to 2026; waitlist-to-active conversion rates. My planning numbers in 5.2 are estimates.
- Viral coefficients for Calendly, Loom, Linktree, NGL: not published. Typeform's 0.5 is secondhand.
- Spotify Wrapped engagement and share counts after 2019; Hinge and Bumble prompt data; traffic of Indian "how well do you know me" quiz sites.
- Almost all growth numbers for Boardy, Series, Poke, Delphi, Cluely, Friend and Wordware are company or founder claims.
- X ranking claims (small-account spam screen, link down-ranking, Premium reply boost) come from blogs reading the open-source code.
- India DPDP rules on under-18 users as they apply here.
- Indie Hackers posts on X-reply and Reddit growth could not be opened; only titles and search summaries were seen.

## Open questions

1. Do owners repost Q&A cards without being asked? This decides whether the link spreads or is only a utility.
2. Which framing gets taps in India: curiosity about the owner, "would we get along", or a quiz or score? Needs the Rs 3,000 to 5,000 hook test.
3. Should visitors be anonymous to the owner? Anonymity raised taps for NGL and also caused its harms. What is the honest middle (owner sees questions, not names)?
4. Who is the first owner: students in placement season (resume QR, LinkedIn), creators with 2K to 20K followers (story link), or builders (X, Peerlist)? The three need different hooks.
5. How will the AI handle questions about other people, and false or embarrassing answers about its owner? This is the product's version of the bullying problem.
6. Is a summoned X bot worth building, given possible approval needs and $0.20 per reply with a link?
7. Will Meta extend its WhatsApp AI-provider ban to Instagram messaging? If so, the "AI answers your DMs" feature has no future there.
8. Does the founder have a registered entity for Meta Business Verification if the DM feature is wanted later?
9. A follow-up run with fresh search budget should cover: Indian communities, Reddit and Peerlist rules, cold DM reply rates, waitlist conversion, and the X Help Center text.
