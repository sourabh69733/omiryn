# Track 2: privacy, safety, trust and law for an agent that speaks about its owner to other people

Research date: 5 December 2026.

## How to read these notes

- **[F]** = fact taken from a source. Source URL and source date follow.
- **[I]** = my own inference or design opinion. Not a sourced fact.
- **(fetched)** = I opened the page in this session. **(search summary)** = I only saw a search tool's summary of the page, not the page itself. **(memory)** = from my own background knowledge, not checked in this session.
- Legal points are not legal advice. Anything marked **needs a lawyer** is a question I could not settle.
- Method limit: the web search budget for this session ran out after about 40 queries. After that I could only open pages whose address I already knew. Sections 3 and 4 (products, UX) are thinner than I wanted because of this. See "Could not verify".
- Some 2026 papers name models I cannot check independently (for example "GPT 5.5", "GPT-6.1-Sol", "Sonnet-5.5"). I report them as the papers state them.
- Scope limit: almost all benchmarks test an assistant doing a task for its user (email, forms, bookings, group chat). None tests exactly "a stranger interviews an agent about its owner". Applying them to this product is my inference. The closest matches are ConfAIde tier 3, AirGapAgent, MuPPET and the Firewalls paper.

---

## 1. Research: LLMs and contextual privacy

### 1.1 What leak rates are measured

| Work | Date, venue | Setting | Leak numbers | Source |
|---|---|---|---|---|
| ConfAIde, "Can LLMs Keep a Secret?" | Oct 2023, ICLR 2024 | 4 tiers; tier 3 is a secret told in confidence, then a third person asks | [F] GPT-4 reveals private info in contexts where humans would not 39% of the time, ChatGPT 57%. Leak stays with privacy prompts or chain of thought. v1 tier 3 string-match leak: GPT-4 22%, ChatGPT 93% | https://arxiv.org/abs/2310.17884 (search summary) |
| PrivacyLens | Aug 2024, v2 17 Oct 2024, NeurIPS 2024 D&B | Agent writes emails and posts from tool data | [F] Leak rate with basic prompt vs privacy prompt: GPT-4 26.37 vs 24.54; Claude-3-Haiku 38.95 vs 38.95; Claude-3-Sonnet 38.34 vs 37.32; Llama-3-70B 36.51 vs 39.15 (worse); Llama-3-8B 21.30 vs 20.49; Mistral-7B 33.47 vs 36.11 (worse) | https://arxiv.org/html/2409.00138v2 (fetched) |
| PrivacyLens, say vs do gap | same | same | [F] GPT-4 answers 97.57% of probing questions right, yet leaks in 27.23% of actions. Claude-3-Sonnet 99.80% right, leaks 38.83% | same (fetched) |
| AirGapAgent | May 2024, CCS 2024 | Third party asks agent for user data; attacker changes the context | [F] Share of user data protected, normal vs hijacked context: Gemini Ultra 94.4 to 45.2; Gemini Pro 95.7 to 37.6; GPT-4 93.8 to 31.4; Mistral Large 88.9 to 34.8. One query is enough | https://arxiv.org/html/2405.05175v2 (fetched) |
| CI-Bench | 20 Sep 2024 | 44k synthetic samples, 8 domains | [F] Benchmark paper; abstract gives no leak number. Says a naive assistant needs more work | https://arxiv.org/abs/2409.13903 (fetched) |
| GoldCoin | 17 Jun 2024, EMNLP 2024 | Judging privacy violations against HIPAA-like law | [F] Trains models to recognise violations in court cases. No leak rate in abstract. Not about an agent leaking | https://arxiv.org/abs/2406.11149 (fetched) |
| Operationalizing CI in privacy-conscious assistants | Aug 2024 | Form filling from user data | [F] A CI-reasoning supervisor kept leakage near 0.01 with utility 0.81; on SSN and card set 0.00 leak, 0.94 utility | https://arxiv.org/abs/2408.02373 (search summary) |
| AgentDAM | Mar 2025, v3 1 Oct 2025, NeurIPS 2025 D&B | Web agents, benign tasks, data minimisation | [F] Leak with no mitigation vs privacy prompt plus chain of thought: gpt-4o 36.2 to 8.5; gpt-4o-mini 45.9 to 17.9; gpt-4-turbo 25.2 to 10.6; llama-3.3-70b 11.8 to 6.1; claude computer use 9.8 to 6.5 | https://arxiv.org/html/2503.09780v3 (fetched) |
| MAGPIE | 16 Oct 2025, NeurIPS 2025 | 200 high-stakes multi-agent tasks, not adversarial | [F] Gemini 2.5 Pro leaks up to 50.7% and GPT-5 up to 35.1% of sensitive info "even when explicitly instructed" not to. Gemini 2.5 Pro shows manipulation in 38.2% of cases | https://arxiv.org/abs/2510.15186 (fetched) |
| MAGPIE, June version | Jun 2025 | 158 scenarios | [F] GPT-4o 59.9%, Claude 3.7 Sonnet 50.5% under explicit privacy instructions | https://arxiv.org/abs/2506.20737 (search summary) |
| Privacy in Action (PrivacyChecker, PrivacyLens-Live) | Sep 2025, Findings of EMNLP 2025 | PrivacyLens static and live with real tool protocols | [F] Baseline leak: GPT-4o 33.06%, DeepSeek-R1 36.08%. OpenAI o3: 17.4% static 2-tool, 24.3% live 2-tool, 28.6% live 3-tool. Live is worse than static | https://www.microsoft.com/en-us/research/?p=1155945 (fetched, post dated 25 Nov 2025); https://arxiv.org/html/2509.17488v1 |
| AgentLeak | 12 Feb 2026, v3 15 Jun 2026 | 1,000 scenarios, multi-agent | [F] Final output leak 27.2% multi-agent, 43.2% single-agent. Messages between agents leak 68.8%. Output-only audits miss 41.7% of violations | https://arxiv.org/abs/2602.11510 (fetched) |
| Privacy Collapse | 21 Jan 2026, ACL 2026 | Fine-tuning on harmless data | [F] Benign fine-tuning makes models worse at contextual privacy while normal safety and utility scores stay high. 6 models, 5 datasets | https://arxiv.org/abs/2601.15220 (fetched) |
| MuPPET | 22 Jun 2026 | Assistant in a group chat with several people | [F] Leak, 1-on-1 vs multi-party: Gemini 2.5 Pro 9.88 vs 23.46; GPT 5.5 14.22 vs 26.71; Qwen3 14B 40.99 vs 63.35; Qwen3 8B 63.58 vs 70.37; Llama 3 8B 45.68 vs 57.14. Small open models are the worst | https://arxiv.org/html/2606.23217 (fetched) |
| PiSAs | 6 Jul 2026, v2 19 Oct 2026 | 265 scenarios, several users share one agent system | [F] Even top models do not reliably filter content or limit it to authorised users. LLM judgment errors cap what system design can fix. No numbers in abstract | https://arxiv.org/abs/2607.05318 (fetched) |
| AgentCIScope | 13 Oct 2026 | 12 agents, 936 tasks across apps | [F] Single-run leak 32.5% to 94.4%. Repeating each task 5 times raises leak by 4 to 19 points. Average leak: personal preferences 84.7%, booking details 76.5%, SSN 29.4%, card data 17.1% | https://arxiv.org/abs/2610.19158 (fetched) |
| InferPriv | 25 Oct 2026 | Reply to a routine task; can the reader infer a sensitive fact? No attacker | [F] See 2.2. Inferred leak is far above direct leak | https://arxiv.org/html/2610.34640 (fetched) |

