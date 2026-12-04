# Les Causeurs — Design

*Product and behaviour only. Architecture and solution design are deliberately not covered here.*

## Intent and why

A Montaigne-style salon: a room of AI agents who confer about a subject to shed as much light on it as possible, and perhaps strike a new insight. The point is the conversation itself — not a task, a decision, or winning. It should serve to stress-test a draft, to turn over a philosophical question (say, Ogden and Richards's triangle of meaning), or simply to watch what agents say when left alone.

Single user, reached with a password — no usernames.

## Goals

- A discussion that examines a subject from many angles and can produce insight.
- Agents that feel like characters with views and positions, not assistants.
- A room that runs 100% autonomously when the human is dormant, and that the human can steer at any time.
- A live, Teams-like room: typing indicators, raised hands, reactions, and a sidebar showing what everyone is doing.
- Cost that is visible and capped, so it never runs away.
- Built to grow later — new tools, a smarter chair of proceedings — without a rewrite.

## Non-goals (for now)

- No web search, image, sound, or code tools. They appear only as greyed-out switches.
- No accounts or multiple users.
- No token-by-token streaming; a message appears whole when finished.
- No embeddings or document retrieval; documents are read from folders.

## Anti-goals (failure even if it works)

- Agents that monologue or ignore each other.
- Runaway cost.
- Agents that read as generic assistants.
- A chaotic cacophony where no thread can be followed.
- Losing a discussion the user wanted to keep.

## Constraints

- Runs on the owner's own host, alongside existing services; must stay light on CPU and RAM.
- Uses the existing LiteLLM gateway for every model call.
- No Node/npm: no JavaScript build step.
- Names are neutral.

## The parts we decided

### Entry

A single landing page, visually appealing, with the feel of people in conversation; a password field in the middle; no usernames. On entry you choose or create a salon.

### Salons and agents

- Several salons. Each is a room with its own cast and its own topic.
- Agents are defined independently of salons. An agent is invited to a salon when it is created, or at any time after.
- An agent can be edited, deleted, added, or snoozed. *Snoozed* means you have benched it — it takes no part. This is distinct from *dozing* (below).

### The agent (builder)

Four sections:

- **Basics** — name, role, company (optional).
- **Personality** — five traits, each a slider: Politeness, Intensity, Verbosity, Curiosity, Contrarianism. All five feed the engine (see *Who speaks*).
- **Knowledge** — free text, in markdown; documents, kept in the agent's own folder and read when it wakes; positions — stances it holds and defends; and memory (see below).
- **Tech** — model; temperature; max length; reasoning effort; a token/spend cap; and a capabilities list (search, images, sound, code) shown greyed out for now.

### Names

On creation an agent gets a random neutral name, first and last — in the spirit of Docker's or Ubuntu's generators, but neutral (Fred and Sally pass, Furious and Sad do not). The name can be replaced and must be unique within a salon.

### Memory

- Each agent keeps its own memory, so it evolves over time.
- Memory belongs to the agent, not the salon, so it is shared across every salon the agent is invited to.
- At the end of a discussion an agent may write a few lines to its memory; it reads memory when it wakes.
- Memory is visible in the agent's configuration, split into what the user wrote and what the agent wrote. Both are editable and clearable.

### The room and the beat

- The room updates live, without refreshing the page.
- The room runs in **beats**. A beat: read the room (recent messages, raised hands, each agent's state) → score every awake agent and pick who speaks → the chosen ones compose in parallel → their messages land → the loop begins again.
- Between beats the room rests. The user's own moves — posting, setting a topic, calling on someone — are events that can start a beat at once.

### Who speaks

Two forces decide:

- **Who wants the floor** — intensity raises it; contrarianism raises it when the last message contradicts a position the agent holds; low politeness lowers the bar for jumping in uninvited.
- **Who is addressed** — curiosity makes tangents and questions count as "about me"; contrarianism makes an opposing claim count as addressed.

How an agent enters: low politeness plus high contrarianism → it **interjects**, starting while someone else is still talking. High politeness → it raises a hand and waits. Intensity sets how forcefully; verbosity sets how long it runs. Interjections are a Free-floor behaviour only, and at most one at a time.

### Modes

Three — the two outer ends and a middle:

- **Free floor** — the engine picks freely from whoever is provoked; bursts and interjections allowed; raised hands are hints.
- **Town hall** — one main speaker at a time, but the engine builds the order from hands and provocation, and agents may drop short reactions out of turn; the chair can jump the queue by calling on someone.
- **Chair-led** — strictly one at a time, in the chair's order; no bursts, no interjections; hands are a waiting list the chair draws from.

### The Chair (the human)

- The chair is the human. The human may be dormant, only watching, or actively moderating; the agents read that and respond as they would to a real chair.
- The chair can set the topic (agents try to stay within it, as far as their traits allow), choose the mode, call on someone, and post.
- If no topic is set, the agents pick one themselves.
- The chair is visually distinct and sits in the sidebar with the same activity icons as the agents.

### The Rapporteur

- A built-in role, not a user-created agent. It keeps the record, stays silent most of the time, and sums up.
- When the room has been silent for five minutes, it asks whether anyone has more to say; if not, it concludes the meeting and writes the summary.
- It can speak — at the close, for instance — is visually distinct, and sits in the sidebar with the same activity icons.
- Its summary is the discussion's summary.

### States in the sidebar

Honest, not decorative — they come from the same signals that pick speakers:

- **Composing** — a call is in flight.
- **Sharpening ears** — provoked / addressed.
- **Hand up** — wants in.
- **Searching** — a tool call is in flight (deferred).
- **Dozing** — disengaged, not a candidate.
- **Snoozed** — benched by the user.

### Stopping and cost

- Token and spend counters, visible in the GUI, at the room level and per agent.
- A cap the user sets. As it nears, the discussion winds down gracefully (the Rapporteur sums up) rather than being cut off.
- When the user leaves, all activity stops.

### End of a discussion

The user saves or discards it. Saving stores the discussion — topic, cast, transcript, and the Rapporteur's summary — to be reopened read-only later.

### Growth

- The tools (search, images, sound, code) are deferred but must be easy to add later: each is a switch in Tech and a tool the agents can call.
- The part that picks who speaks, the part that turns a persona into a prompt, the summariser, the memory store, and the tools must each be replaceable without rewriting the rest of the app.

## Open / next

- Architecture and solution design (not covered here).
- The speaker-picker's implementation: rules first; a small model or a decision model later.
- SearXNG and the other tools.
- Final wording of the mode names and the Rapporteur name.
