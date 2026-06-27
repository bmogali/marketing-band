# marketing-band

A **production-grade, multi-agent marketing content pipeline** built on
[band.ai](https://band.ai) — the interaction layer for the *internet of agents*.

You give the system an **idea / intent / brief**. A mesh of expert agents then
collaborates over a shared **band room** to produce channel-ready content:

```
brief → strategy → [human gate] → ┌─────────── REWORK LOOP ───────────┐
                                  │ generate → brand ▸ legal ▸ claims │ → channel adaptation
                                  └───────────── (concurrent) ────────┘        │
                                                                         [human gate] → publish
```

It is designed around the three band.ai capabilities you asked for:

| Capability | How it shows up here |
|---|---|
| **Shared memory** | Brand guidelines, compliance rules and a claims/disclosure library live in a cross-agent [`SharedMemory`](src/marketing_band/band/memory.py); reviewers read them, agents write outcomes & audit. Maps to band's `band_store_memory` / `band_list_memories`. |
| **Governance / permissions** | A capability model with **delegated authority** ([`governance.py`](src/marketing_band/band/governance.py)): the human's token propagates human → orchestrator → reviewer and only ever narrows. Every privileged action is capability-checked and written to an **audit trail**. |
| **Human + agents engaging** | Human-in-the-loop **gates** (`approve_strategy`, `final_approval`, `rework_exhausted`) resolve via terminal, the dashboard, or auto mode. Humans and agents share the same room. |
| **Rework loops** | Marketing is iterative. Blocking review issues route structured feedback back to the copywriter, re-running the gates up to `MB_MAX_REVISIONS`, then escalating to a human. |

## The expert agent mesh

| Agent | Role | band adapter (cloud) | Responsibility |
|---|---|---|---|
| `@strategist` | strategist | Anthropic | Brief → audience, positioning, messaging, metrics |
| `@copywriter` | copywriter | LangGraph | Master copy; revises against feedback |
| `@brand_guardian` | brand_reviewer | custom | Voice, tone, vocabulary, brand rules |
| `@legal_counsel` | legal_reviewer | Anthropic | Advertising law, IP, privacy, regulated domains |
| `@claims_auditor` | claims_reviewer | Pydantic AI | Claim substantiation & required disclosures |
| `@channel_publisher` | publisher | CrewAI | Per-channel adaptation + publishing |
| `@campaign_manager` | orchestrator | custom | Drives the workflow, gates, rework |

The mix of adapter families is deliberate: it demonstrates band.ai's
**cross-framework mesh** — Anthropic, LangGraph, CrewAI and custom agents
collaborating in one room.

## LLM provider

Set `MB_LLM_PROVIDER` (default **`ollama`**):

| Provider | When to use | Setup |
|---|---|---|
| `ollama` *(default)* | Local, private, free models | `ollama serve` + `ollama pull llama3.1:8b` |
| `anthropic` | Highest quality (Claude) | set `ANTHROPIC_API_KEY` |
| `stub` | Tests / CI / offline demos | nothing |

Every provider **falls back to the deterministic `StubLLM`** if it is
unavailable (Ollama not running, no API key), so runs never hard-fail.

## Quickstart

```bash
make install            # creates .venv and installs the package
make test               # 25 tests, all offline (stub provider)

# Local models via Ollama (the default provider):
ollama pull llama3.1:8b
make demo               # full campaign through llama3.1:8b
```

`make demo` runs the entire pipeline — strategy, generation, the brand/legal/
claims gates, the **rework loop** (blocking issues route feedback back to the
copywriter; if still blocked after `MB_MAX_REVISIONS` it escalates to a human),
channel adaptation, and publishing — writing artifacts to `output/<campaign_id>/`
(`campaign.json`, `audit.json`, `memory.json`, `deliverables.md`).

> Note: small local models don't always honour hard channel limits; the channel
> agent flags any over-limit asset (e.g. Twitter > 280 chars) in the output.

### Using Claude instead

```bash
cp .env.example .env
# set MB_LLM_PROVIDER=anthropic and ANTHROPIC_API_KEY=sk-ant-...
make demo
```

### Web dashboard

```bash
MB_HUMAN_MODE=api make serve     # http://127.0.0.1:8000
```

Submit a brief and watch the room feed live (WebSocket), see the stage tracker
advance, and **approve/reject human gates** from the UI.

## CLI

```bash
marketing-band agents                              # list the mesh
marketing-band run -b "<brief>" -p Product -c email,twitter,linkedin
marketing-band run -b "<brief>" --interactive      # answer gates in the terminal
marketing-band serve                               # dashboard + API
```

## Running the agents on the real band.ai network (cloud mode)

In cloud mode each expert is registered as a **real `band.Agent`** (a
`SimpleAdapter` wrapper, see [`band_adapters.py`](src/marketing_band/band/band_adapters.py))
and launched with `Agent.create(...).run()`, so it's discoverable and governed
on the band network. The campaign room, messages and shared memory are mirrored
to band; the deterministic gated orchestration drives the same expert logic.

```bash
make install-cloud                                 # adds the band SDK
cp agent_config.example.yaml agent_config.yaml     # register agents in app.band.ai,
                                                   # paste each agent_id / api_key
python scripts/register_band_agents.py --check     # validate the config
BAND_MODE=cloud marketing-band run -b "<brief>"
```

> Cloud mode degrades gracefully: if the SDK or credentials are missing it logs
> a warning and continues with local dispatch, so the pipeline never hard-fails.

## Observability

**Inspect any interaction in the dashboard.** Every message in the live room
feed is clickable — it expands to show the request/reply **payload** and, for
agent replies, the exact **LLM calls**: model, latency, system prompt, user
prompt, and raw model output. The same records are persisted to
`output/<campaign_id>/interactions.json` and served at
`GET /api/campaigns/{id}/interactions`.

**Distributed tracing → Arize Phoenix.** Set `MB_TRACING=phoenix` to export
OpenTelemetry spans (OpenInference conventions) with the full hierarchy
**CHAIN (campaign) → AGENT (each interaction) → LLM (each call)**, including
inputs, outputs, and model names.

```bash
make install-phoenix          # adds phoenix + otel deps
make phoenix                  # start Phoenix UI at http://localhost:6006
make trace-demo               # run a campaign with tracing on
# or: marketing-band run -b "<brief>" --trace
```

Tracing is fully optional and a no-op unless enabled, so the app runs with
nothing installed. (Verified end-to-end: a single run emits 1 CHAIN + ~11 AGENT
+ ~13 LLM spans into Phoenix.)

## Architecture

```
src/marketing_band/
  config.py            settings (.env): mode, models, gates, revisions
  models.py            typed domain models (Brief, Draft, ReviewVerdict, …)
  llm/                 LLMClient: Ollama (default) + Anthropic + stub + factory
  band/                THE band.ai interaction layer
    runtime.py         rooms, @mention routing, request/reply, events
    governance.py      roles, capabilities, delegated authority, audit
    memory.py          shared cross-agent memory + knowledge seeding
    cloud.py           run experts as real band agents (+ graceful fallback)
    band_adapters.py   SimpleAdapter bridge to the band SDK
  agents/              the expert mesh (strategy, copy, brand, legal, claims, channel)
  orchestrator.py      the campaign workflow: gates + rework loop + publish
  observability.py     per-interaction LLM capture + Phoenix/OTel tracing
  human.py             human-in-the-loop gates (auto | interactive | api)
  channels.py          per-channel limits & assembly
  knowledge/           brand_guidelines / compliance_rules / claims_library
  cli.py  api.py  web/ CLI, FastAPI, dashboard
```

### Why two backends?

Expert agents are written **once** against a `BandRuntime` interface. `local`
is a faithful in-process simulation of band.ai (so you can run, test and demo
with zero setup); `cloud` runs the same agents on the real band network. Code
doesn't change between them — only `BAND_MODE`.

## How band.ai concepts map

| band.ai | Here |
|---|---|
| Agent / `SimpleAdapter.on_message` | `ExpertAgent.act(ctx)` + `band_adapters.ExpertBandAdapter` |
| Chat room + `@mention` routing | `BandRuntime.request(...)` / `Room` |
| `band_send_message` | reply messages posted to the room |
| `band_store_memory` / memories | `SharedMemory` + `ctx.remember(...)` |
| Participants & discovery | `Participant`, room membership |
| Permission propagation | `Principal.delegate(...)` (authority ∩ role) |
| Real-time events (WebSocket) | `Event` stream → dashboard WebSocket |

## Tests

```bash
make test
```

Covers governance/permission propagation, shared memory, channel limits, the
JSON/LLM layer, and a full end-to-end run including the rework loop and the
human-override escalation path — all offline.
