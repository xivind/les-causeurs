# Les Causeurs — Architecture

*How the design (`2026-12-04-les-causeurs-design.md`) is built. Decided together, one topic at a time; each decision records why.*

## Baseline (owner, 2026-12-05)

FastAPI, Jinja2, htmx, Docker Compose with a single container.

## Principles

The rules every phase builds by. Non-negotiable: changed only by the owner's decision. The decisions below carry them out; the product's own principles are in the design. (First settled 2026-12-06; rewritten as principles 2026-12-12, their mechanics moved into decisions 3, 9, 12 and 15.)

### 1. Public, and works anywhere

Nothing in the repo depends on one home: its keys, its hosts or its paths. The app needs only an OpenAI-compatible model endpoint and its own data folder.

### 2. The database is the truth

Store first, then show. The screen shows only what is stored; states are honest; a restart loses nothing.

### 3. Reuse before build

Assemble existing libraries, vendored or installed, never forked. Build only what is the salon's own: the rules, the engine, the prompts, the drawing vocabulary.

### 4. Behaviour is rules and values, not machinery

How the salon behaves changes by a rule or a value, never by rewriting the engine.

### 5. Layers, each part behind its interface

The code has four layers: presentation, application, domain, infrastructure. Dependencies point toward the domain, which depends on nothing. Each part owns its data and its insides; others use it only through its interface. While the interface holds, a part can be rewritten or swapped.

### 6. Modular, and ready where growth is expected

The code is split by concern into modules small enough to understand on their own. A tool, a mode or an engine tweak each has one place to go. A change that needs more is a sign to rethink the structure, not to work around it.

### 7. Test-first, and testable by design

Every behaviour starts as a failing test. Time, randomness and models are injected, so tests are free and repeatable. The structure is pinned by tests too: the layers, the prompt order, the prompt growing only at the end.

### 8. The GUI follows the design profile

Every decision on how the GUI looks rests on the design profile and its tokens; where they say nothing, it is coherent with their style. No colour, size, spacing or motion value outside the tokens.

## Constraints

- **Private by default.** The app is published only on an address the user picks, never `0.0.0.0`, and only behind the password. A model sees only what was put into the salon. Logs never carry prompts or secrets.

## Decisions

### 1. The engine runs in the web process

- One background task inside the FastAPI process owns the one running salon. It runs whether or not a browser is connected, so a salon the Chair has left carries on.
- Every message, state change and counter is written to the database before it is shown, so a restart loses nothing.
- Browsers only watch and send the Chair's moves in; the services turn each move into an order for the engine (decision 17).
- The engine is built testable from the start: an injectable clock, a fake model client and seeded randomness, so a test can run many beats in milliseconds, for free.
- **Why:** one process is the least to run and coordinate on a Pi, and "leave keeps running" rules out an engine tied to the browser. A separate worker would survive web restarts, but that is not worth a second process for a single-user app.

- **One running salon, enforced:** starting or resuming a salon while another runs is refused; the Chair pauses or closes the running one first. Any number can be paused. **Why:** explicit control — a salon never stops without the Chair knowing why.

### 2. Persistence: SQLite with Peewee

