# Les Causeurs — Roadmap

How the first version gets built, phase by phase. What the product does is in `docs/superpowers/specs/2026-12-04-les-causeurs-design.md`; how it is built, in `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`. Features beyond the first version are listed in the design, under *Roadmap*.

## Now

- **Done:** the design and the architecture; the repository set up (tooling, the check, the container, CLAUDE.md); phase 1, built by the builder, reviewed, its demo run by the owner, and merged (2026-12-06).
- **Next:** the plan for phase 2, slimmer than phase 1's (exact tests, names and interfaces; code only for the subtle parts). Meanwhile, the design track.

## How a phase runs

1. The reviewer writes the phase's plan in `docs/superpowers/plans/`: test-first tasks, exact names and texts, no gaps. Open questions the phase depends on are settled with the owner first.
2. The builder implements it on the phase's own branch, one commit per task, keeping the progress log.
3. The reviewer reviews the branch; anything the browser shows gets a browser check by the reviewer or the owner.
4. The owner checks on the host what needs the host (the container, real models, real tokens), merges, and notes how the builder did.

Each phase ends with the app working and the check green. Nothing is half-built across a phase boundary.

## The first version

### Phase 1 — The engine core (no UI) — done

The salon's heart, proven by simulation.

- Settings from the environment; the data folder; the SQLite database with Peewee (WAL).
- Data models: agents (basics, traits, knowledge text, positions, tech), salons (topic, mode, state), invitations (with snooze), messages with sequence numbers, reactions, room events, token counters.
- The name generator (built-in lists of neutral first and last names).
- The injected clock and random source.
- The model client: the interface, the OpenAI-compatible implementation with our retry rule, and the fake.
- The structured reply: schema, validation, one repair attempt; action handlers for speaking, quoting, reacting and raising a hand.
- The prompt builder, in the fixed order, pinned by a test.
- The Director with rules only: modes, waiting, the penalty for having just spoken, hands, @-mentions. Every number that shapes it lives in one settings object (`DirectorSettings`), ready to become global settings.
- The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish to the in-process hub.
- Token caps per agent and per room; the Spent state; reaching the room cap pauses the salon (the Rapporteur's graceful wind-down comes in phase 5).
- Simulation tests for the invariants (architecture decision 13).
- **A simulate command:** `./causeurs.sh simulate` runs a salon against a stand-in model with any Director settings and prints how the floor was shared (bursts, longest silence, busiest to quietest). Tuning costs no tokens.
- **A terminal demo:** `./causeurs.sh demo` runs a small salon against the real endpoint and prints the conversation, under a hard token cap. The owner runs it: the first time the agents really talk.

**Done when:** the check is green, the simulations pass, and the owner has watched the demo conversation.

### Phase 2 — Listening and engagement

Agents that live in parallel and a Director that judges.

- Each agent as its own loop with honest states: listening, composing, hand up, sharpening ears, dozing, snoozed, spent.
- Listen calls on the global listening model, with the slim prompt; reactions, hands and notes from listen replies; speaking calls before listening calls under the ceiling.
- Engagement from the listen replies (relevance 0–10 and challenged; architecture decision 9), weighed by rules and new Director settings; dozing, and waking by rules (named, quoted, or words from the agent's role, expertise or positions). No decision model.
- The two decision-model names (`CAUSEURS_DECISION_BASE_URL`, `CAUSEURS_DECISION_API_KEY`) leave `.env.example`, `causeurs.sh`, the README and their tests, until a decision model returns.
- Bursts, interjections and outbursts, per mode.
- Global settings stored in the database: the models with fixed jobs, the ceiling, default caps, and the Director's settings (phase 1's `DirectorSettings`, plus the new ones for engagement and dozing), with limits checked on save.
- Pause and resume; on startup, a running salon comes back paused.
- A budget error from the gateway or provider pauses the salon at once, with one toast, and stops its calls; a rate limit stays an ordinary failed call (architecture decision 6).
- From the phase 1 demo (2026-12-06):
  - Reactions were all 👍: the prompt invites emoji that fit the reaction and the agent's temperament.
  - An agent reacted to its own message: reactions to one's own messages are dropped, with a test.
  - A model call came back empty: log the response's stop reason (`finish_reason`), to tell a reply cut off by hidden reasoning from a real failure.
  - Messages ran long, each ending in several questions: tune the verbosity texts and the length limit for shorter, conversational turns.
  - Nearly every message @-mentioned everyone, so the mention bonus decided most turns: revisit `mention_bonus` with `simulate` once listening is in.

**Done when:** simulations cover engagement, dozing and waking, call priority under the ceiling, and a budget error pausing the salon; the owner has run a demo with listening.

### Design track — in parallel with phases 1 and 2

- The design profile in Claude Design, as a Design System: starting from the owner's existing profile, with more colour and movement.
- Sketches on Design canvases, phone and desktop side by side: the landing page, the salon overview, the agent builder, settings, the room (Side bar, typing line, Whiteboard sliding in), toasts.
- Reviewed together, approved by the owner. Then into the repo: the tokens (`tokens.json`, `tokens.css`), the style guide, the chosen Lucide icons, the contrast checker and its tests.

**Done when:** the owner has approved the profile and the sketches, and they are in the repo.

### Phase 3 — The web shell

Everything before the room. Needs the design track.

- The landing page and the password gate; the session.
- The salon overview with tiles; creating a salon (topic, cast, mode).
- The agent builder: four sections, sliders, greyed-out capabilities, action switches, the model dropdown from `/v1/models` (chat models only).
- Global settings and the Rapporteur's configuration.
- A Director section in global settings: each value with its limits, its default, a one-line explanation, and a reset to defaults.
- Toasts (architecture decision 4).
- The container verified on the host.

### Phase 4 — The live room

- The SSE stream to the browser: named fragments, replay by `Last-Event-ID`, a full refresh without it.
- Messages: quotes, emoji-only messages shown larger, reactions.
- The Side bar: states with their icons and colours, token counters (listening and speaking apart); the offcanvas on a phone.
- The typing line and its animation.
- The Chair's moves: post, react, @-mention, set the topic, choose the mode, call on someone; leave, pause, close; the one-running-salon rule.

### Phase 5 — The Rapporteur, memory and endings

- The running summary, and its place in prompts.
- The silence rule: asking, suggesting to conclude, the Chair confirming; an unattended salon falling silent.
- Graceful wind-down as the room cap nears.
- Memory and knowledge notes: written mid-discussion and at the end; memory in the agent's configuration, split and editable.
- The ending procedure; save or discard; reopening to read or to resume, leaning on the summary and memory.

### Phase 6 — Files and drawing

- Agent documents: upload, extraction with markitdown, images to the model, the size budget, re-reading on request.
- The Workspace: shared files, agents writing to it, the Rapporteur's report.
- The drawing vocabulary and its SVG renderer.
- The Whiteboard: boards, edit operations, versions, authorship, sliding in and out; export on save.
- Avatars: drawn by the agent, the default one.

### Phase 7 — The auto-mode Chair and polish

- The auto-mode Chair, once its behaviour and its relation to the Director are settled.
- Greetings on entry, agents with the same name, the landing page's animation.
- Performance on the Raspberry Pi with a full salon.

### Later — A decision model as judge

- When a decision model is available on acceptable terms (for a gateway: the host pinned and zero data retention), it joins as a judge behind the `Director` interface: engagement for every agent, dozing ones included, with the rules as fallback (architecture decision 9). Its name and the cap on its input become settings; the decision-model names return to `.env.example`.

## To settle before the phase that needs it

| Question | Before |
|---|---|
| Architecture principles: a short list of the rules every phase builds by, next to the architecture's decisions | Phase 2's plan |
| More personality traits than the five? | Phase 3 (the builder's sliders) |
| An unattended salon that falls silent: who confirms the close? | Phase 5 |
| The auto-mode Chair: its parameters, and how it works with the Director | Phase 7 |
| The gateway key and the models offered (the owner's gateway setup) | Phase 1's demo |

## Prior art to study

Related projects, to look at for ideas — not code — before the phase they could inform. Check licences before borrowing anything concrete.

| Project | What to look at | Before |
|---|---|---|
| SillyTavern, group chats | Turn-taking: talkativeness, mentions, its "natural order" | Phase 2 |
| AutoGen, group chat | Speaker selection strategies | Phase 2 |
| Generative Agents (Stanford) and AI Town | Memory, reflection and how memories are chosen for a prompt | Phase 5 |
| Multi-model group chats (Council, llm-group-chat, Hivemind) | How watching agents talk is presented | Phase 4 |
