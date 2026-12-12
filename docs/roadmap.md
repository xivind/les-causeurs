# Les Causeurs — Roadmap

How the first version gets built, phase by phase. What the product does is in `docs/superpowers/specs/2026-12-04-les-causeurs-design.md`; how it is built, in `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`. Features beyond the first version are listed in the design, under *Roadmap*.

## Now

- **Done:** the design and the architecture; the repository set up (tooling, the check, the container, CLAUDE.md); phase 1, built by the builder, reviewed, its demo run by the owner, and merged (2026-12-06).
- **Done (2026-12-06):** the architecture principles; the prior art for phase 2; the owner's additions to the design (agents that evolve, with an evolution log, reset and duplicate; each agent's own stream; the salon dashboard with an opinion map and the Salon stream; Conversation topic and goal; archive and delete; the Babylon and Montaigne modes; conversation arcs).
- **Done (2026-12-09):** the conversation dynamics spec (`docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md`), written with the owner, reviewed and approved; its changes applied to the design, the architecture and this roadmap (*salon* for *room* in the docs; architecture principle 5; one model per agent; the guard model; modes as global presets; every salon capped).
- **Done (2026-12-12):** the architecture session on modules and concerns, read by a fresh reviewer and approved by the owner: the principles rewritten (eight); decisions 15 (modules, layers and kinds of agent), 16 (migrations) and 17 (orders to the running engine); the prompt that grows only at the end; listening with the speaking prompt; the Rapporteur and the auto Chair as built-in agents; *Who builds what* in CLAUDE.md; phase 2 split into 2a, 2b and 2c.
- **Done (2026-12-12):** the plan for phase 2a (`docs/superpowers/plans/2026-12-12-phase-2a-new-structure.md`), eleven tasks, read by a fresh reviewer and approved by the owner; decision 17 now says how orders are applied (synchronously, between the engine's awaits).
- **Now (from 2026-12-12):** the builder builds phase 2a on `phase-2a-new-structure`. One amendment, answered before Task 2: `store.salon.add_message` returns the message and its stored salon event, and the recorder publishes from that event; the builder writes it into the plan on its branch.
- **Next, in order:** (1) the reviewer reviews the branch against the plan and its progress log; (2) the owner runs the demo against a real model (cached tokens visible) and the container on the host, then merges; (3) the plan for phase 2b. Meanwhile, the design track.

## How a phase runs

1. The reviewer writes the phase's plan in `docs/superpowers/plans/`: test-first tasks, exact names and texts, no gaps. Open questions the phase depends on are settled with the owner first. Who builds what is in CLAUDE.md: the builder builds below the presentation layer; the reviewer builds the presentation layer itself.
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

### Phase 2 — split into 2a, 2b and 2c

Phase 2 grew with the conversation dynamics spec and the architecture session (2026-12-12), so it is built as three phases, each with its own plan, each ending with the app working and the check green.

### Phase 2a — The new structure

The code rebuilt for growth, with almost no new behaviour: any change in how the salon behaves is a mistake, which makes this phase easy to check.

- The packages, layers and plain facts (architecture decision 15); the import test; the store's owners, and Peewee only in `store/`.
- *Room* renamed *salon* in the code (`room.py`, `Room`, `RoomView`, `RoomEvent`, `RoomUpdate`, `ROOM_TOKEN_CAP`, and "in the room" in the prompts).
- Migrations (decision 16); the history starts here.
- Kinds of agent (decision 15): every model voice an agent, of the kind member, Rapporteur or Chair; a message signed by an agent or by the human Chair. The built-in agents themselves come in 2b, with global settings.
- The modes as presets in `modes/`: the Director's branches on the mode become preset values, for the three modes phase 1 has. The floor is shared as before.
- The engine's life and the command queue (decision 17): services start an engine when a salon starts or resumes; pause, leave and close are orders; the stop reasons are checked before every call; at start-up, a running salon comes back paused. `demo` and `simulate` go through the services. The composition root (decision 15).
- The prompt rebuilt to grow only at the end (decision 6): appended conversation, salon changes as entries, the ending, cuts in jumps, reactions as quoted entries; the prompt test that pins it.
- Reasoning models (decision 14): every call gets max length plus `reasoning_allowance_tokens`; a message longer than max length is a failed turn, stored in the agent's stream as too long, with a toast; reasoning switched as Tech says (model default, off, low, medium, high); the stop reason logged.
- The two decision-model names (`CAUSEURS_DECISION_BASE_URL`, `CAUSEURS_DECISION_API_KEY`) leave `.env.example`, `causeurs.sh`, the README and their tests, until a decision model returns.
- The salon events table holds only what agents see (decision 4); agent states and counters move out of it.
- The demo prints each call's tokens: input, cached input and output (listening joins in 2b).
- From the phase 1 demo (2026-12-06):
  - Reactions were all 👍: the prompt invites emoji that fit the reaction and the agent's temperament.
  - An agent reacted to its own message: reactions to one's own messages are dropped, with a test.
  - A model call came back empty: log the response's stop reason (`finish_reason`), to tell a reply cut off by hidden reasoning from a real failure.
  - Messages ran long, each ending in several questions: tune the verbosity texts and the length limit for shorter, conversational turns.

**Done when:** the check is green with the import and prompt tests in it; `simulate` shares the floor as it did before 2a; the owner has run the demo and seen cached tokens.

### Phase 2b — Listening and engagement

Agents that live in parallel and a Director that judges.

- Each member as its own loop, one call at a time (new messages pile up and are heard together; speaking before listening), with honest states: listening, composing, hand up, sharpening ears, dozing, snoozed, spent. The next pick waits until the listeners have heard the last messages.
- Listen calls on the agent's own model, at its lowest reasoning effort and `listen_max_tokens`, with its speaking prompt and a listen ending (decision 8); reactions, hands and notes from listen replies; speaking calls before listening calls under the ceiling.
- The listeners' six reports (relevance, challenged, stance, thread, moved, tone), one set per message heard, stored (the dynamics spec, *What the listeners report*); each agent's own stream (decision 4), reasoning text included. The demo prints listening and speaking apart.
- The built-in agents, the Rapporteur and the auto Chair (decision 15), created with their models from global settings.
- Engagement from the listen replies (relevance 0–10 and challenged; decision 9), weighed by rules and new Director settings; dozing, and waking by rules (named, quoted, or words shared with the agent's role, positions, motivation or assumptions). No decision model.
- The right of reply and the minority bonus (decision 9).
- The agent's new fields, motivation and assumptions; the salon's Conversation topic and Conversation goal, both optional (no topic: the agents talk freely).
- From the prior art: only the last beat's messages count as @-mentions, and a message that names several agents splits `mention_bonus` between them. From the phase 1 demo: nearly every message @-mentioned everyone, so revisit `mention_bonus` with `simulate` once listening is in.
- Bursts, interjections and outbursts, per mode. An outburst is a short speaking call on the agent's own model, granted by rules from its listen reply. Babylon and Montaigne join as presets.
- Global settings, mode presets, salon settings' defaults and the defaults for new agents (max length, temperature, reasoning effort, token cap; copied on creation) stored in the database, with each setting's limits, default and one-line explanation (for phase 3's settings screen), checked on save. Every salon capped; the maximum number of agents a salon setting.
- A budget error from the gateway or provider pauses the salon at once, with one toast, and stops its calls; a rate limit stays an ordinary failed call (architecture decision 6). Until the gateway's exact text is known: HTTP 402, or an error whose text contains "budget" or "credit", ignoring case. The engine checks its stop reasons (paused, budget error, salon cap) before every call, not only at the start of a beat.
- A budget error is a stop reason, checked before every call like the others (decision 17).
- **The data in a named volume, and an online backup command** (decision 12, rewritten 2026-12-12). `docker-compose.yml` mounts the named volume `causeurs-data` at `/app/data` instead of `CAUSEURS_DATA_DIR`, which stays for `dev` outside Docker. `python -m causeurs.cli.backup` writes a consistent copy of the database to stdout (SQLite's online backup, from a read-only connection; through a service, since the commands may not import the store). Tests: the copy passes `integrity_check` and holds what was written, including what is still in the WAL; the live file is unchanged; a missing database fails with exit 1 and is not created. README and `.env.example` follow. The home's backup job is set up outside the repo.
- From the phase 2a review and demo (2026-12-12): the demo's `tokens:` line shows reasoning tokens too; a failed model call logs its cause (a refused connection, an unknown host and a TLS error all read "connection failed" today); `start` refused while a paused salon's calls still land needs a clearer answer than "… is running". The phase 2a demo is the baseline for listening: 14 messages, 54% of input tokens cached, about half of the output hidden reasoning, about 50 seconds a message; the agents agreed throughout and nearly every message asked two questions.

**Done when:** simulations cover engagement, dozing and waking, call priority under the ceiling, and a budget error pausing the salon; the owner has run a demo with listening.

### Phase 2c — The arc and the guard

- The salon's state per message, phases, problems and episodes, as pure rules (the dynamics spec), stored.
- The Rapporteur's remarks, from our own texts with the injected random source; the midpoint remark; `early_agreement_factor` on the minority bonus.
- The Glasl ceiling per mode.
- The guard model and the guardrails: compose, guard, store, publish; failing closed; a withheld message in the author's stream only; guard calls first under the ceiling (decision 6).
- `simulate` and the demo print phases and problems.

**Done when:** a simulation shows each problem leading to its remark; a test shows a withheld message stays out of every prompt; the owner has run a demo with real models and looked at the phases, and at how honest the listeners' reports are.

### Design track — in parallel with phases 1 and 2a–2c

- The design profile in Claude Design, as a Design System: starting from the owner's existing profile, with more colour and movement.
- Sketches on Design canvases, phone and desktop side by side: the landing page, the salon overview, the agent builder, settings, the live salon (Side bar, typing line, Whiteboard sliding in), toasts.
- Reviewed together, approved by the owner. Then into the repo: the tokens (`tokens.json`, `tokens.css`), the style guide, the chosen Lucide icons, the contrast checker and its tests.

**Done when:** the owner has approved the profile and the sketches, and they are in the repo.

### Phase 3 — The web shell

Everything before the live salon. Needs the design track.

- The landing page and the password gate; the session.
- The salon overview with tiles; creating a salon (cast, mode; topic and goal optional); closing, archiving and restoring, deleting.
- The agents' evolution logs; reset, soft or hard; duplicate from the blueprint.
- The agent builder: four sections, sliders, greyed-out capabilities, action switches, the model dropdown from `/v1/models` (chat models only).
- Global settings and the Rapporteur's configuration; salon settings with a global default, overridable per salon; every salon capped.
- The modes in global settings: each preset with every value's limits, default and one-line explanation; the floor settings editable with a reset to defaults, the arc settings shown read-only except the Glasl ceiling (above 5 with a confirmation) and patience. The guardrails' switches and the guard model.
- Toasts (architecture decision 4).
- The design test: no colour, size, spacing or motion value outside the tokens (architecture principle 8).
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
- The Whiteboard: boards, edit operations, versions, authorship, sliding in and out; download as SVG.
- Avatars: drawn by the agent, the default one.

### Phase 7 — The auto-mode Chair and polish

- The auto-mode Chair, once its behaviour and its relation to the Director are settled.
- Greetings on entry, agents with the same name, the landing page's animation.
- Performance on the Raspberry Pi with a full salon.

### Later — Continuous integration

- A GitHub Actions job: build the container image, call `/health`, run the check. Not needed while the owner's host builds the image; useful for catching a commit that skipped the check, and for other users' images.

### Later — First-run setup

- The owner's wish (2026-12-12): on its first start the app shows a setup screen where the user enters what `.env` holds today, instead of editing the file by hand. A container cannot write the host's `.env`, and Compose refuses to start without its required values, so this most likely means moving those values into the app: only the address and port stay in `.env`; the password (stored as a hash), the model endpoint and its key are entered on the setup screen and stored in the data folder; the session secret is generated there. Until setup is done, the screen must not be open to anyone on the network: for example, a one-time setup code printed in the log. Weigh against keeping secrets in a secret store (README, option B). Settled before it is built.

### Later — A JSON API

- A JSON API next to the HTML one, so scripts or another app can drive Les Causeurs: a second presentation layer over the same services, with the same resource URLs. Not in the first version; nothing in it may block one (settled 2026-12-11).

### Later — A decision model as judge

- When a decision model is available on acceptable terms (for a gateway: the host pinned and zero data retention), it joins as a judge behind the `Director` interface: engagement for every agent, dozing ones included, with the rules as fallback (architecture decision 9). Its name and the cap on its input become settings; the decision-model names return to `.env.example`.

## To settle before the phase that needs it

| Question | Before |
|---|---|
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