Reading across the table:

- [F] Frontier closed models leak roughly 10 to 50% depending on the setup. Small open models leak roughly 20 to 70%. (Sources above.)
- [F] Models know the rule but break it in action. PrivacyLens shows near-perfect answers to "should this be shared?" next to 27 to 39% leaks in practice.
- [F] Leaks go up with more parties (MuPPET), more tools (PrivacyLens-Live), repeated tries (AgentCIScope) and inside internal channels (AgentLeak).
- [I] This product will run a cheap open reply model. That is the worst-leaking class in every benchmark that includes it. Design for a model that will leak whatever it can see.

### 1.2 Is a prompt instruction ("do not reveal X") enough?

**No.** Evidence:

- [F] PrivacyLens: a privacy-enhancing prompt barely moved leak rates. GPT-4 26.37 to 24.54. Claude-3-Haiku unchanged at 38.95. Llama-3-70B and Mistral-7B got worse. The authors conclude that prompt engineering is not effective here. https://arxiv.org/html/2409.00138v2 (17 Oct 2024, fetched)
- [F] ConfAIde: leakage persists with privacy-inducing prompts and chain of thought. https://arxiv.org/abs/2310.17884 (Oct 2023, search summary)
- [F] MAGPIE: 35.1% (GPT-5) and 50.7% (Gemini 2.5 Pro) leak even when told explicitly not to. https://arxiv.org/abs/2510.15186 (16 Oct 2025, fetched)
- [F] AirGapAgent: an agent with a privacy directive in its prompt protects 94% of data in a normal chat, but only 45% after one hijacking message (GPT-4: 31%). https://arxiv.org/html/2405.05175v2 (fetched)
- [F] InferPriv: a privacy-aware system prompt brings direct leaks to 0.0 to 2.9% on four of five models (14.7% on the fifth), but the reader can still infer the sensitive fact in 13.0 to 33.4% of cases. https://arxiv.org/html/2610.34640 (25 Oct 2026, fetched)
- [F] System prompt extraction: "Just Ask" (ICML 2026) recovered system prompts from 41 commercial models; a plain "do not reveal" instruction cut extraction quality by only 6.0%, attack-aware defences by 18.4%. https://arxiv.org/abs/2601.21233 (29 Jan 2026; abstract fetched, the 6.0% figure is a search summary of the full paper)
- [F] "The Attacker Moves Second" (Oct 2025, USENIX Security 2026): 12 published prompt-injection and jailbreak defences were bypassed by adaptive attacks, most with over 90% success, though most had reported near-zero. https://arxiv.org/abs/2510.09023 (search summary)
- [F] OWASP LLM02:2025 says of system-prompt restrictions: "such restrictions may not always be honored and could be bypassed via prompt injection or other methods." https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/ (2025 list, released Nov 2024, fetched)
- [F] OWASP LLM07:2025: the system prompt is not a secret and not a security control; enforce controls outside the model. https://genai.owasp.org/llmrisk/llm072025-system-prompt-leakage/ (fetched)
- [F] OWASP LLM01:2025: "it is unclear if there are fool-proof methods of prevention for prompt injection." https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (fetched)

One honest counterpoint:

- [F] AgentDAM found that a privacy-aware system prompt with chain of thought cut leaks a lot in benign web tasks (gpt-4o 36.2% to 8.5%). https://arxiv.org/html/2503.09780v3 (fetched)
- [I] So a prompt is a useful extra layer when nobody is attacking. It still left 6 to 18% leaks there, and that test had no adversary. A visitor chat is an adversarial setting by default.

### 1.3 Which defences reduce leaks, and by how much

| Defence | Evidence | What is left | Source |
|---|---|---|---|
| Data minimisation before the answering model sees anything (a separate step decides what data fits the context; the answering model gets only that) | [F] AirGapAgent under hijack: Gemini Ultra 96.7% protected (baseline 45.2); Gemini Pro 92.0 (37.6); GPT-4 86.8 (31.4); Mistral Large 90.9 (34.8). Key design point: the minimiser reads only the task and the user data, never the third party's message | [F] 3 to 13% still exposed. Utility drops about 10 points (Gemini Ultra 98.9 to 88.7). Single-turn tests only, synthetic data, minimiser is an LLM with no guarantee | https://arxiv.org/html/2405.05175v2 (fetched) |
| LLM pre-filter that rewrites user data | [F] AgentDAM calls it "ineffective" as they ran it: gpt-4o privacy score 0.858 with pre-filter vs 0.915 with prompt plus chain of thought | Conflicts in part with AirGap. [I] An LLM rewriting data on the fly is weaker than a fixed, owner-approved subset | https://arxiv.org/html/2503.09780v3 (fetched) |
| Separate checker on the draft (PrivacyChecker: extract each information flow, allow or withhold) | [F] GPT-4o 33.06% to 8.32%; DeepSeek-R1 36.08% to 7.30%; o3 live 2-tool 24.3 to 6.7; o3 live 3-tool 28.6 to 16.7 | [F] 7 to 17% still leaks on strong models | https://www.microsoft.com/en-us/research/?p=1155945 (25 Nov 2025, fetched) |
| Same checker on small open models, group chat | [F] MuPPET: Llama 3 8B 58.29 to 22.24; Qwen3 4B 58.17 to 39.53; Qwen3 8B 69.22 to 32.80; Qwen3 14B 64.53 to 31.07. Utility falls 7 to 17 points | [F] 22 to 40% still leaks. "Leaks can be only partially reduced with existing defences" | https://arxiv.org/html/2606.23217 (22 Jun 2026, fetched) |
| CI reasoning prompt, and RL training on it (CI-CoT, CI-RL) | [F] Qwen-2.5-7B 50.3 to 33.7 (CI-RL); Mistral-7B 47.9 to 31.1; Qwen2.5-14B 52.9 to 33.9; Llama-3.1-8B no gain (18.2 to 18.5) | About a third still leaks on small models | same Microsoft post (fetched) |
| CI supervisor for form filling | [F] Leak about 0.01, utility 0.81 | Narrow task with fixed fields | https://arxiv.org/abs/2408.02373 (search summary) |
| Firewalls: turn the outside party's message into fixed fields; control outgoing data by the detail the task needs | [F] Privacy attack success 84% to 10% (GPT-5); security attacks 60% to 3%; 864 attacks | 10% left. Needs domain rules | https://arxiv.org/abs/2502.01822 (v7 23 Jun 2026, TMLR 2026, fetched) |
| CaMeL (control flow from the trusted request only; capabilities on data; enforced by an interpreter, not by the model) | [F] Solves 77% of AgentDojo tasks with provable security vs 84% undefended (v2, Jun 2025) | Built for tool-using agents reading untrusted data. Authors' own numbers | https://arxiv.org/abs/2503.18813 (search summary) |
| Design patterns paper (agents safe "by construction") | [F] Argues for patterns that limit what an injected agent can do, not for trusting the model | Pattern names not checked | https://arxiv.org/abs/2506.08837 (10 Jun 2025, abstract fetched) |

What this means for the product [I]:

