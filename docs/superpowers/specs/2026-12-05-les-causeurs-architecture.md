# Les Causeurs — Architecture

*How the design (`2026-12-04-les-causeurs-design.md`) is built. Decided together, one topic at a time; each decision records why.*

## Baseline (owner, 2026-12-05)

FastAPI, Jinja2, htmx, Docker Compose with a single container.

## Principles

The rules every phase builds by, next to the decisions below (settled 2026-12-06). The product's own principles are in the design.

### 1. A public repo that works anywhere

The repo is public and must work for people outside the owner's home.

- The app depends only on an OpenAI-compatible model endpoint (base URL and key) and its own data folder. No decision model is needed (decision 9). LiteLLM is recommended in the README, not required; other gateway-specific extras are used when present, never assumed.
- No dependency on anyone's particular infrastructure: no external database, secret store or hostname is required. Facts about one home — its gateway key, team and budget, its paths — stay out of this repo.
- Secrets (model key, entry password, session-signing secret) reach the container only as environment variables. The repo ships `.env.example`; `.env` is gitignored. The control script `causeurs.sh` reads them from `.env` (`SECRETS_SOURCE=env`, the default) or, optionally, from a command the user keeps outside the repo (`SECRETS_SOURCE=command`, `SECRETS_COMMAND=<path>`), which prints `NAME=value` lines — so any secret store can be used without the repo knowing about it. Only the known secret names are accepted from the command. The README presents option A (`.env`) as the default and option B (a command) as optional.

### 2. The database is the truth

Store first, then show. The screen shows only what is stored; states are honest; a restart loses nothing.

### 3. Reuse before build

Assemble existing libraries (openai, htmx, Bootstrap, Lucide, markitdown), vendored or installed, never forked. Build only what is the salon's own: the Director, the engine, the prompts, the drawing vocabulary.

### 4. Replaceable parts

Picking who speaks, turning a persona into a prompt, summarising, memory and tools each sit behind their own interface, so one can be replaced without touching the rest. How the code is split into modules to keep it so is to be settled before phase 2 is built (see *To discuss*).

### 5. Rules apart from machinery

How the salon behaves — who gets the floor, engagement and dozing, the salon's state, phases and problems, the Rapporteur's remarks, the modes — is business rules, and it must be easy to change without rewriting the engine (settled 2026-12-09).

- The rules are pure, typed functions: facts in, decisions out. No database, no model calls, no clock, no I/O.
- The values are data: every number a setting (product principle 4), every text the agents or the user see in one place, each mode a preset of values. No code branches on which mode it is in.
- The engine is machinery: it gathers the facts, asks the rules, and carries out their decisions. Changing the dynamics changes a rule or a value, proven by unit tests and `simulate`.
- No rules engine or rule language: plain typed Python, checked by mypy.

## Constraints

- **Private by default.** The app is published only on an address the user picks, never `0.0.0.0`, and only behind the password. A model sees only what was put into the salon. Logs never carry prompts or secrets.

## Decisions

### 1. The engine runs in the web process

- One background task inside the FastAPI process owns the one running salon. It runs whether or not a browser is connected, so a salon the Chair has left carries on.
- Every message, state change and counter is written to the database before it is shown, so a restart loses nothing.
- Browsers only watch and send the Chair's moves in as events.
- The engine is built testable from the start: an injectable clock, a fake model client and seeded randomness, so a test can run many beats in milliseconds, for free.
- **Why:** one process is the least to run and coordinate on a Pi, and "leave keeps running" rules out an engine tied to the browser. A separate worker would survive web restarts, but that is not worth a second process for a single-user app.

- **One running salon, enforced:** starting or resuming a salon while another runs is refused; the Chair pauses or closes the running one first. Any number can be paused. **Why:** explicit control — a salon never stops without the Chair knowing why.

### 2. Persistence: SQLite with Peewee

