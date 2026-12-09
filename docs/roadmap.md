# Les Causeurs — Roadmap

How the first version gets built, phase by phase. What the product does is in `docs/superpowers/specs/2026-12-04-les-causeurs-design.md`; how it is built, in `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`. Features beyond the first version are listed in the design, under *Roadmap*.

## Now

- **Done:** the design and the architecture; the repository set up (tooling, the check, the container, CLAUDE.md); phase 1, built by the builder, reviewed, its demo run by the owner, and merged (2026-12-06).
- **Done (2026-12-06):** the architecture principles; the prior art for phase 2; the owner's additions to the design (agents that evolve, with a change log, reset and duplicate; each agent's own stream; the salon dashboard with an opinion map and the Salon stream; Conversation topic and goal; archive and delete; the Babylon and Montaigne modes; conversation arcs).
- **Done (2026-12-09):** the conversation dynamics spec (`docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md`), written with the owner, reviewed and approved; its changes applied to the design, the architecture and this roadmap (*salon* for *room* in the docs; architecture principle 5; one model per agent; the guard model; modes as global presets; every salon capped).
- **Next, in order:** (1) the architecture session on modules and concerns, including which of the dynamics spec lands in phase 2; (2) the plan for phase 2, slimmer than phase 1's (exact tests, names and interfaces; code only for the subtle parts). Meanwhile, the design track.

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
- Data models: agents (basics, traits, knowledge text, positions, tech), salons (topic, mode, state), invitations (with snooze), messages with sequence numbers, reactions, salon events, token counters.
- The name generator (built-in lists of neutral first and last names).
- The injected clock and random source.
- The model client: the interface, the OpenAI-compatible implementation with our retry rule, and the fake.
- The structured reply: schema, validation, one repair attempt; action handlers for speaking, quoting, reacting and raising a hand.
- The prompt builder, in the fixed order, pinned by a test.
- The Director with rules only: modes, waiting, the penalty for having just spoken, hands, @-mentions. Every number that shapes it lives in one settings object (`DirectorSettings`), ready to become global settings.
- The beat loop for one salon: pick, compose in parallel under the ceiling, store, publish to the in-process hub.
- Token caps per agent and per salon; the Spent state; reaching the salon cap pauses the salon (the Rapporteur's graceful wind-down comes in phase 5).
- Simulation tests for the invariants (architecture decision 13).
- **A simulate command:** `./causeurs.sh simulate` runs a salon against a stand-in model with any Director settings and prints how the floor was shared (bursts, longest silence, busiest to quietest). Tuning costs no tokens.
- **A terminal demo:** `./causeurs.sh demo` runs a small salon against the real endpoint and prints the conversation, under a hard token cap. The owner runs it: the first time the agents really talk.

**Done when:** the check is green, the simulations pass, and the owner has watched the demo conversation.

### Phase 2 — Listening and engagement

Agents that live in parallel and a Director that judges.

*Its exact scope follows the conversation dynamics spec and the architecture session: what of the spec lands here (the spec suggests one split, under* Left to the architecture session and the plans*), and where the agents' own streams live, is decided there.*

- Each agent as its own loop, one call at a time (new messages pile up and are heard together; speaking before listening), with honest states: listening, composing, hand up, sharpening ears, dozing, snoozed, spent. The next pick waits until the listeners have heard the last messages.
- Listen calls on the agent's own model, at its lowest reasoning effort and `listen_max_tokens`, with the slim prompt; reactions, hands and notes from listen replies; speaking calls before listening calls under the ceiling.
- The listeners' six reports (relevance, challenged, stance, thread, moved, tone), one set per message heard, stored (the dynamics spec, *What the listeners report*).
- Engagement from the listen replies (relevance 0–10 and challenged; architecture decision 9), weighed by rules and new Director settings; dozing, and waking by rules (named, quoted, or words shared with the agent's role, positions, motivation or assumptions). No decision model.
- The agent's new fields, motivation and assumptions; the salon's Conversation topic and Conversation goal, both optional (no topic: the agents talk freely).
- From the prior art: only the last beat's messages count as @-mentions, and a message that names several agents splits `mention_bonus` between them.
- The two decision-model names (`CAUSEURS_DECISION_BASE_URL`, `CAUSEURS_DECISION_API_KEY`) leave `.env.example`, `causeurs.sh`, the README and their tests, until a decision model returns.
- *Room* renamed *salon* in the code (`room.py`, `Room`, `RoomView`, `RoomEvent`, `RoomUpdate`, `ROOM_TOKEN_CAP`, and "in the room" in the prompts).
- Bursts, interjections and outbursts, per mode. An outburst is a short speaking call on the agent's own model, granted by rules from its listen reply.
- Global settings stored in the database: the models with fixed jobs, the ceiling, default caps, and the Director's settings (phase 1's `DirectorSettings`, plus the new ones for engagement and dozing), with limits checked on save.
- Pause and resume; on startup, a running salon comes back paused.
- A budget error from the gateway or provider pauses the salon at once, with one toast, and stops its calls; a rate limit stays an ordinary failed call (architecture decision 6). Until the gateway's exact text is known: HTTP 402, or an error whose text contains "budget" or "credit", ignoring case. The engine checks its stop reasons (paused, budget error, salon cap) before every call, not only at the start of a beat.
- Pausing stops new calls; calls in flight finish, are counted and land. Global settings live in a table, with a list of each setting's limits, default and one-line explanation for phase 3's settings screen.
- From the phase 1 demo (2026-12-06):
  - Reactions were all 👍: the prompt invites emoji that fit the reaction and the agent's temperament.
  - An agent reacted to its own message: reactions to one's own messages are dropped, with a test.
  - A model call came back empty: log the response's stop reason (`finish_reason`), to tell a reply cut off by hidden reasoning from a real failure.
  - Messages ran long, each ending in several questions: tune the verbosity texts and the length limit for shorter, conversational turns.
  - Nearly every message @-mentioned everyone, so the mention bonus decided most turns: revisit `mention_bonus` with `simulate` once listening is in.

**Done when:** simulations cover engagement, dozing and waking, call priority under the ceiling, and a budget error pausing the salon; the owner has run a demo with listening.

### Design track — in parallel with phases 1 and 2

- The design profile in Claude Design, as a Design System: starting from the owner's existing profile, with more colour and movement.
- Sketches on Design canvases, phone and desktop side by side: the landing page, the salon overview, the agent builder, settings, the live salon (Side bar, typing line, Whiteboard sliding in), toasts.
- Reviewed together, approved by the owner. Then into the repo: the tokens (`tokens.json`, `tokens.css`), the style guide, the chosen Lucide icons, the contrast checker and its tests.

**Done when:** the owner has approved the profile and the sketches, and they are in the repo.

### Phase 3 — The web shell

Everything before the live salon. Needs the design track.

- The landing page and the password gate; the session.
- The salon overview with tiles; creating a salon (cast, mode; topic and goal optional); closing, archiving and restoring, deleting.
- The agents' change log; reset, soft or hard; duplicate from the blueprint.
- The agent builder: four sections, sliders, greyed-out capabilities, action switches, the model dropdown from `/v1/models` (chat models only).
- Global settings and the Rapporteur's configuration; salon settings with a global default, overridable per salon; every salon capped.
- The modes in global settings: each preset with every value's limits, default and one-line explanation; the floor settings editable with a reset to defaults, the arc settings shown read-only except the Glasl ceiling (above 5 with a confirmation) and patience. The guardrails' switches and the guard model.
- Toasts (architecture decision 4).
- The container verified on the host.

### Phase 4 — The live salon

- The SSE stream to the browser: named fragments, replay by `Last-Event-ID`, a full refresh without it.
- Messages: quotes, emoji-only messages shown larger, reactions.
- The Side bar: states with their icons and colours, token counters (listening and speaking apart); the offcanvas on a phone.
- The salon dashboard: map and statistics (the opinion map), and the Salon stream.
- The typing line and its animation.
- The Chair's moves: post, react, @-mention, set the topic and the goal, choose the mode, call on someone; leave, pause, close; the one-running-salon rule.

### Phase 5 — The Rapporteur, memory and endings

- The running summary, and its place in prompts.
- The silence rule: asking, suggesting to conclude, the Chair confirming; an unattended salon falling silent.
- Graceful wind-down as the salon cap nears.
- Memory and knowledge notes: written mid-discussion and at the end; memory in the agent's configuration, split and editable.
- The ending procedure; the Rapporteur's highlights; the complete transcript exported by the app; reopening to read or to resume, leaning on the summary and memory.
- Agents changing themselves (role, traits, positions, motivation, assumptions), logged.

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

### Later — Continuous integration

- A GitHub Actions job: build the container image, call `/health`, run the check. Not needed while the owner's host builds the image; useful for catching a commit that skipped the check, and for other users' images.

### Later — A decision model as judge

- When a decision model is available on acceptable terms (for a gateway: the host pinned and zero data retention), it joins as a judge behind the `Director` interface: engagement for every agent, dozing ones included, with the rules as fallback (architecture decision 9). Its name and the cap on its input become settings; the decision-model names return to `.env.example`.

## To settle before the phase that needs it

| Question | Before |
|---|---|
| Modules and concerns: how the code is split so it can grow (architecture, *To discuss*) | Phase 2's plan |
| Where each agent's own stream is stored, if at all | Phase 2's plan |
| The gateway's exact budget-error text (a temporary rule meanwhile) | When the owner has it |
| What goes in memory and what in knowledge | Phase 5 |
| More personality traits than the five? | Phase 3 (the builder's sliders) |
| An unattended salon that falls silent: who confirms the close? | Phase 5 |
| The auto-mode Chair: its parameters, and how it works with the Director | Phase 7 |
| The gateway key and the models offered (the owner's gateway setup) | Phase 1's demo |

## Prior art to study

Related projects, to look at for ideas — not code — before the phase they could inform. Check licences before borrowing anything concrete.

| Project | What to look at | Before |
|---|---|---|
| SillyTavern, group chats | Turn-taking: talkativeness, mentions, its "natural order". *Studied 2026-12-06:* mentions count from the last message only (taken into phase 2) | Phase 2 |
| AutoGen, group chat | Speaker selection strategies. *Studied 2026-12-06:* a custom selector that falls back to the model (our Director, later); stop conditions checked before every step (taken into phase 2) | Phase 2 |
| Montaigne, *Of the art of conference* (*Essais* III.8; public-domain translations by Florio and Cotton) | The rules of Montaigne mode. *Studied 2026-12-08:* twelve rules, in the dynamics spec | The conversation dynamics spec |
| Group psychology: Bales, Tuckman, Janis, Sunstein, Moscovici, Glasl (design, *Conversations have an arc*) | The arc, heat, escalation and reconciliation; cited, in our own words. *Studied 2026-12-08:* in the dynamics spec, with Gersick and Nemeth | The conversation dynamics spec |
| Generative Agents (Stanford) and AI Town | Memory, reflection and how memories are chosen for a prompt | Phase 5 |
| Multi-model group chats (Council, llm-group-chat, Hivemind) | How watching agents talk is presented | Phase 4 |