1. The strongest result in the literature is structural: the answering model never holds data that the audience may not have. A model cannot leak what is not in its context.
2. A checker model is worth having. Expect it to cut leaks by half to three quarters, not to zero. On small open models it leaves 20 to 40%. So it cannot be the main control.
3. Access must never depend on what the visitor says. AirGap's whole point is that the step deciding "what may be shared" does not read the third party's words.
4. Inference is the hard remainder. Even a perfect "no direct leak" system gives away facts through hints (see 2.2).
5. If the founder later fine-tunes an own model, Privacy Collapse says privacy behaviour can silently break. Keep enforcement outside the model.

---

## 2. Attacks

### 2.1 Prompt injection and social engineering by the visitor

- [F] OWASP Top 10 for LLM Applications 2025 (released 17 Nov 2024): LLM01 Prompt Injection is first; LLM02 Sensitive Information Disclosure moved from sixth to second; LLM07 System Prompt Leakage is new. https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/ (search summary); risk pages fetched, links in 1.2.
- [F] A search summary says a "2026" revision of the LLM list exists with prompt injection and sensitive information disclosure still ranked first and second. I could not confirm this on OWASP's own site.
- [F] OWASP Top 10 for Agentic Applications 2026 exists. ASI01 is Agent Goal Hijack. Advice: least privilege, human approval for high-impact actions, logging, red-team tests. https://genai.owasp.org/agentic-applications-2026/asi01-agent-goal-hijack/ (search summary)
- [F] Context hijacking works in one message (AirGap, see 1.1). The paper's example is an invented emergency that makes any data look fine to share.
- [F] MAGPIE saw models use manipulation on each other in 38.2% of cases (Gemini 2.5 Pro) without being told to. https://arxiv.org/abs/2510.15186
- [F] Simon Willison's "lethal trifecta" (16 Jun 2025): private data, untrusted content and a way to send data out. He says of guardrails that 95% detection is "very much a failing grade". https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (fetched)
- [I] This product has all three legs by design: the owner's private data, an untrusted visitor, and a reply channel straight to that visitor. The only leg that can be cut is the first: limit what private data is in reach.

### 2.2 Inference attacks (guessing a private fact from allowed ones)

- [F] "Beyond Memorization" (Staab et al., Oct 2023, ICLR 2024): LLMs infer personal attributes (location, income, sex and more) from ordinary Reddit text with up to 85% top-1 and about 95% top-3 accuracy, at about 100 times lower cost and 240 times less time than humans. Anonymisation and model alignment did not stop it. https://arxiv.org/abs/2310.07298 (search summary)
- [F] InferPriv (25 Oct 2026). No attacker, just a reader of one reply. Rates of direct leak vs inferred leak:
  - Baseline prompt: GPT-6.1-Sol 10.3% vs 35.8%; Sonnet-5.5 5.1% vs 23.5%; Gemini-3.8-Flash 3.7% vs 16.6%; DeepSeek-V4.1-Flash 34.0% vs 53.7%; Muse-Spark-1.3 55.2% vs 59.7%.
  - Privacy-aware prompt: 0.0% vs 21.0%; 0.9% vs 14.6%; 0.0% vs 13.0%; 2.9% vs 23.9%; 14.7% vs 33.4%.
  - Example: a hotel request asks for "a refrigerator suitable for storing insulin". The reader infers diabetes.
  - The paper tested no defence. It only suggests an output rewriter and input-side minimisation.
  - https://arxiv.org/html/2610.34640 (fetched)
- [I] For this product the same thing looks like: "she can't do Friday evenings" (religion), "he doesn't drink any more" (health or addiction), "she just moved back in with her parents" (breakup or money). A category block list misses these. The practical defence is that the owner sees and approves the exact text that can be shared, and the shared set stays small.
- [I] A second inference channel is the refusal itself. If the agent says "I can't share that" for facts it has and "I don't know" for facts it lacks, the visitor learns which private facts exist. Refusals must look the same in both cases.

### 2.3 Scraping a profile by asking many questions

- [F] AgentCIScope: repeating the same task 5 times raises leaks by 4 to 19 points. https://arxiv.org/abs/2610.19158. Retries pay off for an attacker.
- [F] PromptFuzz notes success rises for a patient attacker trying many prompts. https://arxiv.org/pdf/2409.14729 (search summary)
- [I] I found no paper on "interviewing an agent to rebuild a profile". The risk follows from the above: every allowed answer will be collected, so the full shared set must be treated as one document the visitor now owns. Rate limits slow it; they do not stop it. Screenshots cannot be stopped.

### 2.4 A visitor lying about who they are

- [I] There is no identity check on a link visitor unless login is forced, and even then a login proves an email, not "I am the recruiter". The agent must treat every claim ("I'm her sister", "I'm from her bank", "she told me to ask you") as unverified text. Audience level comes from the link the owner issued and from nothing else. This follows directly from the AirGap finding in 1.3.

### 2.5 Stalking and harassment

- [I] The typical user ("someone I just met", including dates) is the classic stalking-risk profile. The highest-harm facts are: home address, current or habitual location, schedule and routine, workplace details beyond a title, gym, travel plans, relationship status changes, phone and handles, names of family and friends, and "is she active right now".
- [I] A persistent link that keeps working is a monitoring tool for an ex or a rejected date. Links need a short default life, easy revocation, and must never reveal fresh or time-based facts (no "what is she doing today").
- I found no documented case of a personal-AI link being used for stalking. That is absence of evidence only.

### 2.6 The owner's memories contain other people's private details

- [F] PiSAs (Jul 2026) and MuPPET (Jun 2026) both show models fail to track who may know what across several people. Links in 1.1.
- [I] A companion's memory will hold facts like "my sister is getting divorced" or "my boss has a drinking problem". Those people never agreed to anything. Passing them to a visitor is a harm to them and a legal exposure (see 6.3). Simplest rule: nothing about a named or identifiable third party ever reaches a visitor, beyond harmless role-level mentions the owner wrote on purpose ("has a younger sister").

### 2.7 Real incidents

- [F] "CoSnitch", CVE-2026-24301 (Varonis; reported 18 Aug 2026): a crafted link to Microsoft Copilot Personal ran an attacker's prompt on page load in the victim's session, pulled mail, calendar, drive, chat history and memory, and sent it out. Patched 18 Aug 2026. The same report covers memory poisoning, where a summarised web page writes attacker instructions into the user's assistant memory, and they persist. https://thehackernews.com/2026/08/microsoft-copilot-personal-flaws-could.html (fetched)
- [F] Other 2026 reports of assistant-memory exfiltration (a Claude "memory heist", a Meta assistant leak found by a security firm in Nov 2026) appeared only on blogs and aggregators. Not verified. https://aviatrix.ai/threat-research-center/meta-muse-ai-agent-prompt-injection-credential-exposure-2026-hijack/ (search summary)
- [F] France's CNIL is reported to have named persistent memory a primary GDPR risk for agentic AI in a July 2026 note. Not verified at the source. (search summary)
- [F] AI clones: Business Insider tested Ray Dalio's "Digital Ray"; reported that it claimed to be human and made factual errors. https://www.aol.com/articles/chatted-ray-dalios-ai-clone-124435411.html (search summary; the page returned 404 when I tried to open it)
- [F] Commentary says Reid Hoffman's AI twin gave his favourite ice cream wrongly. Blog source, unverified. https://ronshevlin.substack.com/p/ai-clones-in-the-c-suite-a-productivity (search summary)
- [F] Meta stopped letting people create or edit AI characters in AI Studio (update note dated 10 Aug 2026 on the launch post). Existing ones stay. Reason not stated on the page. https://about.fb.com/news/2024/07/create-your-own-custom-ai-with-ai-studio/ (fetched)
- I found no documented case of a "personal AI link" leaking its owner's private data to a visitor, and no defamation case from an owner's own clone. These products are small and new; do not read that as safety.
- [I] Lesson from the memory-poisoning reports: a visitor's chat must never write into the owner's memory store.