- One SQLite file in the data folder, WAL mode, accessed through Peewee (the owner's house ORM). Tests use a fresh in-memory database.
- The database holds the structured data: salons, agents (including memory, split into user-written and agent-written), messages, reactions, states, counters.
- Files hold what a user drops in or opens: agent documents (including images) and each salon's Workspace (including the Rapporteur's reports).
- Ownership: documents, avatar and memory belong to the agent and follow it into every salon; the Workspace and the Whiteboard belong to the salon.
- **Why:** no extra service, one file to back up, no network dependency; writes are tiny and come from one process, far below SQLite's limits. Peewee is synchronous, so each query briefly blocks the event loop — negligible at this scale; anything heavy goes to a thread.

### 3. The live salon: htmx and server-sent events

- The server pushes one event stream (SSE) to the browser, carrying server-rendered HTML fragments, each named for what it updates (message, reaction, agent state, typing line, counters, Whiteboard, toast). htmx swaps them in. The Chair's moves are ordinary form posts.
- Every salon event has a sequence number. On reconnect the browser sends the last one it saw (`Last-Event-ID`) and the server replays the rest from the database. A connection that arrives without one — a new tab, or the htmx SSE extension opening a fresh connection after a hard failure (it does, and the fresh connection carries no `Last-Event-ID`) — gets a full refresh of the salon instead: messages, states and counters as they are now.
- The engine publishes to an in-process hub; each connected browser subscribes. The engine knows nothing about browsers, so it is testable without the web layer.
- htmx, its SSE extension and other front-end libraries are vendored as static files by default — no build step, one clean clone. Fetching from a CDN is allowed where justified; the app needs the internet for its models anyway.
- Animations are CSS, with plain JavaScript only where needed.
- **Why:** SSE is one-way, which fits — the server talks a lot, the Chair rarely. It reconnects by itself, passes proxies, and is simple to test. WebSockets add a duplex channel we do not need.

### 4. Admin feedback is toasts, kept apart from the salon

- **A third channel, each agent's own stream** (settled 2026-12-06): what the agent does, thinks and changes, private to it — never in another agent's prompt. It feeds the Side bar and the salon dashboard's Salon stream, whose lines are written from the app's own templates and never carry model text. Where it is stored, if at all, is to be settled (see *To discuss*).
- Two channels: **salon events** (seen by agents, kept in the transcript) and **admin feedback** (for the user only, never in any agent's context).
- Admin feedback is shown as toasts, in a proven design: success, warning, error; a coloured header, the message, a countdown bar. Success and warning hide after a few seconds; errors stay until dismissed.
- A toast answering a user action arrives in the response's `HX-Trigger` header; a toast about something that happened by itself (a failed model call, a cap reached) arrives over the SSE stream.

### 5. Bootstrap, Lucide icons, design tokens

- Bootstrap 5 as the CSS base, repainted through its CSS variables by the design profile's tokens, so it does not look like stock Bootstrap. Its responsive grid serves phone and desktop; its offcanvas panel is the Side bar on a phone.
- Lucide icons (SVG, ISC licence). Side bar states get their own icon and colour (e.g. `pen-line` composing, `ear` sharpening ears, `hand` hand up, `presentation` at the Whiteboard, `notebook-pen` updating memory, `satellite-dish` searching, `moon` dozing, `bell-off` snoozed, `battery-low` spent). Emoji are for what agents say — reactions and emoji-only messages — not for the interface.
- **Why:** a familiar, well-documented stack; little to write; toasts and the offcanvas come for free.

### 6. Model calls

- One model client behind one interface, used by everything that calls a model (agents, the Rapporteur, the speaker-picker). It uses the official `openai` Python library against any OpenAI-compatible base URL. Tests use a fake client.
- Our own retry rule, the library's retries off: a fixed timeout, at most one retry on a timeout or 5xx, none on budget or rate-limit errors. A failed call means the agent skips the beat; the user gets a toast; the salon carries on. Except a **budget error**: the money is gone, so the salon pauses at once, with one toast, and makes no further calls until the Chair resumes it. A gateway may answer 400 or 429 to a spent budget, and 429 also means a rate limit, so the client tells them apart by the error's text (it names the budget); a rate limit stays an ordinary failed call. (Settled 2026-12-05.)
- A global ceiling on calls in flight, set in settings. It is a roof, not a target: traits and the conversation decide how many compose at once. Under it, guard calls go first (a finished message waits on them), then speaking calls, then listening calls.
- **A message's path: compose, guard, store, publish.** Everything an agent writes that others will see passes the guard model before it is stored as a salon event: one short classification call with a structured verdict (`pass` or `withhold`, with the category), counted like any other call. A withheld message never enters the salon; it is stored in the author's own stream, marked withheld. A guard call that fails withholds the message (failing closed); a budget error pauses the salon, as for any call. (Settled 2026-12-09, the conversation dynamics spec (`2026-12-09-conversation-dynamics-design.md`).)
- The model dropdown lists what the endpoint's standard `/v1/models` returns for the app's key. Which models that is, is set up on the gateway side. The dropdown leaves out anything that is not a chat model.
- **Tokens only.** Counters and caps are in tokens, from each response's `usage`. No prices or money in the app: money is capped in the gateway or provider account (for the owner, the LiteLLM key's budget). **Why:** prices drift and would need upkeep in several places; tokens are exact and provider-neutral.
- **Prompt order for caching**, least-changing first: persona, traits and positions → knowledge (documents, free text, knowledge notes) → memory as at wake-up → the salon (topic, Workspace, running summary) → recent messages. Knowledge and memory notes written during the session are attached near the end, so the cached start stays valid; at the next wake-up they move up into their sections. The same holds for an agent's changes to itself (its role, traits, positions, motivation, assumptions) made mid-salon. Pinning a model to one host (which keeps the provider's cache) is gateway configuration, not the app's concern.