- One SQLite file in the data folder, WAL mode, accessed through Peewee (the owner's house ORM), only from `store/` (decision 15). Tests use a fresh in-memory database. Tables change through migrations (decision 16).
- **A salon's number is never given twice** (settled 2026-12-24): the highest one given is stored, so a link to a deleted salon leads nowhere, not to another salon. Short numbers, no unguessable ids: there is one user, behind a password.
- **The database holds everything the app reads or writes as text:** salons, agents (including memory, split into user-written and agent-written), messages, reactions, states, counters, each agent's stream and evolution log, boards, the extracted text of documents, and the Workspace's documents (including the Rapporteur's reports). The final summary is the Rapporteur's last message in the salon; the transcript is not stored but built at each download (settled 2026-12-22, phase 5).
- **Disk holds only uploaded originals:** PDF, Word, PowerPoint and image files, which the app never changes. Anything downloaded (the transcript, a board as SVG, a Workspace document) is made from the database at that moment. (Settled 2026-12-10; before, the extracted markdown and the Workspace were files.)
- Ownership: documents, avatar and memory belong to the agent and follow it into every salon; the Workspace and the Whiteboard belong to the salon.
- **Why:** no extra service, one file to back up, no network dependency; writes are tiny and come from one process, far below SQLite's limits. Peewee is synchronous, so each query briefly blocks the event loop — negligible at this scale; anything heavy goes to a thread.

### 3. The live salon: htmx and server-sent events

- The server pushes one event stream (SSE) to the browser, carrying server-rendered HTML fragments, each named for what it updates (message, reaction, agent state, typing line, counters, Whiteboard, toast). htmx swaps them in. A reaction is shown on the message it belongs to.
- Every salon event has a sequence number. On reconnect the browser sends the last one it saw (`Last-Event-ID`) and the server replays the rest from the database. The htmx SSE extension opens a fresh connection after a hard failure, and that one carries no `Last-Event-ID`; so the page puts the last number it saw in the URL (`?after=`), which the server reads when the header is missing. States, counters and the summaries' lines have no numbers: every connection begins with them as they are now, and the page leaves out a line it already shows. A new tab is a new page, rendered whole. (Changed 2026-12-19, after a spike; before, a connection without the header got a full refresh.)
- The engine publishes to an in-process hub; each connected browser subscribes. The engine knows nothing about browsers, so it is testable without the web layer.
- htmx, its SSE extension and other front-end libraries are vendored as static files by default — no build step, one clean clone. Fetching from a CDN is allowed where justified; the app needs the internet for its models anyway.
- Animations are CSS, with plain JavaScript only where needed.
- **Resources, not remote procedure calls** (settled 2026-12-11). URLs name things (`/salons`, `/salons/{id}`, `/salons/{id}/messages`, `/agents/{id}`, `/settings/modes/{name}`); HTTP methods say what is done (GET reads, POST creates, PUT or PATCH changes, DELETE removes); the Chair's moves are changes to resources (posting is `POST /salons/{id}/messages`, pausing `PUT /salons/{id}/state`, giving the floor `PUT /salons/{id}/floor`); the live stream is `GET /salons/{id}/events`. Responses are HTML fragments for htmx. No JSON API in the first version; one may join later as a second presentation over the same services (roadmap, *Later*), and nothing may block it.
- **Why:** SSE is one-way, which fits — the server talks a lot, the Chair rarely. It reconnects by itself, passes proxies, and is simple to test. WebSockets add a duplex channel we do not need.

### 4. Admin feedback is toasts, kept apart from the salon

- **A third channel, each agent's own stream** (settled 2026-12-06): what the agent does, thinks and changes, private to it — never in another agent's prompt. It feeds the Side bar and the salon dashboard's Salon stream, whose lines are written from the app's own templates and never carry model text. It is stored (settled 2026-12-11): one table of entries (agent, salon, kind, data, time), with salon-level entries (phase changes, problems, remarks) in the same table without an agent. The Salon stream is not stored apart: it is rebuilt from those entries whenever it is shown, closed salons included. On an agent's own page its stream spans all salons, with a filter; inside a salon it shows that salon only. A withheld message is an entry here, never a message, so it cannot reach a prompt.
- Two channels: **salon events** (seen by agents, kept in the transcript) and **admin feedback** (for the user only, never in any agent's context).
- **The salon events table holds only what agents see:** messages, reactions, remarks, and changes to the salon (the Chair leaving or returning, a new topic, goal or mode, an agent invited, snoozed or woken). Agent states go into the agents' streams and token counts into the counters; both reach the browser through the hub, and a reconnecting browser gets them at the start of its new connection (decision 3). The agents' conversation is built from the salon events alone (decision 6). (Settled 2026-12-12; phase 1's table also held states and counters.)
- Admin feedback is shown as toasts, in a proven design: success, warning, error; a coloured header, the message, a countdown bar. Success and warning hide after a few seconds; errors stay until dismissed.
- A toast answering a user action arrives in the response's `HX-Trigger` header; a toast about something that happened by itself (a failed model call, a cap reached) arrives over the SSE stream.

### 5. Bootstrap, Lucide icons, design tokens

- Bootstrap 5 as the CSS base, repainted through its CSS variables by the design profile's tokens, so it does not look like stock Bootstrap. Its responsive grid serves phone and desktop; its offcanvas panel is the Side bar on a phone.
- Lucide icons (SVG, ISC licence). Side bar states get their own icon and colour (e.g. `pen-line` composing, `ear` sharpening ears, `hand` hand up, `presentation` at the Whiteboard, `notebook-pen` updating memory, `satellite-dish` searching, `moon` dozing, `bell-off` snoozed, `battery-low` spent). Emoji are for what agents say — reactions and emoji-only messages — not for the interface.
- **Why:** a familiar, well-documented stack; little to write; toasts and the offcanvas come for free.

### 6. Model calls

- One model client behind one interface, used by everything that calls a model (the agents, the Rapporteur and the auto Chair included; the guard; the utility jobs). It uses the official `openai` Python library against any OpenAI-compatible base URL. Tests use a fake client.
- Our own retry rule, the library's retries off: a fixed timeout, at most one retry on a timeout or 5xx, none on budget or rate-limit errors. A failed call means the agent skips the beat; the user gets a toast; the salon carries on. Except a **budget error**: the money is gone, so the salon pauses at once, with one toast, and makes no further calls until the Chair resumes it. A gateway may answer 400 or 429 to a spent budget, and 429 also means a rate limit, so the client tells them apart by the error's text (it names the budget); a rate limit stays an ordinary failed call. (Settled 2026-12-05.)
- A global ceiling on calls in flight, set in settings. It is a roof, not a target: traits and the conversation decide how many compose at once. Under it, speaking calls go before listening calls. A guard call runs in the slot of the call that wrote the message, straight after it, so a finished message never waits for a slot (settled 2026-12-14, phase 2e).
- **A message's path: compose, guard, store, publish.** Everything an agent writes that others will see passes the guard model before it is stored as a salon event: one short classification call with a structured verdict (`pass` or `withhold`, with the category), counted like any other call. A withheld message never enters the salon; it is stored in the author's own stream, marked withheld. A guard call that fails withholds the message (failing closed); a budget error pauses the salon, as for any call. (Settled 2026-12-09, the conversation dynamics spec (`2026-12-09-conversation-dynamics-design.md`).)
- The model dropdown lists what the endpoint's standard `/v1/models` returns for the app's key. Which models that is, is set up on the gateway side, so the dropdown shows every one of them, unfiltered (settled 2026-12-16, phase 3a; before, non-chat models were to be left out).
- **Tokens only.** Counters and caps are in tokens, from each response's `usage`. No prices or money in the app: money is capped in the gateway or provider account (for the owner, the LiteLLM key's budget). **Why:** prices drift and would need upkeep in several places; tokens are exact and provider-neutral.
- **Two kinds of call are counted nowhere and run outside the ceiling** (settled 2026-12-24): *Test model*, and `./causeurs.sh summary`. They belong to no salon, run only when the user asks, and tell what they cost where they were asked for.
- **Prompt order for caching**, least-changing first: ground rules (house rules, guardrails, reply format) → persona, traits and positions → knowledge (documents, free text, knowledge notes) → memory as at wake-up → the salon (topic, goal, mode and its norms, Workspace, running summary) → the conversation → the ending. Knowledge and memory notes written during the session are attached near the end, so the cached start stays valid; at the next wake-up, or when the conversation is cut (below), they move up into their sections (settled 2026-12-22, phase 5): the cut breaks most of the cache anyway. The same holds for an agent's changes to itself (its traits, positions, motivation, assumptions) made mid-salon. A *wake-up* is the salon starting or resuming, or the agent being invited or woken from snooze. Beside a view or a trait the agent has changed stands its history: what it came in with, what it holds now, what moved it (settled 2026-12-27, phase 5b).
- **A prompt only grows at the end** (settled 2026-12-12), so the provider's cache holds from one call to the next:
  - The conversation is appended to, never edited. A reaction is its own entry where it happened, quoting the start of the message it is pinned to (`quote_max_chars`); the browser shows it on the message instead (decision 3). A reaction gets no listen calls and counts in no measure. What the agent reported about a message decides whether its reaction is shown (`rules/reactions.py`): at once when the message names or challenges it, otherwise after a wait that follows the relevance, with `run.reaction_rest` as the wait at relevance 5.
  - Changes to the salon (the Chair leaving or returning, a new topic, goal or mode, an agent invited, snoozed or woken) are entries in the conversation; the salon section keeps describing the salon as it was when the current stretch began, its cast included (the cast settled 2026-12-20, phase 4b). An agent invited late or woken reads the conversation from the stretch's start, like everyone else, and makes no calls to catch up.
  - What changes every call goes in the ending, after the conversation: "you have the floor" or the listen instruction, private notes, the guard's note after a withheld message, the agent's own hand.
  - The conversation is cut in jumps, not one message at a time: past the salon's `conversation_max_tokens` (a salon setting: 3,000, from 2,000 to 8,000; settled 2026-12-22) the older part is dropped in one step, down to half of it, and the salon section is brought up to date. The jump point is the salon's, shared by every agent, and stored with the salon section as it stood then, so it survives a restart; from phase 5 the Rapporteur's summary takes the place of what was dropped, at the end of the salon section. The salon holds the newest summary; each one written is kept in the salon's stream, where the conversation's screen reads it; both are stored in one transaction (settled 2026-12-24). It is written when the conversation is cut, from the old summary and the dropped part, and passes the guard like anything agents will read; if that fails, the old summary stays and the next one covers the gap. A summary that is too long goes back to the Rapporteur once, to be shortened (settled 2026-12-28). A long gap is read a window at a time, so nothing is skipped, except a part whose summary is lost twice because of what came back (too long, cut off, empty, JSON, withheld): it is let go, with a warning. A call that got no answer (a rate limit, a timeout, a failed guard call) does not count: the part is tried again at the next cut (settled 2026-12-24); when the salon stops before the summary is done, nothing is cut. It counts under the salon's cap, and the Rapporteur has no cap of its own. A Rapporteur without a model writes none: the salon starts with a warning (settled 2026-12-22, phase 5). The cache breaks once per jump.
  - A listen call uses the agent's speaking prompt with a listen ending (decision 8), so both share one cache.
- **Use models whose host caches the prompt.** Highly recommended: listening sends the whole prompt for every message heard, and on a host without caching that costs several times more. Pinning a model to one host, which keeps the provider's cache, is gateway configuration, not the app's concern. The counters show cached tokens apart, so the effect can be seen.

### 7. An agent acts through one structured reply

- Each call returns one structured reply (validated JSON): an optional message (with what it quotes), reactions, hand up or down, Whiteboard drawing, memory and knowledge notes, a request to re-read a document, an avatar change, a Workspace file — and its explicit references: whom it @-mentions and what it quotes.
- Each field maps to one action handler. An action, or a tool, is one module in `actions/`: its reply field, its texts, its handler and its Tech switch, registered in one list (decision 15). Adding an action is one module; switching an action off for an agent removes its field from that agent's reply schema and prompt. The per-agent switches in Tech map one to one onto actions.
- **An agent's notes and its changes to itself are two actions** (settled 2026-12-27, phase 5b): notes when it speaks or listens, a change only with a message that is shown. The guard reads a change in the same call as its message. Whether a change is allowed is a rule in `rules/`; a refused one leaves the message standing, and the agent is told. No reply field reaches the user's own text, so the app keeps them apart, not the prompt.
- Real tools that must return a result before the agent speaks (search, later) use native tool calls. The tool interface does not assume every tool is harmless: a tool that runs code a model wrote never runs in the app's process; it needs a sandbox (likely a separate small container), settled when such a tool is built. Re-reading a document does not: the agent asks in its reply and the document is attached to its next call.
- A reply that fails validation gets one repair attempt, if it fits under the salon's cap (its tokens reserved like any call's, decision 17); then the call counts as failed.
- **Why:** one call and one round trip per turn, predictable tokens, and trivially testable — the fake client returns canned replies. Relevance and challenge are judged by the listeners (decisions 8 and 9).

### 8. Agents are independent loops; the beat governs only the floor

- Each awake member (decision 15, kinds) runs its own small async loop with its own state (listening, composing, updating memory, searching…), so several activities run at once and the Side bar shows them truthfully.
- The **beat** is the floor's cycle: the Director decides who speaks; the chosen compose; their messages land.
- **Listening:** each new message triggers a listen call for every awake agent — the same structured reply with speaking switched off — on the agent's own model, at its lowest reasoning effort and at most `listen_max_tokens` (a global setting), with the agent's speaking prompt and a listen ending (decision 6), so one cache serves both, and the listener judges with its knowledge and memory in view. (Settled 2026-12-12; replaces the slim prompt.) The listen reply carries the agent's reports on each new message it heard, one set per message by sequence number (decision 9). Dozing agents make no listen calls; rules wake them (decision 9).
- Under the global ceiling on calls in flight, speaking calls go first and listening calls wait; a guard call runs in its message's slot (decision 6).
- Token counters keep listening and speaking apart.
- **Why:** authenticity — agents that react and raise hands of their own accord, in character. Listening on the agent's own model keeps each agent one mind (its *moved* report comes from the mind that speaks next) and keeps one model's leaning toward agreement from becoming the whole cast's. The shared, cached prompt, lowest reasoning effort and short maximum length keep listening from draining token caps; listening is still most of the calls, and the counters show it apart. (Settled 2026-12-09; replaces the global listening model.)

### 9. The Director

- The Director hands out the floor and judges engagement, in the app's own code: rules, behind one interface (`Director`), so another implementation can join later. No model picks the speaker.
- **Engagement comes from the listeners.** Each awake agent's listen reply (decision 8) carries six reports on each new message, each a fixed choice: **relevance** to the agent's role, expertise and positions (0–10); whether it **challenges** the agent's positions or assumptions; **stance** (agree, disagree, neither); **thread** (answers, forks, repeats, ignores); whether the agent was **moved**; and **tone** (calm, sharp, personal, humiliating, threatening). Relevance and challenge feed engagement; all six feed the salon's state, phases and problems, computed by pure rules (the conversation dynamics spec (`2026-12-09-conversation-dynamics-design.md`)). The agent knows its own role and positions better than an outside judge, and it costs no extra call. The rules weigh these with traits (curiosity, contrarianism) and with Director settings, which can damp an agent's tendency to find everything relevant.
- **Dozing and waking are rules.** Sustained low relevance puts an agent to doze (curiosity slows this). A dozing agent makes no listen calls, so rules wake it: being named or quoted always does; a message that shares words with its role, expertise or positions can (a plain word match; curiosity lowers the bar). High relevance is the "sharpening ears" state.
- **The floor** is phase 1's rules — waiting, intensity, hands, @-mentions, the mode, the penalty for having just spoken — with engagement added: a highly engaged agent ranks higher. Two bonuses look at the reports on the last beat's messages: the **right of reply** (`challenge_bonus`) for an agent that reported being challenged, and the **minority bonus** (`minority_bonus`) for an agent that disagreed when fewer than half the listeners did, raised while the salon agrees too early. Every number is a Director setting, and each mode is a preset of them: no code branches on the mode (principle 4, decision 15).
- **A decision model, later.** Decision models (OpenRouter's Decisions API; LiteLLM's `/v1/systemone`) were the first plan, researched 2026-12-05. Through a LiteLLM gateway that route reaches OpenRouter without the provider settings, so a gateway can neither pin the host nor require zero data retention; the app is built without one. When one is available on acceptable terms, it joins as a judge behind the same interface — engagement for every agent, dozing ones included — with the rules as fallback. For that phase: the model is configuration, never a hard-coded id; only question types every candidate supports (no `box`); its input capped by a setting; no provider routing, no streaming; a refused or missing answer means "not answered", never "no". (Settled 2026-12-05; replaces "the decision model judges, rules decide".)
- **Message labels shrink to the explicit facts:** @-mentions and quotes. Relevance and challenge are judged by the listeners, not by the speaker about its own message.
- Only members are candidates for the floor; the Rapporteur and the auto Chair are not (decision 15, kinds).
- Its inputs are typed facts: traits, time since each agent last spoke, hands, the message labels, @-mentions, the listeners' reports, and the mode's preset.
- **@-mentions follow the mode only**; the salon switches are dropped. The weight per mode is in the dynamics spec: weak in Babylon, strong in Free floor, a rule in Town hall (the named agent speaks next, unless the Chair has given the floor), moderate in Montaigne, and in Chair-led it raises the named agent's hand. The Chair's @-mention weighs like an agent's. A mention counts at every pick until the agent has had its turn after it: the invitation keeps the newest message the agent had read when it last spoke (`turn_seq`), since a message that lands while the agent writes is not yet read. A turn that fails uses the mention up too, so a model that is down cannot hold the floor. Waking from snooze clears older mentions.

### 10. Models with fixed jobs live in global settings

- Each agent has one model of its own, for everything it does: listening, speaking, outbursts, drawing (decision 8). There is no global listening model (dropped 2026-12-09).
- Global settings hold the models that are not an agent's mind: a small **utility model** for small jobs (one-line summaries for salon tiles, titles for saved discussions, summaries of long documents, the cast check, the opinion map) and the **guard model** (decision 6; by default each agent's own model, settled 2026-12-14, phase 2e). The Rapporteur and the auto Chair are built-in agents (decision 15, kinds); their models are in their own Tech, configured in global settings.
- Names are generated from built-in lists of neutral first and last names, not by a model: free, instant, testable, and never "Furious Fred".

### 11. Files, drawings and avatars

- Data folder:
  ```
  data/
    causeurs.db
    agents/<id>/documents/      originals uploaded for an agent
    salons/<id>/workspace/      originals dropped into the Workspace
  ```
  Backing up means the database and these two kinds of folder; nothing else is kept on disk. In the container the data folder is a named volume, and the app's backup command makes the copy (decision 12).
- **Extraction once, on upload:** PDF, Word and PowerPoint become markdown with `markitdown` (only those extras installed), stored in the database; prompts use the markdown, so they stay byte-stable for caching. Images go to the model as images.
- **A visible size budget:** the builder shows each agent's knowledge size in tokens, estimated from text length (no tokenizer dependency), and warns above a limit set in settings. Files added mid-session attach near the end of the prompt, like notes.
- **Safe handling:** file names sanitised, an upload size limit, files served as downloads and never executed.
- **Drawings are data:** avatars and Whiteboard boards are JSON in the database, in a small vocabulary (box, circle, arrow, line, text, simple path; colours). The server renders safe SVG on the fly; model-written SVG is never shown.
- **The Whiteboard evolves:** a salon holds several boards. An agent edits by a list of operations — new board; add, change or remove a shape by id — after seeing the board's current shapes with their ids. Every edit makes a new version; each shape keeps its author. A board can be downloaded as SVG, rendered from the database.
- **Avatars** use the same vocabulary in a small square. Default: the agent's initials on a colour derived from its id, from the design palette.

### 12. The container

- One image on `python:3.11-slim`, dependencies installed with `uv` from the lock file, running as a non-root user. Works on a Raspberry Pi (arm64).
- **Exactly one Uvicorn worker.** The engine lives in the web process; two workers would run two engines on the same salon. A hard rule.
- `docker-compose.yml`, one service: the data folder is the named volume `causeurs-data`, mounted at `/app/data`, in Docker's own folder; settings and secrets from `.env`, required values failing loudly (`${VAR:?set VAR}`), a health check on `/health`, `restart: unless-stopped`. `CAUSEURS_DATA_DIR` is only for running outside Docker (`./causeurs.sh dev`; default `./data`, ignored by Git). (Settled 2026-12-12; before, the container mounted a host folder from `CAUSEURS_DATA_DIR`.) **Why:** it works in any home with only Docker, with no folder to create and no file owner to get right, and backups need no path (below).
- **Backups without stopping the app:** `python -m causeurs.cli.backup`, run inside the container (`docker exec`), writes a consistent copy of the database to stdout, made with SQLite's online backup API from a read-only connection: nothing is stopped, and nothing is written to the live file or its WAL. A home's backup system calls it as it likes, for example over SSH with a key restricted to that one command; that setup belongs to the home, not to the repo. From the phase that stores uploaded originals (decision 11), the backup covers them too, in one stream with the database.
- **A diagnosis of a salon** (settled 2026-12-29): `./causeurs.sh diagnose` prints how a salon went, for whoever tunes the app. `services/diagnosis.py` reads it from what is stored, through the owners' functions and the Salon stream's own lines, and returns facts; the command only lays them out. It works on a copy of the database, calls no model and needs no secret. The script adds the warnings from the container's log, which the database does not hold. A page or an API that shows the same would be another presentation of the same service.
- `causeurs.sh` is the one entry point: start, stop, logs, check (below), loading secrets as below.
- **Works anywhere** (principle 1): no external database, secret store or hostname is required, and facts about one home (its gateway key, team and budget, its paths) stay out of the repo. LiteLLM is recommended in the README, not required; gateway-specific extras are used when present, never assumed. No decision model is needed (decision 9).
- Secrets (model key, entry password, session-signing secret) reach the container only as environment variables. The repo ships `.env.example`; `.env` is gitignored. The control script `causeurs.sh` reads them from `.env` (`SECRETS_SOURCE=env`, the default) or, optionally, from a command the user keeps outside the repo (`SECRETS_SOURCE=command`, `SECRETS_COMMAND=<path>`), which prints `NAME=value` lines — so any secret store can be used without the repo knowing about it. Only the known secret names are accepted from the command. The README presents option A (`.env`) as the default and option B (a command) as optional.
- **On start**, the app migrates the database (decision 16) before the engine starts.
- **Restart:** every salon keeps its state; a salon that was running comes back paused.
- **Logs:** `%(asctime)s - %(levelname)s - %(message)s` with `%Y-%m-%d %H:%M:%S` (e.g. `2026-12-05 01:37:19 - INFO - Salon paused: Ogden and Richards`). No emojis in logs.

### 13. Testing and quality

- **No test calls a real model.** A fake model client returns scripted replies; a fake clock drives time; randomness is seeded. Tests are free and deterministic.
- Four layers:
  1. **Units** — Director rules, engagement thresholds, names, drawing operations, reply validation, token counting, the prompt order (pinned by a test, so caching cannot silently break). The rules are tested on plain facts, without a database.
  2. **Engine simulations** — a scripted salon run for many beats in milliseconds, asserting invariants: no one holds the floor; Chair-led never bursts; caps wind the salon down; the ceiling on calls in flight is never exceeded; agents in a burst see each other's lines next beat.
  3. **Web** — routes, the password gate, toasts in `HX-Trigger`, SSE replay after a reconnect.
  4. **Live smoke tests** — marked `live`, skipped by default; a handful of real calls with tiny caps, run by hand.
- Tools: `pytest`, `pytest-asyncio`, `httpx`; `ruff` (a broad rule set, for linting and formatting) and `mypy` (type checking — the strongest net for an executor model).
- A design-token contrast checker (WCAG 2.1) checks the design profile, with its own tests.
- **One local gate:** `./causeurs.sh check` runs ruff, mypy, shellcheck and pytest; it must be green before every commit. No git hooks and no CI for now (GitHub Actions can be added later; for a public repo it needs no personal token).
- **The structure is pinned by tests** (principle 7): an import test fails when a module imports across the layers' table (decision 15); a prompt test fails when an agent's next prompt does not start with its previous one without its ending, except at a jump (decision 6); a design test fails when the CSS holds a colour, size, spacing or motion value outside the tokens (principle 8).
- **The code rules are tests too** (`tests/test_code_rules.py`; from the architecture check, 2026-12-21): each table is read by its owner only; time and chance are injected; a silenced check gives its reason; every command runs as `python -m`; one Uvicorn worker; raw HTML only where it has been read; and, since the architecture fixes (2026-12-22), a word shown in Python lives in `texts/` (decision 15). Their lists of known breaches are empty: a new breach fails the check.
- Visual checks in a browser stay manual for now.

### 14. Reasoning models

Agents, the Rapporteur and the models with fixed jobs may all run on reasoning models; the app supports them from phase 2 (settled 2026-12-10).

- **The message limit and the call's allowance are two things.** A model's maximum length counts its hidden reasoning too, so a short limit can leave nothing for the message (the phase 1 demo's empty reply may be this). Max length in Tech caps the message the agent writes; every call gets max length plus `reasoning_allowance_tokens` (a global setting), whatever Tech says, because some open-weight models reason whether asked or not. (Settled 2026-12-12.)
- **A message longer than max length is a failed turn** (settled 2026-12-12). Its length is the app's estimate on the message text, so hidden reasoning never counts. Models count tokens loosely, so the check allows `length_slack` (1.5) times the length the prompt asks for (settled 2026-12-14, phase 2e). It is never shown to the salon or to other agents; it is stored in the agent's own stream, marked too long; its tokens are counted; a warning toast names the agent and both lengths ("Fred Faraday skipped a turn: his message was 912 tokens, his max length is 600"), so max length can be tuned. **Why:** cutting it would hide the problem; a failed turn makes it visible.
- **Reasoning is switched as each agent's Tech says:** *model default* (the app sends nothing), *off*, *low*, *medium* or *high*, through the standard request fields. There is no standard way to ask an endpoint whether a model reasons, so the user chooses per agent; open-weight models differ (an effort level, an on/off flag, or always on), and the gateway translates. A model that cannot do what was asked is not an error: the call goes ahead. A model that refuses one reasoning effort is called again without the field, and so is every later call with that effort until the app restarts; another effort is still sent (settled 2026-12-24). One toast names the effort that was refused, which for a listen call may not be the agent's own. Listen calls lower the agent's setting: *off* stays *off*, anything else is sent as *low*, the level reasoning models generally accept. (Settled 2026-12-12.)
- **Reasoning tokens count** toward counters and caps, as the response's `usage` reports them. Each call logs its stop reason (`finish_reason`), to tell a reply cut off by reasoning from a failure.
- **Reasoning text**, where a model returns it, goes into the agent's own stream as private thoughts: never shown to another agent, never sent back in a later prompt.

### 15. Modules, layers and kinds of agent

How the code is split so it can grow (principles 4–6; settled 2026-12-12 in the architecture session). Phase 2a builds it; exact module names inside each package are the plan's.

```
src/causeurs/
  web/        presentation    routes, templates, SSE, toasts
  cli/        presentation    simulate, demo, summary, diagnose
  services/   application     what the Chair and the app can do; the only way in from presentation
  engine/     application     the salon loop, agent loops, calls under the ceiling, the command queue
  actions/    application     one module per action or tool
  rules/      domain          pure functions: floor, engagement, dozing, salon state, phases, problems
  prompts/    domain          the prompt builder and the reply schema, from facts and the actions' specs
  modes/      domain          one preset per mode
  texts/      domain          every text the agents or the user see, except an action's own
  facts/      domain          the plain, frozen records passed between layers
  catalog/    domain          every setting: its limits, default and explanation; overrides into effective values
  store/      infrastructure  the tables, each with one owner; migrations
  llm/        infrastructure  the model client: the call, retries, reasoning fields, usage
  hub, clock and random source, files: infrastructure
  wiring      the composition root: builds the parts and hands them over
```

- **Which layer may import which.** Dependencies point toward the domain:

  | Layer | May import |
  |---|---|
  | Presentation | application, domain (facts, for display), the hub (to subscribe). Never the store, the model client or the engine's insides |
  | Application | domain, infrastructure |
  | Infrastructure | domain only (the fact types) |
  | Domain | nothing outside the domain |

  A test reads the imports and fails on any other (decision 13). One module is exempt: **the composition root** (`wiring`), which builds the store, the model client, the hub, the clock and the services, and hands them to the web app and the commands. Nothing else creates them.
- **The engine is one module per concern** (settled 2026-12-22, the engine split). `context` holds what the parts share about one salon: its facts as they are now, its options, and who is busy. `budget` holds the caps, the reservations and the calls; `guarding` the guard; `measuring` the salon's state and the remarks; `speaking` a turn, an interjection or an outburst; `listening` the listeners, dozing and waking; `summarizing` the Rapporteur's running summary (phase 5a); `tidying` an agent's call to tidy its own notes (phase 5b). `salon_engine` builds them, runs the beat loop, and is the only way in. Speaking and listening need each other and never import each other: the engine hands `speaking` a function that wakes the listeners, and `listening` a function that bursts out. A test holds the imports between the modules (`tests/test_layers.py`), so a new one is a decision.
- **Actions hand the prompt their part as facts.** Each action gives a spec (its reply field, the field's schema and its prompt texts) as a plain record; the prompt builder and the reply schema in `prompts/` take those specs and never import `actions/`. Validating a reply and repairing it once is the application's, with the schema `prompts/` built.
- **Write first, then publish, in the application.** The store writes and returns facts; it never publishes. The engine and the services write through the store, then publish to the hub (hard rule 5).
- **Plain facts across boundaries.** What passes between layers is a frozen, typed record from `facts/`, never a Peewee row or a library's object. `store/` turns rows into facts at its edge; rules and the prompt builder take facts only.
- **Each table has one owner in `store/`, and only `store/` imports Peewee.** Other modules ask the owner through its functions; one owner never queries another's tables. No SQL outside `store/`, and none raw unless Peewee cannot express it. The owners:
  - `agents`: agents and their kinds, Tech, memory and knowledge notes (the user's part and the agent's in columns of their own), documents' extracted text, the evolution log, from which the user's version of a changed field is read (the log is in `store/evolution.py`, its own module because it links to salons; settled 2026-12-16, phase 3a);
  - `salon`: salons, invitations, messages, reactions, salon events, the listeners' reports, the salon's state per message, problem episodes, opinion map frames, token counters;
  - `streams`: each agent's stream and the salon-level entries (decision 4);
  - `settings`: global settings, mode presets, salon settings' defaults, stored as overrides of the code's defaults (settled 2026-12-13);
  - `workspace`: the Workspace's documents and the paths of uploaded originals;
  - `whiteboard`: boards and their versions.
- **Rules and values** (principle 4). The rules are pure, typed functions: facts in, decisions out; no database, no model calls, no clock, no I/O. Every number is a setting with limits and a default (product principle 4). Every text lives in `texts/`, except an action's own texts, which live in its module so a tool stays one piece. That holds for every word a Python module shows, in any layer: the names of states and modes, the lines for changes, titles, messages; the icons and CSS classes beside them stay with the screen. A template's own fixed words (its headings, labels and buttons) stay in the template, their one home (settled 2026-12-21). Each mode is a preset that holds values and names the rules it uses (its floor rule: `score`, `queue` or `chair`; whether bursts, interjections and outbursts are allowed; which problems it acts on); no code branches on which mode it is in. Two plain registries: the actions, and the rules by name. No rules engine and no rule language: plain typed Python, checked by mypy.
- **Every voice that is a model is an agent, of a kind** (settled 2026-12-11; *kind*, because an agent's *role* is its profession, as in the agent builder):
  - **member:** the cast, created by the user;
  - **Rapporteur:** built in, one for all salons, configured in global settings, never created or deleted by the user;
  - **Chair:** the auto-mode Chair, built in the same way, acting only when the human hands it the chair (its behaviour is settled before phase 7).

  Being an agent gives each a model and its Tech, states in the Side bar, its own stream, token counters and authorship. The kind decides the rest: only members are picked for the floor, listen, report, doze and count in the measures; the Rapporteur's remarks (from our own texts, never model-written) are left out of the measures; the auto Chair's messages count as the Chair's. **The human Chair is the only author who is not an agent:** a message is signed by an agent of some kind or by the human Chair. The built-in agents are created once global settings live in the database (phase 2d), with the models set there.

### 16. Migrations

Every phase changes tables, and an installation's data must survive it (settled 2026-12-12).

- Peewee's own migration tool (`playhouse.migrate`): no new dependency. Numbered steps in `store/`, frozen once released, and a table recording the database's version. Step 1 creates the tables from their SQL, frozen as text, so later changes to the table classes never change it; later steps use `playhouse.migrate`.
- On start, before the engine runs: copy the database file as a backup, then apply the missing steps, each in its own transaction. A database newer than the app refuses to start.
- Tests: migrating an empty database gives the same tables as creating them fresh; a step that fails rolls back; running the migrations again changes nothing.
- The history starts at phase 2a. A database with tables but no version table (from phase 1, which held only demo salons) is not migrated: the app refuses to start and names the file, to be moved aside by hand. The app never deletes data on its own.

### 17. Orders to the running engine

How the Chair's moves reach a salon the engine is running (settled 2026-12-12).

- **An engine runs only while its salon runs.** A service owns at most one engine (one running salon, decision 1). Starting or resuming a salon is the service's: it stores the new state, then starts an engine. Pausing, leaving and closing are orders to the running engine; after a pause or a close the engine lets its calls in flight land, then ends. At start-up, after migrating, the app marks any salon that was running as paused, so no engine starts by itself. The web app and the commands (`demo`, `simulate`) drive salons through the same services.
- **Orders, applied between steps.** Services send the running engine typed orders: post, react, pause, leave, return, close, give the floor, set the topic, the goal or the mode, and, from phase 4b, invite, snooze or wake an agent and set the token cap or the agent limit, and, from phase 5a, the conversation's or the summary's length. A closed salon refuses them all, and one that is not running refuses a post and a reaction: nobody would hear. The engine is the only writer of a running salon's state, so a move cannot race a beat in flight and the order of the Chair's moves is kept. The engine applies each order synchronously, between its awaits: in one asyncio event loop nothing else runs meanwhile, so that is the queue, with no queue object and no waiting.
- The service gets the engine's answer at once, so the response's toast says what happened.
- A pause stops new calls at once; calls in flight finish, are counted and land. The engine checks its stop reasons (paused, closed, salon cap; from phase 2b also a budget error) before every call, not only at the start of a beat. The salon cap is checked with reservations (from phase 2e): a call starts only if the tokens spent, the calls in flight and the call itself, each counted at its estimated prompt plus its maximum length, fit under the cap; otherwise the salon pauses at the cap, so the calls in flight can never carry it past.
- A salon that is not running has no engine: its services write through the store directly. The exception, from phase 5c: closing makes model calls, so a salon that has started passes through a *closing* state, in which the one engine runs the ending and no other salon can start (settled 2026-12-22, phase 5).
- **Why:** with one writer, a race cannot happen. Services writing directly while the engine re-reads (phase 1's way) lets two writers overwrite each other.

## To discuss

- How the auto-mode Chair and the Director work together (before phase 7)