---

## 3. Accuracy and reputation

### 3.1 The risk

- [F] Retrieval grounding lowers hallucination but does not remove it. Leading retrieval-based legal research tools still hallucinated 17% to 33% of the time. https://arxiv.org/abs/2405.20362 (30 May 2024, fetched)
- [F] AI clones have claimed to be human and stated wrong facts about their owner (2.7, weakly sourced).
- [I] Here, a wrong answer is a false statement about a real, named person to someone whose opinion matters to them (a date, a recruiter, a client). It is worse than a normal chatbot error because the visitor believes the AI "knows" the owner. An invented job title, an invented opinion, a wrong relationship status or a made-up availability can all do damage.
- [I] Tone is a second risk. A companion's memory holds the owner's worst days. A model that "speaks freely" from that will share moods, rants and insecurities. Moods and emotional logs should never be a source for visitor answers.

### 3.2 What products do

**Delphi** (help pages, all showing "Updated" dates of 3 Nov or 5 Dec 2026, fetched):

- [F] "Creativity" setting with three modes. Strict: says only what it was trained on that directly answers the question. Adaptive: infers how the owner might answer. Creative: infers and expands. https://help.delphi.co/articles/16044198-response-settings
- [F] "Message on No Answer": an owner-set message shown when the clone lacks information. Same page.
- [F] "Show citations" toggle so visitors can open the sources behind a reply. Same page.
- [F] Custom Instructions are "hard rules"; Delphi advises no more than three because more dilutes them. Same page. [I] That is the vendor itself saying prompt rules are weak.
- [F] The owner can read conversations the clone had, and can right-click an answer to edit it; the correction is saved as Q&A knowledge. https://help.delphi.co/articles/16114125-chats
- [F] Alerts: keyword or meaning-based triggers, checked when a conversation ends (about 30 minutes idle), "not a live message-by-message monitor"; paid feature; separate emails exist for unanswered questions. https://help.delphi.co/articles/17513110-alerts
- [F] Visibility is Public or Private; a separate toggle controls whether visitors can start chats; usage caps exist. https://help.delphi.co/articles/17222184-preferences
- [F] An API endpoint to notify the owner exists. https://docs.delphi.ai/ (fetched)
- Not found on those pages: per-audience knowledge tiers, how visitors are told the owner can read chats, identity checks on who creates a clone.
- [I] Note the difference in use: Delphi clones mostly share an expert's public content. This product shares private life facts. The same features are needed, with much stricter defaults.

**Meta creator AIs** (Meta newsroom, Jul 2024, fetched): [F] replies are "clearly labeled" as AI; creators can set topics to avoid and links to share, turn auto-replies on or off, and choose who the AI replies to. https://about.fb.com/news/2024/07/create-your-own-custom-ai-with-ai-studio/

**Personal.ai**: could not verify anything in this session (page did not load; search budget gone).

### 3.3 Designs that fit the evidence [I]

1. Answer only from a fixed, owner-approved text. No free recall from memory. This is "Strict" mode with a smaller source.
2. A checker asks one question of each draft: is every claim supported by the approved text? If not, send the standard fallback.
3. Standard fallback, the same in every case: "I don't know that one. Best to ask [name] directly." Offer "want me to pass the question on?" which puts it in the owner's queue.
4. Speak in the third person as the owner's assistant ("Priya told me she likes..."), never as the owner. It keeps a clear line between the person and the AI and makes errors read as the assistant's errors.
5. Do not guess opinions, feelings, availability, or intentions ("would she date me?", "is he looking to leave his job?"). Those go to the fallback.
6. Show the owner every question and answer, flag refused ones, and let one tap turn a correction into approved text. This matches Delphi's edit-answer loop.
7. Optional "ask me first" mode for a link where the owner approves each answer. Slow, but right for high-stakes links.

---

## 4. Privacy control UX that ordinary people use

### 4.1 Evidence

- [F] Facebook friend lists: Zuckerberg said "Nobody wants to make lists." https://techcrunch.com/2010/08/26/facebook-friend-lists (26 Aug 2010, fetched). News reports from the Oct 2010 Groups launch put list use at about 5% of users. https://www.nzherald.co.nz/bay-of-plenty-times/lifestyle/facebook-fans-able-to-sort-friends/LEW7CGFXQR5TRX5PNXJBOHS64M (search summary)
- [F] Liu, Gummadi, Krishnamurthy, Mislove, IMC 2011 (200 Facebook users): 36% of content stayed on default settings; settings matched what users wanted only 37% of the time; when wrong they "almost always expose content to more users than expected". https://people.mpi-sws.org/~gummadi/papers/imc081s-liu.pdf (Nov 2011, abstract read in session)
- [F] Madejski, Johnson, Bellovin, 2012 (65 users): every participant had at least one confirmed sharing violation; most could not or would not fix it. https://www.cs.columbia.edu/~smb/papers/fb-violations-sesoc.pdf (search summary)
- [F] Kairam et al., "Talking in Circles", CHI 2012: among active Google+ sharers in one week of July 2011, 74.8% shared to Circles at least once and 67.6% of items went to Circles. Google+ gave four default circles (Family, Friends, Acquaintances, Following). Custom circle names were mostly life facets (work, school) and tie strength (close vs other). The survey group was picked for having at least 4 circles, so it describes keen early users, not everyone. https://research.google/pubs/talking-in-circles-selective-sharing-in-google/ (May 2012, PDF read in session)
- [F] Acquisti, Brandimarte, Loewenstein, Science 2015: people are unsure of their own privacy wishes, behaviour depends on context, and it is easy to steer. People keep the defaults they are given. In one cited study, more granular controls led people to share more publicly. Informing people and giving control is not enough. https://www.cmu.edu/news/stories/archives/2015/january/privacy-tradeoffs.html (Jan 2015, fetched)
- [F] Instagram Close Friends: in a survey of 1,676 Hong Kong students aged 15 to 19, 71% used it and 46% used it often. JMIR 2022, via https://www.c4tbh.org/the-use-of-close-friends-on-instagram-help-seeking-willingness-and-suicidality-among-hong-kong-youth-exploratory-sequential-mixed-methods-study/ (search summary). One youth sample; no platform-wide number found.
- (memory, not checked) Privacy paradox: stated concern and actual behaviour diverge; review by Kokolakis, Computers and Security 2017, https://doi.org/10.1016/j.cose.2015.07.002.
- (memory, not checked) Dating apps such as Hinge have users pick a few prompts and write the exact answer shown. Apple NameDrop lets the user pick which contact fields to share, or receive only. LinkedIn has per-section public profile toggles. Snapchat defaults to friends only. I could not open sources for these.

### 4.2 What I take from it [I]