### 7. An agent acts through one structured reply

- Each call returns one structured reply (validated JSON): an optional message (with what it quotes), reactions, hand up or down, Whiteboard drawing, memory and knowledge notes, a request to re-read a document, an avatar change, a Workspace file — and its explicit references: whom it @-mentions and what it quotes.
- Each field maps to one action handler. Adding an action is one handler and one field; switching an action off for an agent removes its field from that agent's reply schema and prompt. The per-agent switches in Tech map one to one onto actions.
- Real tools that must return a result before the agent speaks (search, later) use native tool calls. Re-reading a document does not: the agent asks in its reply and the document is attached to its next call.
- A reply that fails validation gets one repair attempt; then the call counts as failed.
- **Why:** one call and one round trip per turn, predictable tokens, and trivially testable — the fake client returns canned replies. Relevance and challenge are judged by the listeners (decisions 8 and 9).

### 8. Agents are independent loops; the beat governs only the floor

- Each awake agent runs its own small async loop with its own state (listening, composing, updating memory, searching…), so several activities run at once and the Side bar shows them truthfully.
- The **beat** is the floor's cycle: the Director decides who speaks; the chosen compose; their messages land.
- **Listening:** each new message triggers a listen call for every awake agent — the same structured reply with speaking switched off — on the agent's own model, at its lowest reasoning effort and at most `listen_max_tokens` (a global setting), with a slim prompt: persona, traits, positions and the last few messages. The listen prompt and the speaking prompt start with the same persona, so the provider's cache serves both. The listen reply carries the agent's reports on each new message it heard, one set per message by sequence number (decision 9). Dozing agents make no listen calls; rules wake them (decision 9).
- Under the global ceiling on calls in flight, guard calls go first, then speaking calls; listening calls wait (decision 6).
- Token counters keep listening and speaking apart.
- **Why:** authenticity — agents that react and raise hands of their own accord, in character. Listening on the agent's own model keeps each agent one mind (its *moved* report comes from the mind that speaks next) and keeps one model's leaning toward agreement from becoming the whole cast's. The slim prompt, lowest reasoning effort and short maximum length keep listening from draining token caps; listening is still most of the calls, and the counters show it apart. (Settled 2026-12-09; replaces the global listening model.)

