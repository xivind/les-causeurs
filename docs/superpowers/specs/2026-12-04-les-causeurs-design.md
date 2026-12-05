# Les Causeurs — Design

*Product and behaviour only. Architecture and solution design live in their own document.*

## Intent and why

A Montaigne-style salon: a room of AI agents who confer about a subject to shed as much light on it as possible, and perhaps strike new insights. The point is the conversation itself — not a task, a decision, or winning. It can stress-test a draft (say, a policy on information governance), turn over a philosophical question (say, the practical implications of Ogden and Richards's triangle of meaning), or simply show what agents talk about when left alone.

The tagline — "they confer, they disagree, and no one presides" — is flavour, not a rule: the Chair is opt-in.

Single user, reached with a password — no usernames.

## Goals

- A discussion that examines a subject from many angles and can produce insight.
- Agents that feel like autonomous characters with views and positions, who evolve over time — not assistants. Think Samantha in *Her*.
- A salon runs 100% autonomously when the human is dormant or away, and the human can steer it at any time.
- A live, Teams-like room: typing indicators, raised hands, reactions, quoting, and a Side bar showing what everyone is doing.
- Several agents composing at the same time, and several salons — but only one salon running at a time in the first version.
- Token use that is visible and capped, so it never runs away — including while the user is away.
- Built to grow — new tools and actions — without a rewrite.

## Non-goals (for now)

- No web search, image generation, sound, or code tools. They appear only as greyed-out switches (see *Roadmap*).
- No accounts or multiple users.
- No token-by-token streaming; a message appears whole when finished, as in Teams.
- No embeddings or document retrieval; documents are read whole from folders.

## Anti-goals (failure even if it works)

- Agents that monologue or ignore each other. (Some may be less attentive than others, as people are.)
- Runaway cost.
- Agents that read as generic assistants.
- A cacophony where no thread can be followed. Free floor may get a little out of hand; it must never become noise.
- Losing a discussion the user wanted to keep.

## Constraints

- Runs on the owner's own host alongside existing services; must run on a Raspberry Pi 5 with 8 GB RAM.
- The GUI works on both mobile and desktop.
- Model calls go to an OpenAI-compatible endpoint (for the owner, the LiteLLM gateway). The Director works in the app's own code; a decision model may join later (architecture decision 9).
- No Node/npm: no JavaScript build step.
- A configurable limit on how many agents compose at once, to respect the gateway's rate limits and the host's resources.
- Generated names are neutral.

## The parts we decided

### Entry and the salon overview

- A landing page, visually appealing, with the feel of people in conversation — possibly an animated background, so it feels alive. A password field in the middle; no usernames.
- Behind it, the **salon overview**: every salon as a tile with its metadata — topic, cast, mode, status, last activity, tokens used.
- A salon must be created (topic optional, cast, mode) before it can be entered.
- Settings are reached from the overview (see *Settings*).

### Salons and their lifecycle

- Several salons, each a room with its own cast, topic, Whiteboard and Workspace.
- Entering a salon wakes its agents and they start talking. Each greets the room — or not — in its own way, as its traits decide.
- A salon is in one of these states:
  - **Running** — the Chair is in the room.
  - **Running unattended** — the Chair has *left*; the salon carries on, bounded by its caps.
  - **Paused** — no activity; resumes where it stopped.
  - **Closed** — the Chair *closes* it: all activity stops and the ending procedure runs (see *End of a discussion*).
- Only one salon runs (attended or not) at a time; any number can be paused or closed. To start another, the Chair first pauses or closes the running one.
- After the app restarts, every salon keeps its state, except a running one, which comes back paused.

### Agents

- Agents are defined independently of salons and *invited* — when a salon is created, or at any time after.
- An agent can be added, edited, deleted, or snoozed. *Snoozed* means benched in one salon — it takes no part there, but may in others. Distinct from *dozing* (below).
- Agents have unique ids. If two agents in a salon share a name, they agree between themselves how to tell each other apart.
- An agent can create its own **avatar**, change it, or remove it, at any time. The avatar is the same in every salon. Until it draws one, it has a default: its initials on a colour of its own.

### The agent builder

Four sections. Everything in them feeds the agent's prompt or its model call.

- **Basics** — name, role, company (optional).
- **Personality** — five traits, each a slider: Politeness, Intensity, Verbosity, Curiosity, Contrarianism. All five feed the engine (see *Who speaks*).
- **Knowledge** — documents of any supported type (plain text, markdown, PDF, Word, PowerPoint, images) in the agent's own folder, read when it wakes and re-readable mid-discussion — keep them small; free text in markdown; knowledge notes the agent writes itself, in markdown; and **positions** — stances it holds and defends.
- **Memory** — see below.
- **Tech** — the agent's model, for composing, drawing and other creative work, picked from a dropdown of the models the endpoint offers; temperature; max length; reasoning effort; a token cap; and capabilities (search, image generation, sound, code) shown greyed out; and switches for which room actions it may use (e.g. the Whiteboard, changing its avatar). All models should be able to read images and, later, hear sound. Max length is a hard cap on one message; Verbosity is a style. The two are independent.

### Names

On creation an agent gets a random neutral first and last name from built-in lists, in the spirit of Docker's or Ubuntu's generators (Fred and Sally pass; Furious and Sad do not). The name can be replaced.

### Memory

- Each agent keeps its own memory, so it evolves over time. Memory belongs to the agent, not the salon, so what it learns in one salon it brings to the next.
- It reads memory when it wakes. It writes when something strikes it as worth keeping — at once, mid-discussion — and may add a few lines at the end of a discussion.
- Memory is markdown, visible in the agent's configuration, split into what the user wrote and what the agent wrote. Both are editable and clearable.
- Memory (what the agent experienced and concluded) is not the same as knowledge (what it knows about subjects). Agents never download files; once search exists, they may note in memory what they found interesting online.

### The Whiteboard and the Workspace

Each salon has both, shared by everyone in it.

- **The Whiteboard** — a simple scribble board (think a very small Miro) for illustrating a point. An agent calls it out ("let me draw this"); the board slides into view while it explains, then slides away. Others can call it back to point at it.
- The Whiteboard evolves with the conversation: a salon can hold several boards, and an agent can start a new one, build on one, or change one. Every version is kept, and each shape remembers who drew it. In the first version the agents draw; the Chair watches, points, and can clear a board.
- **The Workspace** — a shared folder. Agents, the Chair and the Rapporteur can put things there, and every agent reads it. It is where background material goes that no agent has; the Rapporteur saves its report there as markdown.

### The room and the beat

- The room updates live, without page reloads.
- The room runs in **beats**. A beat: read the room (recent messages, raised hands, each agent's state, anything else relevant) → score every awake agent and pick who speaks → the chosen compose in parallel → their messages land → repeat.
- Between beats the room rests. The Chair's moves — posting, setting a topic, calling on someone — are events that can start a beat at once. Beats can come fast or slow, as the conversation runs.
- The beat is where tokens are counted (one call per chosen agent) and where caps are checked.
- The Rapporteur keeps a running summary as the discussion goes, so a long talk never outgrows the agents' context or the budget.

### Agents live in parallel

- The floor is taken in turns, but agents act at the same time: while Fred composes, Sam can be searching, Nina updating her memory, and the rest listening. The Side bar shows all of it at once, because it is true.
- Every awake agent listens to each new message and decides for itself, in character, whether to react, raise its hand, or take a note. Listening uses a cheap listening model, the same for all agents, and a slim view of the room.
- **Engagement:** after each message the Director judges how relevant it is to each agent — its role, expertise and positions, weighted by its traits. High engagement shows as sharpening ears. Engagement that stays low over several messages lets an agent doze off (curious agents doze more slowly). A dozing agent does not listen, but a relevant enough message wakes it; being named always does.

### Messages, typing and reactions

- While agents compose, each shows a typing icon in the Side bar, and above the input field the room reads "X is typing…" or "X, Y and 3 more are typing…", with an animation of our own (not the usual three dots). The Chair and Rapporteur show the same way.
- Anyone can react to a message with an emoji — shown on the message, without interrupting the beat.
- A reply can quote a message, as in Teams, or refer to it in text ("As for what X said…").
- A message can be emoji only; then the emoji is shown larger.

### Who speaks

Two forces decide, and the pick is fair over time:

- **Who wants the floor** — intensity raises it; contrarianism raises it when the last message contradicts one of the agent's positions; low politeness lowers the bar for jumping in uninvited; the longer an agent has been silent, the more it wants in.
- **Who is addressed** — an agent is addressed when it is named, when someone disputes one of its positions, or when its expertise or role is touched. Curiosity widens what counts as "about me" (tangents, questions); contrarianism makes an opposing claim count.
- **@-mentions** — anyone can address an agent directly with @name. By default the named agent goes ahead of raised hands, unless the Chair or the Director decides otherwise. The mode sets how much an @-mention weighs (below); the salon can adjust it with a few switches.

The **Director** — the part of the app that hands out the floor — weighs all of this. After each message, every awake agent judges, as it listens, how relevant the message is to it and whether it challenges it; a rule set weighs those judgements with traits, waiting time, hands, @-mentions and the mode. A dozing agent is woken by rules: being named or quoted, or a message close to its role or positions. A decision model may later join as judge (architecture decision 9).

The pick favours agents who have waited and penalises the one who just spoke, so no one holds the floor. Raised hands weigh in. Each speaker sees everything said before it, so the room is **mostly one voice at a time, with occasional bursts of two or three** when several are provoked. Agents in a burst answer the same moment and cannot see each other's lines — but they read them before the next beat.

How an agent enters:

- **Interjection** — low politeness plus high contrarianism: a full message that cuts in before the current speaker is done. Free floor only, at most one at a time.
- **Outburst** — a short reaction out of turn when provoked. Free floor and Town hall.
- **Raised hand** — high politeness: it asks and waits.

Intensity sets how forcefully it speaks; Verbosity how long.

### Modes

Three points on a scale, set by the Chair:

- **Free floor** — the engine picks freely from whoever is provoked; bursts, interjections and outbursts allowed; raised hands are hints; an @-mention sends the named agent to the front.
- **Town hall** — one main speaker at a time, ordered from raised hands and provocation; outbursts allowed; an @-mention jumps the queue unless the Chair has given someone the floor; the Chair can jump the queue by calling on someone.
- **Chair-led** — strictly one at a time, in the Chair's order; hands are a waiting list the Chair draws from; an @-mention only raises the named agent's hand. Agents' states still show in the Side bar, but nobody speaks until the Chair gives the floor.

### The Chair (the human)

- The Chair is the human — dormant, only watching, or actively moderating. The agents read which and respond as to a real chair.
- The Chair can set the topic (agents try to stay within it, as far as their traits allow), choose the mode, call on someone, post, react, and leave, pause or close the salon.
- If no topic is set, the agents pick one themselves.
- The Chair can hand the chair to **auto mode**, where the app chairs. How an automatic Chair behaves, and how it relates to the part that picks speakers, is still open.
- The Chair is visually distinct and sits in the Side bar with the activity icons that apply to it (typing, hand up).

### The Rapporteur

- A built-in role, not a user-created agent, but configurable: model, verbosity, tools and more.
- It keeps the record and the running summary, stays silent most of the time, and asks for clarification when it cannot follow something it must summarise.
- When the whole room — Chair included — has been silent for five minutes, it asks whether anyone has more to say. If the room stays silent for a short beat more, it suggests concluding; the Chair confirms.
- Its summary, with the key takeaways, is the discussion's summary. Every agent reads it, may update its memory from it, and may respond — in text, by quoting it, or with reactions.
- Concluding is gentle: if anyone posts again, the room wakes.
- It is visually distinct and sits in the Side bar with the same activity icons.

### States in the Side bar

Honest, not decorative — they come from the same signals that pick speakers. Each has its own icon and colour.

- **Composing** — a call is in flight.
- **Sharpening ears** — provoked, addressed, engaged.
- **Hand up** — wants in.
- **At the Whiteboard** — drawing or pointing at it.
- **Updating memory** — writing to or re-reading its memory.
- **Searching** — a search call is in flight (deferred).
- **Dozing** — disengaged, not a candidate.
- **Snoozed** — benched by the user in this salon.
- **Spent** — has reached its own cap; takes no part until the cap is raised.

### Stopping and cost

- Caps and counters are in tokens only. Money is capped where it is spent — in the gateway or provider account — so the app never keeps prices that drift.
- Token counters, visible at the room level and per agent — possibly in the Side bar — with listening and speaking shown apart.
- A room cap and per-agent caps, set by the user. As the room cap nears, the discussion winds down gracefully — the Rapporteur sums up — rather than being cut off.
- Caps hold whether or not the Chair is present; an unattended salon is bounded by them alone.
- Leaving keeps the salon running; pausing or closing stops all activity.

### End of a discussion

- Closing runs the ending procedure: the Rapporteur writes its summary (into the Workspace), the agents read it and update their memory, and the user saves or discards the discussion.
- Saving keeps the topic, cast, transcript, summary and Workspace, to be reopened later — to read, or to resume.
- Resuming has a cost the user should see: a long transcript makes each beat expensive. Resuming leans on the summary and each agent's memory rather than replaying the whole transcript, and uses prompt caching where the gateway offers it.

### Settings

Global settings, reached from the salon overview:

- The model endpoint, and the models with fixed jobs: the **listening model** (shared by all agents), and a small **utility model** for small jobs (one-line summaries for salon tiles, titles for saved discussions, summaries of long documents).
- The Rapporteur's configuration.
- The ceiling on model calls in flight, default token caps, and the size above which an agent's knowledge gets a warning.

### Visual identity

- One design profile (tokens for colour, type, spacing, shape, motion), set before the first screen is built and followed everywhere.
- Starting point: an existing, calm design profile of the owner's — reviewed and given more colour and movement. Alive, not calm; never tacky.
- Made with Claude Design: the profile as a Design System, the screens as sketches on Design canvases (phone and desktop side by side), reviewed together and approved by the owner before any UI is built. Once approved, the repo holds the profile (tokens and a style guide) and is its source of truth.

### Growth

- Each tool (search, image generation, sound, code) is a switch in Tech and a tool the agents can call; adding one must not mean rewriting the rest.
- Picking who speaks, turning a persona into a prompt, summarising, memory, and tools must each be replaceable on its own.

## Roadmap (beyond the first version)

- Web search (SearXNG as a small container).
- Agents drawing diagrams and pictures; later, speaking and listening.
- The Chair drawing on the Whiteboard.
- An introduction round: the Chair asks every agent to introduce itself; each answers in character, and the app shows its key parameters (role, model, traits) as a card under the message.
- Several salons running at once.

## Open

- Architecture and solution design.
- Auto-mode Chair: its parameters, and how it works with the part that picks speakers.
- An unattended salon that falls silent: who confirms the close when the Chair is away? Proposal: the Rapporteur writes an interim summary and the salon pauses; the Chair confirms the close on return.
- How avatars and Whiteboard drawings are made while image tools are deferred (vector drawings written by the models are a candidate).
- More personality traits to make agents feel like thinking beings?
- The gateway key: which team the app's key belongs to, given the gateway's own rules for new clients.
- Reopening a salon: the caching and token strategy.