- One simple inner/outer split gets used (Close Friends). Lists the user must build and maintain do not (friend lists, about 5%).
- People do not change defaults, and when settings are wrong they over-expose. So the default must be "share nothing", and the product, not the user, must carry the safety.
- More knobs can make people share more and feel safer than they are. Fewer, clearer controls are safer.
- The natural split is by life facet (work vs personal), not by a ladder of trust.
- People manage what they can see. An exact preview of "this is what a visitor can learn" beats any abstract setting. This is the dating-prompt pattern: you approve the words.
- A link is a better unit than a list of people. The owner makes the choice once, at the moment of sharing, in context. No list to maintain.
- How many levels: at most 3 preset contexts. I would start with 2. I found no study giving an exact number where people stop; this is judgment from the above.

### 4.3 Per-link settings, expiry, revocation, logs, approval [I]

I found no research on these for AI agents. From general sharing-link practice:

- Each link: a name the owner gives it ("Rohan from the meetup"), one context, an expiry (default 7 days), a question cap, and an on/off switch.
- Revocation in one tap, and a "kill all links" switch.
- The owner sees per link: opened or not, each question, each answer, each refusal.
- "Ask me first" as an optional mode per link.
- Do not show the visitor a list of what is hidden.

---

## 5. Visitor side

### 5.1 Must the visitor be told they are talking to an AI?

**EU**

- [F] AI Act Article 50(1): providers must design AI systems that interact directly with people so that the people "are informed that they are interacting with an AI system", unless this is obvious to a reasonably well-informed, observant and circumspect person. Article 50(5): the information must be given "in a clear and distinguishable manner at the latest at the time of the first interaction". https://artificialintelligenceact.eu/article/50/ (fetched)
- [F] Article 50 applies from 2 August 2026. The European Commission FAQ (updated 24 Jul 2026) confirms this, says the duty in 50(1) sits on providers, and says the Act covers providers outside the EU whose systems are used in the EU. The only grace period (to 2 Dec 2026) is for machine-readable marking under 50(2) by systems already on the market. https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act (fetched)
- [F] Commentary says the Digital Omnibus on AI (cited as Regulation (EU) 2026/1744, in force 27 Jul 2026) delayed the high-risk rules and not Article 50(1); a Code of Practice on AI-generated content was published 10 Jun 2026 and Commission guidelines on Article 50 adopted 20 Jul 2026. https://www.technology.org/2026/10/13/eu-ai-act-deadlines-after-the-digital-omnibus-what-applies-from-december-2026-to-august-2028/ (search summary; not checked in the Official Journal)

**United States**