### 9. The Director

- The Director hands out the floor and judges engagement, in the app's own code: rules, behind one interface (`Director`), so another implementation can join later. No model picks the speaker.
- **Engagement comes from the listeners.** Each awake agent's listen reply (decision 8) carries six reports on each new message, each a fixed choice: **relevance** to the agent's role, expertise and positions (0–10); whether it **challenges** the agent's positions or assumptions; **stance** (agree, disagree, neither); **thread** (answers, forks, repeats, ignores); whether the agent was **moved**; and **tone** (calm, sharp, personal, humiliating, threatening). Relevance and challenge feed engagement; all six feed the salon's state, phases and problems, computed by pure rules (the conversation dynamics spec (`2026-12-09-conversation-dynamics-design.md`)). The agent knows its own role and positions better than an outside judge, and it costs no extra call. The rules weigh these with traits (curiosity, contrarianism) and with Director settings, which can damp an agent's tendency to find everything relevant.
- **Dozing and waking are rules.** Sustained low relevance puts an agent to doze (curiosity slows this). A dozing agent makes no listen calls, so rules wake it: being named or quoted always does; a message that shares words with its role, expertise or positions can (a plain word match; curiosity lowers the bar). High relevance is the "sharpening ears" state.
- **The floor** is phase 1's rules — waiting, intensity, hands, @-mentions, the mode, the penalty for having just spoken — with engagement added: a highly engaged agent ranks higher. Two bonuses look at the reports on the last beat's messages: the **right of reply** (`challenge_bonus`) for an agent that reported being challenged, and the **minority bonus** (`minority_bonus`) for an agent that disagreed when fewer than half the listeners did, raised while the salon agrees too early. Every number is a Director setting, and each mode is a preset of them: no code branches on the mode (principle 5).
- **A decision model, later.** Decision models (OpenRouter's Decisions API; LiteLLM's `/v1/systemone`) were the first plan, researched 2026-12-05. Through a LiteLLM gateway that route reaches OpenRouter without the provider settings, so a gateway can neither pin the host nor require zero data retention; the app is built without one. When one is available on acceptable terms, it joins as a judge behind the same interface — engagement for every agent, dozing ones included — with the rules as fallback. For that phase: the model is configuration, never a hard-coded id; only question types every candidate supports (no `box`); its input capped by a setting; no provider routing, no streaming; a refused or missing answer means "not answered", never "no". (Settled 2026-12-05; replaces "the decision model judges, rules decide".)
- **Message labels shrink to the explicit facts:** @-mentions and quotes. Relevance and challenge are judged by the listeners, not by the speaker about its own message.
- Its inputs are typed facts: traits, time since each agent last spoke, hands, the message labels, @-mentions, the listeners' reports, and the mode's preset.
- **@-mentions follow the mode only**; the salon switches are dropped. The weight per mode is in the dynamics spec: weak in Babylon, strong in Free floor, a rule in Town hall (the named agent speaks next, unless the Chair has given the floor), moderate in Montaigne, and in Chair-led it raises the named agent's hand. The Chair's @-mention weighs like an agent's.

### 10. Models with fixed jobs live in global settings

- Each agent has one model of its own, for everything it does: listening, speaking, outbursts, drawing (decision 8). There is no global listening model (dropped 2026-12-09).
- Global settings hold the models that are not an agent's mind: a small **utility model** for small jobs (one-line summaries for salon tiles, titles for saved discussions, summaries of long documents, the cast check, the opinion map) and the **guard model** (decision 6; by default the utility model). The Rapporteur's model is in its own configuration.
- Names are generated from built-in lists of neutral first and last names, not by a model: free, instant, testable, and never "Furious Fred".

### 11. Files, drawings and avatars

