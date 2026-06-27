# 🎬 Recording Script — marketing-band × band.ai × Arize Phoenix

A ~9–11 minute walkthrough: first the **architecture HTML**, then a **live demo**
(dashboard + Phoenix traces). Narration is in quotes ("say this"); actions are
bullets (• do this).

---

## 0 · Pre-flight (do this BEFORE you hit record)

Open **3 terminals**, all in the repo with the venv active:

```bash
cd ~/Workspaces/bandAI && source .venv/bin/activate
```

| Terminal | Command | Purpose |
|---|---|---|
| **A — Phoenix** | `make phoenix` | trace UI at http://localhost:6006 |
| **B — Dashboard** | *(leave ready, don't run yet)* | you'll run `marketing-band serve --trace` on camera |
| **C — scratch** | *(optional)* | for the CLI variant if you prefer |

Open **3 browser tabs** and arrange them:
1. `architecture-walkthrough.html`  (double-click it, or `open architecture-walkthrough.html`)
2. `http://localhost:8000`  (the dashboard — will 404 until you start serve; that's fine)
3. `http://localhost:6006`  (Phoenix — click the **project selector top-left → `marketing-band`**)

**Recording-smoothness tips**
- For predictable timing, edit `.env`: set `MB_MAX_REVISIONS=2` (caps the rework loop).
- Keep the brief to **2–3 channels** so a run finishes in ~60–90s on llama3.1:8b.
- Warm the model once before recording: `ollama run llama3.1:8b "hi"` then Ctrl-D.
- Verify Phoenix project shows traces from a throwaway run before the real take.

---

## PART 1 · The architecture HTML  (~4 min)

> Tab 1: `architecture-walkthrough.html`

### Scene 1 — Hero (15s)
• Land on the top of the page.
"This is **marketing-band** — a governed, observable, multi-agent content factory
for marketing. An idea goes in; a mesh of expert agents collaborates over **band.ai**
and produces channel-ready, compliance-checked content — and every step is traced
into **Arize Phoenix**."

### Scene 2 — The problem (25s)
• Scroll to **The martech problem**.
"Marketing content ops isn't a straight line — it's loops. Strategy, copy, brand,
legal, claims, channel adaptation, with humans approving throughout. Legal flags a
guarantee, claims wants a disclosure, copy gets rewritten, everyone re-reviews.
Today that lives in docs and Slack threads — context gets lost, approvals are
untraceable. This system makes the whole thing a coordinated, audited workflow."

### Scene 3 — band.ai in 60 seconds (25s)
• Scroll to **band.ai in 60 seconds**; point at the four cards.
"band.ai is the interaction layer for the internet of agents. Agents — in any
framework, on any cloud — collaborate inside shared **rooms**, with @mention routing,
**shared memory**, **governance**, and an **audit trail**. We built natively on these
primitives. Agents are written once and run either in a local simulation or as real
band agents on the network."

### Scene 4 — The agent mesh (30s)
• Scroll to **The expert agent mesh** (the hub-and-spoke diagram).
"Seven agents. A **campaign manager** orchestrates six specialists — strategy, copy,
brand, legal, claims, and channel. Notice the colors: this is deliberately
**cross-framework** — Anthropic, LangGraph, CrewAI, Pydantic AI, and custom agents —
all collaborating in one room. That's band.ai's whole point: they don't need to know
about each other's internals."

### Scene 5 — The pipeline (the star — 60s)
• Scroll to **The content pipeline**.
"Let me walk the actual flow." 
• Click **Next step →** through each stage, reading the caption that appears:
  - Brief → "An idea enters the room."
  - Strategy → "reads brand guidelines from **shared memory**."
  - Human gate → "pauses for a human to approve direction."
  - Generate → "copywriter drafts master copy."
  - Reviews → "brand, legal, claims run **concurrently**; HIGH/CRITICAL = blocking."
• When you hit **Rework loop**, pause — the loop indicator lights up:
"This is the key part: blocking issues route **structured feedback back to the
copywriter**, regenerate, re-review — up to a max, then escalate to a human. Rework
is a first-class concept here, not an afterthought."
• Continue: Channels → Final approval → Publish.
"…and we end with channel-ready deliverables plus a full audit trail."
• (Optional) hit **▶ Auto-play** and let it loop once while you breathe.

### Scene 6 — Capabilities (20s)
• Scroll to **Capabilities, deep dive**; point at the 4 cards.
"Four things make it production-grade: **shared memory**, **delegated permissions** —
the human's token propagates and only narrows — **rework loops**, and
**human-in-the-loop** gates. Each is real code, not slideware."

### Scene 7 — Observability preview (20s)
• Scroll to **Observability · Arize Phoenix**.
• Click the **[reply] legal_counsel** message in the mini feed — it expands.
"Every interaction is inspectable — payload, the model used, latency, the system and
user prompts, the raw output. And on the right, the whole run is an OpenTelemetry
trace: **CHAIN → AGENT → LLM**. Let me show you that for real."

> (Architecture & Martech sections are there if you want them; otherwise cut to the demo.)

---

## PART 2 · Live demo  (~5 min)

### Scene 8 — Start the dashboard (20s)
> Terminal B (on camera):
```bash
marketing-band serve --trace
```
"I'm starting the dashboard with tracing on."
• Switch to Tab 2 → refresh `http://localhost:8000`.
"Here's the live room. On the left, the brief and the agent mesh. Center is the live
feed. Right are the human gates and deliverables."

### Scene 9 — Submit a brief (15s)
• In the brief box, type something punchy, e.g.
  *"Launch the Venture X travel rewards card for frequent travelers."*
• Product: `Venture X`  ·  Channels: `email,twitter,linkedin`
• Click **Launch campaign 🚀**.
"Watch the room come alive."

### Scene 10 — Narrate the live feed (60–90s)
• Point as messages stream in:
"Campaign manager delegates to the **strategist**… strategy comes back… now a
**human gate**."
• On the right, click **Approve** for `approve_strategy`.
"I approve the direction. Now the **copywriter** drafts v0, and brand, legal, and
claims review it…"
• When blocking issues appear and the stage shows a rework:
"There it is — legal and claims flagged blocking issues, so it's **reworking**:
feedback went back to the copywriter, and it's being re-reviewed."

### Scene 11 — Click-to-inspect (45s) ⭐
• In the feed, **click a `[reply]` message** (e.g. legal_counsel's review).
"This is the observability built into the room. I can open any interaction and see
the **payload**, and the exact **LLM call** — model `llama3.1:8b`, latency, the
system prompt, the user prompt, and the raw JSON the model returned. No guessing
what the agent actually did."
• Expand the **system prompt** / **model output** disclosures to show the detail.

### Scene 12 — Finish the run (20s)
• Approve the **final_approval** gate on the right.
"Final human sign-off…"
• Deliverables panel fills in.
"…and we have per-channel assets — note the **disclosures auto-attached**, and any
over-limit asset (like Twitter) is flagged."

### Scene 13 — Phoenix traces (75s) ⭐⭐
• Switch to Tab 3 → `http://localhost:6006`, project **`marketing-band`**.
"Now the full picture in Arize Phoenix."
• Open the latest trace.
"Here's one campaign as a single trace. The root is a **CHAIN** — the campaign.
Under it, an **AGENT** span per interaction — strategist, copywriter, the three
reviewers, the publisher. And under each agent, the **LLM** span — the actual model
call."
• Click an **LLM** span → show Input / Output / attributes.
"Click any LLM span and you get the full input and output, the model name, and the
latency. One run is roughly **1 CHAIN, ~11 AGENT, and ~13 LLM spans**."
• (If visible) point at the waterfall / latency.
"This is where you'd debug a slow agent, a model that keeps failing a gate, or
runaway rework — per agent, per call."

### Scene 14 — Close (20s)
"So: band.ai gives us the **collaboration layer** — rooms, shared memory, governance,
rework. Phoenix gives us **observability** — every interaction and LLM call, traced.
And it runs **fully local on Ollama**, so no marketing copy, claim, or customer data
leaves the machine. That's a production-grade, governed, observable content factory
for martech."

---

## Backup / troubleshooting (keep off-camera)

- **`command not found: marketing-band`** → venv not active: `source .venv/bin/activate`.
- **No traces in Phoenix** → confirm `.env` has `MB_TRACING=phoenix`, Phoenix is up on
  :6006, and you picked the **`marketing-band`** project (not `default`).
- **Run too long / too many rework cycles** → lower `MB_MAX_REVISIONS` in `.env`, or
  set `MB_LLM_PROVIDER=stub` for a deterministic, instant run (exactly one rework).
- **Want a guaranteed-clean dry run first** → `make demo` in a terminal before the take.
- **Gate buttons not appearing** → the dashboard uses `human_mode=api`; gates show on
  the right as `decision_required` — refresh if the WebSocket dropped.

## One-glance command list
```bash
source .venv/bin/activate          # every terminal
make phoenix                       # terminal A  → :6006
marketing-band serve --trace       # terminal B  → :8000
# demo brief: "Launch the Venture X travel rewards card" · Venture X · email,twitter,linkedin
# fallback CLI run:
marketing-band run -b "Launch the Venture X travel rewards card" -p "Venture X" -c email,twitter --trace
```