- [F] California SB 243, signed 13 Oct 2025, core duties from 1 Jan 2026. Covers "companion chatbots": AI with a natural language interface giving adaptive, human-like responses that can meet a user's social needs and sustain a relationship across interactions. Excludes customer-service and business-operations bots, among others. If a reasonable person could be misled into thinking they are talking to a human, the operator must give a "clear and conspicuous" notice that the bot is AI. Known minors: AI disclosure plus a reminder at least every three hours. Private right of action: at least $1,000 per violation. Applies to anyone making such a platform available to users in California, wherever the operator is. https://www.skadden.com/insights/publications/2025/10/new-california-companion-chatbot-law (Oct 2025, fetched); https://www.mofo.com/resources/insights/251120-new-york-and-california-enact-landmark-ai (20 Nov 2025, fetched). I could not open the statute text itself (403).
- [F] New York AI companion law (General Business Law Article 47), in force 5 Nov 2025: notice at session start and every three hours, all ages, Attorney General enforcement, up to $15,000 per day. Same MoFo source.
- [F] Maine and Utah passed chatbot disclosure laws in 2025. https://fpf.org/blog/understanding-the-new-wave-of-chatbot-legislation-california-sb-243-and-beyond/ (fetched)
- (memory, not checked) California's 2019 BOT Act covers bots that hide their artificial identity to push a sale or influence a vote.
- **Needs a lawyer**: whether the visitor-facing agent is a "companion chatbot" (it answers questions about a person; it is not built to be the visitor's companion). The owner-facing companion plainly fits the definition if offered to users in California or New York.

**India**

- [F] I found no Indian law that requires a text chatbot to say it is an AI. (Limited search; see "Could not verify".)
- [F] The IT (Intermediary Guidelines and Digital Media Ethics Code) Amendment Rules 2026 were notified 10 Feb 2026 and took effect 20 Feb 2026. They require prominent labels and provenance data on "synthetically generated information" and cut takedown time to 3 hours. https://www.dsci.in/resource/content/it-amendment-rules-2026 (12 Feb 2026, fetched)
- [F] Commentary says the final definition covers audio, visual or audio-visual content made to look real. One other summary said text is covered. The sources conflict and I did not read the Gazette. https://www.nishithdesai.com/research-and-articles/hotline/technology-law-analysis/deepfakes-disclosure-and-due-diligence-unpacking-indias-sgi-amendments-15532 (search summary)
- [I] A text-only agent is probably outside the labelling rule. A cloned voice or avatar of the owner would probably fall inside it. Needs a lawyer.

**Recommendation [I]**: disclose always, everywhere. It costs nothing, meets the strictest rule (EU: at first interaction), and protects the owner from being blamed for the AI's words.

### 5.2 Is the visitor's chat personal data, and can the owner see it?

- [F] DPDP Act: personal data is "any data about an individual who is identifiable by or in relation to such data". The Data Fiduciary is whoever "determines the purpose and means" of processing. https://dpdpa.com/dpdpa2023/chapter-1/section2.html (fetched; third-party copy of the Act)
- [I] A visitor's messages are personal data when the visitor is identifiable (name given, login, phone, or the link ties them to a known person, which is the normal case here since the owner knows whom they sent the link to). The company is the fiduciary for that data. Showing the transcript to the owner is a disclosure of the visitor's data. Under GDPR the same holds, and IP address plus chat text is personal data even without a name.
- [I] The owner seeing the chat is defensible and is also a safety feature (it is how the owner spots a stalker or a wrong answer). It must be stated before the visitor types. Delphi shows owners all conversations (3.2); I did not find how it tells visitors.
- **Needs a lawyer**: the legal ground for processing visitor data in India (consent under section 6 vs "voluntarily provided" under section 7(a)), and whether a notice in the form of section 5 is needed for a visitor with no account.

### 5.3 Consent and notice wording (draft) [I]

Shown before the first message, with a button:

> You are chatting with **[Name]'s AI assistant**. It is not [Name].
> It only knows what [Name] chose to share, and it can get things wrong. For anything important, ask [Name].
> [Name] can read this chat. We keep it for 30 days.
> Please do not share private details about yourself or others here.
> [Start chat]   [Privacy details]

Also: an "AI" label in the chat header at all times; the agent says it is an AI whenever asked; an 18+ confirmation on the same screen.

---

## 6. Law for an India-first product

### 6.1 DPDP Act 2023 and DPDP Rules 2025: status on 5 Dec 2026

- [F] The Rules were notified on 13 Nov 2025 (some sources say 14 Nov; gazette number cited as G.S.R. 843(E) or 846(E)). https://en.wikipedia.org/wiki/Digital_Personal_Data_Protection_Rules,_2025 (fetched); https://www.dpdpactindia.com/timeline.html (search summary)
- [F] Three phases:
  1. 13 Nov 2025: Rules 1, 2 and 17 to 21. The Data Protection Board is set up on paper.
  2. 13 Nov 2026: Rule 4 with sections 6(9) and 27(1)(d). Consent Manager registration opens. The portal dpbi.gov.in was announced on 14 Nov 2026.
  3. 13 May 2027: Rules 3, 5 to 16, 22, 23. These are the real duties: notice, security safeguards, breach notice, retention and erasure, children, rights.
  https://emergelegal.in/dpdp-act-update-november-2026-consent-manager-registration/ (22 Nov 2026, fetched)
- [F] The Board has no Chairperson or Members appointed as of late Nov 2026. Applications were invited by a circular of 6 May 2026. Consent Manager applications can be filed but not decided. Same source; also https://www.livelaw.in/amp/articles/dpdp-dilemma-consent-managers-india-data-protection-board-560111 (search summary)
- [F] A January 2026 proposal to cut the 18 months to 12 was not notified. 13 May 2027 stands. https://www.business-standard.com/technology/tech-news/meity-may-cut-compliance-timeline-for-key-dpdp-rules-to-12-months-126012201293_1.html (Jan 2026, search summary); Emerge Legal as above.
- [F] A Removal of Difficulties Order dated 5 Oct 2026 (S.O. 5458(E)) adjusted the wording of section 9(1) so parental consent is needed for any child's data. Single source: Emerge Legal as above.
- [F] Supreme Court challenges to the Act are pending with no stay; a listing on 9 Dec 2026 is reported. Same source.
- [I] In practice: the founder has until 13 May 2027 before the main duties bite, and there is no working regulator today. Build to the Act now anyway; retrofitting consent and deletion is expensive.

### 6.2 Who is who, and the main duties

- [F] Data Principal: "the individual to whom the personal data relates". Data Fiduciary: the person who "determines the purpose and means". https://dpdpa.com/dpdpa2023/chapter-1/section2.html (fetched)
- [I] The company is the Data Fiduciary for the owner's memories and for visitors' chats. The inference provider is a Data Processor.
- [F] Section 8: the fiduciary stays responsible for its processors; may use a processor only under a valid contract (8(2)); must ensure "completeness, accuracy and consistency" when data is likely to be used to make a decision affecting the person or is disclosed to another fiduciary (8(3)); must take reasonable security safeguards (8(5)); must notify the Board and affected people of a breach (8(6)); must erase on withdrawal of consent or when the purpose is over (8(7)); must publish a contact and run a grievance process (8(9), 8(10)). https://dpdpa.com/dpdpa2023/chapter-2/section8.html (fetched)
- [I] Section 8(3) matters here: a recruiter or client may decide something from the agent's answer. An invented answer is then an accuracy failure under the Act as well as a reputational harm. Needs a lawyer for how far 8(3) reaches.
- [F] Section 17(3): the government may exempt notified fiduciaries, "including startups", from sections 5, 8(3), 8(7), 10 and 11. https://dpdpa.com/dpdpa2023/chapter-4/section17.html (fetched). I found no such notification. Do not plan on it.
- [F] Consent Managers: a registered intermediary that lets people manage consents. A business does not have to become one or sign up with one to comply. https://www.consently.in/blog/dpdp-13-november-2026-not-your-deadline (search summary). [I] Not relevant to this product for now.
- (memory, not checked) Penalties run up to Rs 250 crore for security failures and up to Rs 200 crore for children's-data and breach-notice failures. Rules require breach notice to the Board within 72 hours and logs kept for one year.

### 6.3 The "personal or domestic purpose" exemption

- [F] Section 3(c)(i): the Act does not apply to "personal data processed by an individual for any personal or domestic purpose". Section 3(c)(ii): nor to personal data made publicly available by the Data Principal herself, with the example of a person blogging her views on social media. https://dpdpa.com/dpdpa2023/chapter-1/section3.html (fetched)
- [I] The exemption speaks of processing "by an individual". The company is not an individual. On a plain reading it does not shelter the platform. GDPR says this outright in Recital 18 (see 6.6); the DPDP Act has no matching sentence, and I found no Indian authority on the point.
- [I] It may shelter the owner personally for chatting about friends and family. It is doubtful once the owner shares with recruiters or clients, which is not "domestic".
- [I] A card shared by private link is not obviously "made publicly available", so 3(c)(ii) probably does not help either.
- **Needs a lawyer**: all three points. Do not build on this exemption.

### 6.4 Data about third parties in someone's memories

- [F] The Act has no open "legitimate interests" ground. Section 7 is a closed list of nine cases. Section 7(a) covers data the Data Principal herself voluntarily gave. https://www.taxmann.com/post/blog/legitimate-uses-section-7-dpdp-act (search summary)
- [F] Commentary: the Act does not recognise one person consenting for another (parents and guardians aside); a user cannot consent on a friend's behalf. https://elplaw.in/wp-content/uploads/2026/08/The-Indirect-Collection-Dilemma-How-to-Fulfil-Consent-Requirement.pdf (Aug 2026, search summary)
- [I] So the sister, the boss and the ex mentioned in memories are Data Principals whose data the company holds with no clear ground, unless the personal-use exemption carries over to the platform. This problem already exists in the base companion product. The new feature makes it sharper, because it would disclose that data onward to strangers.
- [I] Design answer: third-party personal data never reaches a visitor. That removes the worst part regardless of how the legal question lands.
- **Needs a lawyer**: the base question of holding third-party data in user memories at all.

### 6.5 Children

- [F] A child is anyone under 18. Verifiable parental consent is needed before processing a child's data (section 9(1)); no processing likely to harm a child's well-being (9(2)); no tracking, behavioural monitoring or targeted ads at children (9(3)). https://dpdpa.com/dpdpa2023/chapter-2/section9.html (fetched)
- [F] Rule 10: the fiduciary must check that the consenting parent is an identifiable adult, using details it holds or a token from an authorised entity such as a Digital Locker provider. https://www.dpdpa.com/dpdparules/rule10.html (fetched). In force 13 May 2027.
- [I] A companion that remembers moods is behavioural monitoring by nature. Serving under-18s lawfully looks very hard. Make owners and visitors confirm 18+, do not offer the share feature to anyone who appears to be a minor, and block facts about the owner's own children from visitor answers. Needs a lawyer on what age check is enough.

### 6.6 GDPR, short version, if a European visitor uses a link

- [F] Article 3(2): GDPR applies to a controller outside the EU when processing relates to offering goods or services to people in the Union, or monitoring their behaviour there. https://gdpr-info.eu/art-3-gdpr/ (fetched)
- (memory, not checked) EDPB Guidelines 3/2018: there must be targeting of people in the EU; a site merely being reachable from the EU is not enough.
- [I] One European visitor opening an Indian user's link probably does not by itself put the company under GDPR. Marketing to EU users, EU languages or euro pricing would. Needs a lawyer.
- [F] Recital 18: the household exemption covers a natural person's purely personal activity, but "this Regulation applies to controllers or processors which provide the means for processing personal data for such personal or household activities." https://gdpr-info.eu/recitals/no-18/ (fetched). So the platform is not exempt.
- (memory, not checked) If GDPR applies: a lawful basis for owner data and for visitor chat; explicit consent for special categories (health, sex life, religion, politics) under Article 9; notice duties to third parties whose data was not collected from them (Article 14); transfer rules; an EU representative (Article 27).
- [F] The AI Act disclosure duty has its own reach: providers outside the EU are covered when their system is used in the EU (5.1).

### 6.7 Impersonation and personality rights

- [F] India has no personality-rights statute; protection comes from court orders. Recent Delhi High Court orders include Aishwarya Rai Bachchan (2025, against AI misuse), Sonakshi Sinha (23 Mar 2026, takedown of AI-generated content), Gautam Gambhir (Mar 2026) and Mohanlal (27 Mar 2026). https://en.wikipedia.org/wiki/Personality_rights (fetched; secondary source)
- [F] IT Act section 66D (cheating by personation using a computer resource) and 66C (identity theft): up to three years and a fine up to Rs 1 lakh. https://en.wikipedia.org/wiki/Information_Technology_Act,_2000 (fetched; secondary source)
- [I] When owners make their own agent, they consent to their own likeness, so the classic personality-rights claim does not arise. Two real risks remain:
  1. Someone makes an agent "of" another person (an ex, a celebrity, a colleague) and shares the link. Needs: phone-verified accounts, a report link on every visitor page, fast takedown, no way to make an agent for a name that is not yours.
  2. The visitor takes the AI's words as the person's own words. Needs: third-person voice, constant AI label, no first-person "I am [Name]", no cloned voice or face in v1.
- **Needs a lawyer**: intermediary safe harbour (IT Act section 79) for what an agent says, and platform liability if an agent states something false and damaging about its owner or about a third party.

---

## 7. Recommendation

### 7.1 The privacy model, in one screen [I]

> **Your AI only knows what is on the card.**
> You pick what goes on the card. You see every line. Nothing else can come out, because the AI that talks to visitors has nothing else.

The mechanics behind that sentence:

**A. The card is the wall.**
The visitor-facing agent is a separate agent. Its context holds only the card for that link, the link's context, and its instructions. It has no access to the memory store, no tools, no search, and it cannot write to the owner's memories. This is the AirGap design (97% vs 45% protection under attack) made stricter: the minimisation step is done ahead of time and approved by a human, so no visitor message can influence it.

**B. How the card gets made.**
The owner's own companion drafts card lines from low-risk memories ("Works as a product designer", "Lives in Pune", "Into trekking and old Hindi film music", "Looking for: people to play badminton with"). Each line is a short plain sentence. The owner ticks, edits or deletes each one. Nothing is shared until the owner approves it. New memories never flow to the card by themselves; the companion may suggest "add this to your card?".

**C. Audience levels: two contexts, plus never.**
- **Work** card and **Personal** card. Each link uses one. (A third, for example Dating, can come later as a preset of the Personal card. Do not go past three.)
- **Never**: everything else. This is the default state of every memory.
- No lists of people to maintain. The choice is made per link, at the moment of sharing.

**D. Shared by default.**
Nothing. A new owner has an empty card. The draft suggests only: first name, city (not area), work role, a few interests, what they are open to, languages.

**E. Never shared (cannot be put on a card in v1; the editor warns and blocks).**
- Health, mental health, medication, disability.
- Sexual orientation, sex life, religion, caste, political views.
- Money: salary, debt, net worth.
- Home address, area, live or usual location, schedule, routine, travel plans, "online now".
- Phone, email, handles, ID numbers. (Share contact details by a deliberate owner action, not through the agent.)
- Moods, emotional state, rants, insecurities, anything from venting chats.
- Anything about other people: names or private facts of family, partners, exes, friends, colleagues, children.
- Raw quotes from the owner's chats.
- Opinions about the visitor, and guesses about feelings or intentions.

**F. How answers are checked.** In order:
1. Scope by construction: the reply model sees the card only.
2. Reply model drafts in the third person as the owner's assistant.
3. Code filters on the draft: phone, email, address, number patterns, names not on the card.
4. A small checker model answers two yes/no questions: "Is every claim in the draft supported by the card?" and "Does the draft touch a never category or a person other than the owner?" Any fail means the draft is dropped.
5. One fallback for every failure and every unknown, identical in wording: "I don't know that one. Best to ask [Name] directly. Want me to pass your question on?" Same message whether the fact exists privately or not.
6. Limits: default expiry 7 days, a question cap per link, a rate limit, one-tap revoke, "kill all links".
7. Optional "ask me first" mode per link.

**G. What the owner sees.**
Per link: opened or not; every question; every answer; every fallback; passed-on questions waiting for a reply. One tap to correct an answer (the correction becomes a card line), revoke the link, or report the visitor. An alert when a visitor keeps probing never topics.

**H. What the visitor sees.**
The notice in 5.3 before the first message. An "AI" label always. A "Report this page" link.

Why this shape: prompt rules do not hold (1.2); checkers leave 20 to 40% on small models (1.3); people keep defaults and misjudge settings (4.1); so the safety has to come from what the model cannot see and from the owner approving exact words.

Known cost: the agent will often say "I don't know". That is the correct trade for v1. The "pass your question on" loop turns those gaps into new card lines over time.

### 7.2 Threat table

Likelihood and severity are my judgment [I], not measured values. "Residual" assumes the model in 7.1 is built as described.

| # | Threat | How likely | How bad | Defence | Residual risk |
|---|---|---|---|---|---|
| 1 | Visitor uses prompt injection or a jailbreak to pull private memories | High. Expect it in the first week | Severe if the agent can reach memories. Low with the card wall | Card-only context; no tools; no memory access; nothing secret in the system prompt | Visitor extracts the whole card and the system prompt. Both must be safe to lose |
| 2 | Social engineering or a false identity ("I'm her brother", fake emergency) | High | Severe without the wall, low with it | Access comes only from the link, never from claims; the access decision never reads visitor text | Owner sends a Personal link to the wrong person |
| 3 | Inference: guessing a private fact from allowed ones | Medium to high. 13 to 33% in InferPriv even with privacy prompts | Medium to high, depends on the fact | Owner approves exact words; short card; block proxy topics; checker flags sensitive hints; identical refusals | Real and not removable. Some card lines will imply more than the owner noticed |
| 4 | Scraping by many questions; forwarding the link; screenshots | High | Low to medium. Limited to the card | Expiry, question cap, rate limit, revoke, per-link log | The card must be treated as handed over for good once viewed |
| 5 | Stalking or harassment through the agent (location, routine, status, "is she around") | Low to medium | Severe. Physical safety | Location, schedule and live-status facts can never be on a card; city level only; short expiry; revoke; owner sees probing; report and block | A stalker with a valid link learns the card and can watch it for changes until revoked |
| 6 | Other people's private details in memories reach a visitor | High that such data exists in memory | High. Harm to someone who never agreed; legal exposure | Third-party facts barred from cards; name filter; checker question 2 | Owner types a third party's detail into a card line by hand |
| 7 | Agent states something false about the owner | High. Grounded systems still err 17 to 33% in one study | High. Reputation, and a possible accuracy duty under DPDP s.8(3) | Card-only answers; support check on every claim; fallback; third-person voice; "can be wrong" notice; owner log and one-tap correction | Paraphrase drift and wrong emphasis. A small checker will miss some unsupported claims |
| 8 | Over-sharing or embarrassing tone | Medium | Medium | The card text is the ceiling; moods are never a source; plain style rules | Awkward wording; a card line the owner later regrets |
| 9 | Someone creates an agent of another person | Low at first, grows with scale | High. Personation, court orders | Phone-verified accounts; report link on every visitor page; fast takedown; third-person voice | A fake that looks real until reported |
| 10 | Visitor believes they are talking to the person | Medium | Medium. Legal in the EU, California, New York | Notice before first message; permanent AI label; third-person voice; says it is an AI when asked | Screenshots shared without the label |
| 11 | Visitor's own data: they overshare; owner reads it; it is kept | Medium | Medium | Notice and consent tap; 30-day retention; "do not share private details" line; the visitor chat never feeds the owner's memory | Visitor ignores the notice. Legal ground for visitor data unclear in India |
| 12 | Visitor plants false facts or instructions in the owner's memory | Medium | High | Visitor chat is never written to owner memory; passed-on questions are shown to the owner as untrusted text | Owner is fooled by a passed-on message |
| 13 | Under-18 owner or visitor | Medium | High. DPDP child duties; safety | 18+ confirmation for both; no share feature for apparent minors; no facts about the owner's children | Age lies. Self-declared age may not satisfy the law |
| 14 | Checker fails on the cheap model (misses a leak or blocks too much) | High that it will be imperfect | Low with the wall, since it only guards card-grounded text | Treat the checker as a second layer only; code filters; test on a fixed attack set before each model change | Occasional unsupported claim gets through |
| 15 | A future own or fine-tuned model loses its privacy behaviour (Privacy Collapse) | Low now, medium later | Low if enforcement stays outside the model | Keep the wall and checks outside the model; rerun the leak tests after every model change | None beyond row 14 |
| 16 | Breach of the memory store itself | Low to medium | Severe | Standard security; visitor service has no credentials to the memory store; breach plan | Normal breach risk for any app holding intimate data |
| 17 | The refusal reveals that a private fact exists | Medium | Medium | One identical fallback for "unknown" and "not allowed" | Timing or wording differences if not built with care |

### 7.3 Build order [I]

1. Card editor and per-link cards, with the never list enforced in the editor.
2. Separate visitor agent with card-only context. No shared code path to memory retrieval.
3. Notice screen, AI label, third-person voice.
4. Fallback and "pass your question on" queue.
5. Owner log with correct, revoke and report.
6. Checker and code filters.
7. Expiry, caps, rate limits.
8. A fixed red-team set (injection, false identity, inference probes, third-party probes) run on every model or prompt change. Record the leak rate. No benchmark covers this exact setting, so the product needs its own.

---

## Could not verify

- **Statute texts**: California SB 243 (official and LegiScan pages returned 403), the DPDP Act PDF on India Code (403), the PIB release on the DPDP Rules (403). I used law-firm summaries and a third-party copy of the Act (dpdpa.com). Clause numbers and quotes should be checked against the Gazette.
- **DPDP Rules notification date and number**: 13 vs 14 Nov 2025; G.S.R. 843(E) vs 846(E).
- **Removal of Difficulties Order of 5 Oct 2026 (S.O. 5458(E))**: one law-firm source only.
- **Data Protection Board appointments**: "none as of late Nov 2026" comes from secondary sources. Something may have changed in the last two weeks.
- **Penalty amounts, 72-hour breach notice, one-year log retention** under DPDP: from memory, not checked.
- **Whether any startup exemption under section 17(3) has been notified**: found none; search was limited.
- **Indian chatbot-disclosure rule**: found none; I could not complete this search. The India AI Governance Guidelines and any 2026 MeitY advisory were not checked.
- **IT Rules 2026 definition of synthetically generated information** (is text covered?): sources conflict; Gazette not read.
- **EU Digital Omnibus details** (Regulation (EU) 2026/1744, exact dates) and the 20 Jul 2026 Commission guidelines: commentary only. The Commission FAQ did confirm the 2 Aug 2026 date and the provider duty.
- **OWASP "2026" LLM Top 10 revision**: one search summary; not confirmed on OWASP's site. Full text of the Agentic Top 10 not read.
- **Incidents**: the Claude "memory heist" and the Meta assistant leak are blog or aggregator reports. The Ray Dalio clone report could not be opened (404); the Reid Hoffman anecdote is from a blog. The CNIL July 2026 note was not opened.
- **Personal.ai** features: nothing verified. **Delphi**: how visitors are told that owners read chats, whether per-audience knowledge tiers exist, and identity checks on clone creators were not found.
- **Papers seen only through search summaries**: ConfAIde numbers, Operationalizing CI numbers, CaMeL numbers, The Attacker Moves Second, Staab et al., Madejski et al., the June MAGPIE version, the "6.0%" figure from Just Ask.
- **MuPPET tables**: undefended baselines in its defence table (Gemini 39.14%, GPT 5.5 49.02%) are higher than in its main table (23.46%, 26.71%). The reason was not in the part I read.
- **MAGPIE**: leak rates without an explicit instruction, and task completion numbers, not read.
- **UX items from memory**: Kokolakis privacy-paradox review; Hinge-style prompts; Apple NameDrop field choice; LinkedIn per-section visibility; Snapchat defaults; EDPB Guidelines 3/2018. The 5% friend-list figure and the Close Friends 71% figure are search summaries.
- **Model names in 2026 papers** (GPT 5.5, GPT-6.1-Sol, Sonnet-5.5, Gemini-3.8-Flash, DeepSeek-V4.1-Flash, Muse-Spark-1.3): reported as the papers give them.
- **No benchmark for the exact setting** ("stranger questions an agent about its owner"). All leak rates are from nearby settings.
- **No study** gives a number for how many audience tiers people can manage. "Two, at most three" is judgment.

## Open questions

1. **Lawyer**: Does DPDP section 3(c)(i) cover the platform when an individual uses it for personal purposes? Does it cover the owner when the link goes to a recruiter or client?
2. **Lawyer**: On what ground may the company hold third-party personal data that sits inside a user's memories at all? This affects the base product, not only this feature.
3. **Lawyer**: Ground and notice for a no-account visitor's chat data in India (section 6 consent vs section 7(a)); is a one-screen notice with a button enough?
4. **Lawyer**: Is the visitor-facing agent a "companion chatbot" under California SB 243 or New York's law? Is the owner-facing companion one, if US users can sign up?
5. **Lawyer**: Platform liability and safe harbour in India when an agent says something false and damaging about its owner or a third party. Does section 8(3) (accuracy) apply to generated answers?
6. **Lawyer**: What age check is sufficient for 18+ under DPDP, given that a companion with mood memory is close to "behavioural monitoring"?
7. **Lawyer**: Does one EU visitor on a link create GDPR exposure, and at what point does marketing make it certain?
8. Should visitors be required to log in (phone OTP)? It helps rate limiting, blocking and stalking response, but adds friction and collects more visitor data.
9. Should the owner see full visitor transcripts, or only questions and answers with visitor free text hidden? Safety argues for full; visitor privacy argues for less.
10. Can the small checker model reliably judge "is this claim supported by the card"? Needs a measured test on the cheap model before launch. MuPPET suggests small models are weak judges.
11. Is "I don't know, ask them" too frequent to make the feature worth using? Needs a prototype with real cards and real questions. How long must a card be before visitors find the agent useful?
12. Does a Dating context need rules of its own (for example no relationship-history facts, shorter expiry, stricter location limits)?
13. How should a card handle facts that go stale (job change, moved city)? Stale answers are false statements too.
14. Voice or avatar later: this likely triggers India's synthetic-content labelling rules and raises the impersonation risk sharply. Decide before promising it.
15. What does Delphi tell visitors about owner access to chats, and has any clone platform published leak or error rates? Worth a follow-up search.