- Data folder:
  ```
  data/
    causeurs.db
    agents/<id>/documents/      uploads, with extracted markdown beside each
    salons/<id>/workspace/      shared files, the Rapporteur's reports, exported boards
  ```
- **Extraction once, on upload:** PDF, Word and PowerPoint become markdown with `markitdown` (only those extras installed); prompts use the markdown, so they stay byte-stable for caching. Images go to the model as images.
- **A visible size budget:** the builder shows each agent's knowledge size in tokens, estimated from text length (no tokenizer dependency), and warns above a limit set in settings. Files added mid-session attach near the end of the prompt, like notes.
- **Safe handling:** file names sanitised, an upload size limit, files served as downloads and never executed.
- **Drawings are data:** avatars and Whiteboard boards are JSON in the database, in a small vocabulary (box, circle, arrow, line, text, simple path; colours). The server renders safe SVG on the fly; model-written SVG is never shown.
- **The Whiteboard evolves:** a salon holds several boards. An agent edits by a list of operations — new board; add, change or remove a shape by id — after seeing the board's current shapes with their ids. Every edit makes a new version; each shape keeps its author. When a salon is saved, its boards are exported as SVG into the Workspace.
- **Avatars** use the same vocabulary in a small square. Default: the agent's initials on a colour derived from its id, from the design palette.

### 12. The container

- One image on `python:3.11-slim`, dependencies installed with `uv` from the lock file, running as a non-root user. Works on a Raspberry Pi (arm64).
- **Exactly one Uvicorn worker.** The engine lives in the web process; two workers would run two engines on the same salon. A hard rule.
- `docker-compose.yml`, one service: the data folder mounted from `${CAUSEURS_DATA_DIR:-./data}` (each installation picks its own), settings and secrets from `.env`, required values failing loudly (`${VAR:?set VAR}`), a health check on `/health`, `restart: unless-stopped`.
- `causeurs.sh` is the one entry point: start, stop, logs, check (below), loading secrets as in principle 1 above.
- **Restart:** every salon keeps its state; a salon that was running comes back paused.
- **Logs:** `%(asctime)s - %(levelname)s - %(message)s` with `%Y-%m-%d %H:%M:%S` (e.g. `2026-12-05 01:37:19 - INFO - Salon paused: Ogden and Richards`). No emojis in logs.

### 13. Testing and quality

- **No test calls a real model.** A fake model client returns scripted replies; a fake clock drives time; randomness is seeded. Tests are free and deterministic.
- Four layers:
  1. **Units** — Director rules, engagement thresholds, names, drawing operations, reply validation, token counting, the prompt order (pinned by a test, so caching cannot silently break).
  2. **Engine simulations** — a scripted salon run for many beats in milliseconds, asserting invariants: no one holds the floor; Chair-led never bursts; caps wind the salon down; the ceiling on calls in flight is never exceeded; agents in a burst see each other's lines next beat.
  3. **Web** — routes, the password gate, toasts in `HX-Trigger`, SSE replay after a reconnect.
  4. **Live smoke tests** — marked `live`, skipped by default; a handful of real calls with tiny caps, run by hand.
- Tools: `pytest`, `pytest-asyncio`, `httpx`; `ruff` (a broad rule set, for linting and formatting) and `mypy` (type checking — the strongest net for an executor model).
- A design-token contrast checker (WCAG 2.1) checks the design profile, with its own tests.
- **One local gate:** `./causeurs.sh check` runs ruff, mypy, shellcheck and pytest; it must be green before every commit. No git hooks and no CI for now (GitHub Actions can be added later; for a public repo it needs no personal token).
- Visual checks in a browser stay manual for now.

## To discuss

- How the auto-mode Chair and the Director work together
- Before phase 2 is built: how the code is split into modules and concerns, so the product can grow without changing everything — including where the new parts live: each agent's own stream and the Salon stream, the agents' change log, the transcript export, the dashboard's figures and opinion map, and the conversation dynamics (arc, heat, modes as presets), keeping the rules apart from the machinery (principle 5)
