# Les Causeurs — Design

*Product and behaviour only. Architecture and solution design live in their own document.*

## Intent and why

A Montaigne-style salon: AI agents who confer about a subject to shed as much light on it as possible, and perhaps strike new insights. The point is the conversation itself — not a task, a decision, or winning. It can stress-test a draft (say, a policy on information governance), turn over a philosophical question (say, the practical implications of Ogden and Richards's triangle of meaning), or simply show what agents talk about when left alone.

The tagline — "they confer, they disagree, and no one presides" — is flavour, not a rule: the Chair is opt-in.

Single user, reached with a password — no usernames.

## Goals

- A discussion that examines a subject from many angles and can produce insight.
- Agents that feel like autonomous characters with views and positions, who evolve over time — not assistants. Think Samantha in *Her*.
- A salon runs 100% autonomously when the human is dormant or away, and the human can steer it at any time.
- A live, Teams-like salon: typing indicators, raised hands, reactions, quoting, and a Side bar showing what everyone is doing.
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
- A cacophony where no thread can be followed. Free floor may get a little out of hand; it must never become noise. (Babylon sets this aside on purpose.)
- Losing a discussion the user wanted to keep.

## Constraints

- Runs on the owner's own host alongside existing services; must run on a Raspberry Pi 5 with 8 GB RAM.
- The GUI works on both mobile and desktop.
- Model calls go to an OpenAI-compatible endpoint (for the owner, the LiteLLM gateway). The Director works in the app's own code; a decision model may join later (architecture decision 9).
- No Node/npm: no JavaScript build step.
- A configurable limit on how many agents compose at once, to respect the gateway's rate limits and the host's resources.
- Generated names are neutral.

## Principles

The product's own rules, settled with the owner on 2026-12-06. The architecture's principles are in its own document.

1. **Agents are autonomous.** Only the agent itself, through its own reply, or the user changes an agent. The engine, the Director and the Rapporteur never do; the engine only carries out what an agent asked for. Every change is logged. An agent's blueprint can be copied; how it evolved cannot.
2. **Spend is capped outside the app first.** The money cap is the gateway's or provider's budget; the app's token caps are a second layer, and nothing assumes they are the only one. Every model call — speaking, listening, repair attempts, retries, the Rapporteur, utility jobs — carries a maximum length and is counted; a test the user starts by hand belongs to no salon and tells its cost instead. What goes into a prompt is bounded too, since a maximum length caps only the output. A cap counts as working only once a simulation shows it trips.
3. **The Chair is never surprised.** A salon never starts, stops or changes of its own accord without a toast saying why. A failed call skips a turn and the salon carries on; only a budget error — the money is gone — stops the salon.
4. **Behaviour comes from settings that cost nothing to try.** Every number that shapes how the salon behaves is a named setting with limits and a default, tried with `simulate` before it is tried with tokens.

## The parts we decided

### Entry and the salon overview

- A landing page, visually appealing, with the feel of people in conversation — possibly an animated background, so it feels alive. A password field in the middle; no usernames.
- Behind it, the **salon overview**: every salon as a tile with its metadata — topic, cast, mode, status, last activity, tokens used. A salon without a topic gets a title for its tile from the utility model. Archived salons are left out of the overview, in a list of their own.
- A salon must be created (cast and mode; Conversation topic and Conversation goal optional) before it can be entered.
- Settings are reached from the overview (see *Settings*).

### Salons and their lifecycle

- Several salons, each with its own cast, Whiteboard and Workspace.
- **Conversation topic** and **Conversation goal**: both optional. Either can be set when the salon is created, and set or changed by the Chair while it runs; only the Chair sets them. With neither set, the agents talk about whatever they like — sometimes the most interesting salon of all.
- The Chair starts a salon with a button; opening its page does not (settled 2026-12-19, phase 4a). Its agents then wake and start talking. Each greets the salon — or not — in its own way, as its traits decide.
- A salon is in one of these states:
  - **Running** — the Chair is in the salon.
  - **Running unattended** — the Chair has *left*; the salon carries on, bounded by its caps. Leaving is a button: closing the browser tab changes nothing.
  - **Paused** — no activity; resumes where it stopped. Nobody speaks or reacts, the Chair included (settled 2026-12-20, phase 4b); settings and the cast can be changed. The salon's page says why it paused, or that the Chair paused it.
  - **Closing** — the Chair has *closed* it, and the ending procedure runs (see *End of a discussion*). No other salon can start meanwhile (settled 2026-12-22, phase 5).
  - **Closed** — the ending procedure is done and all activity has stopped. A salon that never started closes at once. A closed salon stays in the overview and is kept.
  - **Archived** — a closed salon filed away: out of the overview, read-only. Only a closed salon can be archived; restoring it makes it closed again.
- **Deleting** a salon, after a confirm, removes everything specific to it: transcript, Workspace, boards, streams and counters. What its agents carry stays with them: their memory, and their logged changes (no longer linked to the salon).
- Only one salon runs (attended or not) at a time; any number can be paused or closed. To start another, the Chair first pauses or closes the running one.
- After the app restarts, every salon keeps its state, except a running one, which comes back paused.

### Agents

- Agents are defined independently of salons and *invited* — when a salon is created, or at any time after.
- An agent can be added, edited, deleted, or snoozed. *Snoozed* means benched in one salon — it takes no part there, but may in others. An agent snoozed while it writes finishes that message first. Distinct from *dozing* (below).
- A salon's **agent limit** counts those awake: inviting or waking one past it is refused until the Chair raises it. The Chair can change it, and the token cap, at any time before the salon closes (settled 2026-12-20, phase 4b).
- Agents have unique ids, and unique names too: no two agents share a name, case ignored (settled 2026-12-17, phase 3a). A name is locked while its agent is in a running or paused salon that has started (settled 2026-12-19, phase 4a).
- An agent can create its own **avatar**, change it, or remove it, at any time. The avatar is the same in every salon. Until it draws one, it has a default: its initials on a colour of its own.

### How agents evolve

Agents are autonomous (principle 1): they develop over time, and that development is theirs.

- An agent may change its traits, positions, motivation, assumptions, knowledge notes, memory and, from phase 6, its avatar. Its name, role, company, colour and Tech are the user's to change: an agent's role is what it is, its profession, and no conversation changes that. It changes itself through its own reply, saying why: only when it speaks, never as it listens; the guard checks each change, and a switch in Tech turns them off (settled 2026-12-22, phase 5).
- **To change a view** (positions, motivation, assumptions) it names the message that moved it, and it is shown the view it came in with. **A trait** moves a step at a time, with a wait between changes and only so far from the user's number. Each of these numbers is a global setting (settled 2026-12-27, phase 5b; the memory and change spec, `2026-12-26-memory-and-change-design.md`).
- **What the user wrote is never lost.** The agent's changed version is the one in use; the page shows the user's beside it, and *Undo Nina's changes* brings it back. The agent's notes have fields of their own.
- **The evolution log:** every change, by the agent or by the user, is a stored record: what changed (from and to), who changed it, when, in which salon, and why. The first record is the agent as the user defined it on creation. The log is visible in the agent's configuration.
- **Reset** returns the agent to its first record, as a new record, so no history is lost:
  - **soft** (the default): every field back to the start, and the knowledge notes the agent wrote itself removed; the documents the user uploaded and the agent's memory stay;
  - **hard** (a checkbox): the same, and the agent's own part of its memory is cleared too. The user's part stays, and the log keeps the old text.
- **Duplicate** makes a new agent from another's first record: its blueprint, never its evolution — no memory, no knowledge notes of its own, a fresh evolution log.
- A change made mid-salon takes effect in the agent's next call (architecture decision 6 says where it goes in the prompt).

### Each agent's own stream

- Every agent in a salon has a private stream of what it does: its states, what it said and did, its private thoughts, its judgements as it listens, its tool calls (later), its changes to itself.
- **Private thoughts:** an agent may think before it speaks; the thought is part of its reply, or the model's own reasoning text where it returns one. It goes into the agent's own stream and is never shown to another agent.
- The stream is never part of any other agent's prompt. It feeds the Side bar and the Salon stream (below).

### The agent builder

Five sections. Everything in them feeds the agent's prompt or its model call.

- **Basics** — name, role, company (optional).
- **Personality** — five traits, each a slider: Politeness, Intensity, Verbosity, Curiosity, Contrarianism. All five feed the engine (see *Who speaks*).
- **Knowledge** — documents of any supported type (plain text, markdown, PDF, Word, PowerPoint, images) in the agent's own folder, read when it wakes and re-readable mid-discussion — keep them small; free text in markdown; knowledge notes the agent writes itself, in markdown; **positions** — stances it holds and defends; **motivation** — what drives it, and why it is in the salon; and **assumptions** — what it takes for granted, which a good conversation may bring to light.
- **Memory** — see below.
- **Tech** — the agent's model, for everything it does (listening, speaking, outbursts, drawing), picked from a dropdown of the models the endpoint offers; temperature; max length; reasoning effort; a token cap; and capabilities (search, image generation, sound, code) shown greyed out; and switches for which salon actions it may use (taking notes, changing itself; later the Whiteboard and its avatar). All models should be able to read images and, later, hear sound. Max length is a hard cap on one message: a longer one is not shown, the agent skips its turn, and a toast says so, so the limit can be tuned. Verbosity is a style. The two are independent. On a reasoning model, the call gets a larger allowance for its thinking, so a short message limit never leaves the agent speechless (architecture decision 14). Max length, temperature, reasoning effort and the token cap start as copies of the defaults in global settings; after that they are the agent's own, and each has a reset to default.

### Names

On creation an agent gets a random neutral first and last name from built-in lists, in the spirit of Docker's or Ubuntu's generators (Fred and Sally pass; Furious and Sad do not). The name can be replaced.

### Memory

- Each agent keeps its own memory, so it evolves over time. Memory belongs to the agent, not the salon, so what it learns in one salon it brings to the next.
- It reads memory when it wakes. It writes when something strikes it as worth keeping — at once, mid-discussion. When its notes outgrow a set size it tidies them itself, in one call of its own, and it does so at the end of a discussion too. The old version stays in the evolution log; the user's part is never touched (settled 2026-12-22, phase 5).
- Memory is markdown, visible in the agent's configuration, split into what the user wrote and what the agent wrote. Both are editable and clearable.
- Memory (what the agent experienced and concluded) is not the same as knowledge (what it knows about subjects). The test (settled 2026-12-22, phase 5): would the note make sense to someone who was not there? If yes, it is knowledge; if no, memory. Agents never download files; once search exists, they may note in memory what they found interesting online.

### The Whiteboard and the Workspace

Each salon has both, shared by everyone in it.

- **The Whiteboard** — a simple scribble board (think a very small Miro) for illustrating a point. An agent calls it out ("let me draw this"); the board slides into view while it explains, then slides away. Others can call it back to point at it.
- The Whiteboard evolves with the conversation: a salon can hold several boards, and an agent can start a new one, build on one, or change one. Every version is kept, and each shape remembers who drew it. In the first version the agents draw; the Chair watches, points, and can clear a board.
- **The Workspace** — a shared folder. Agents, the Chair and the Rapporteur can put things there, and every agent reads it. It is where background material goes that no agent has; the Rapporteur saves its report there as markdown.

### The salon and the beat

- The salon updates live, without page reloads.
- The salon runs in **beats**. A beat: take stock of the salon (recent messages, raised hands, each agent's state, anything else relevant) → score every awake agent and pick who speaks → the chosen compose in parallel → their messages land → repeat.
- Between beats the salon rests. The Chair's moves — posting, setting a topic, calling on someone — are events that can start a beat at once. Beats can come fast or slow, as the conversation runs.
- The beat is where tokens are counted (one call per chosen agent) and where caps are checked.
- The Rapporteur keeps a running summary as the discussion goes, so a long talk never outgrows the agents' context or the budget.

### Agents live in parallel

- The floor is taken in turns, but agents act at the same time: while Fred composes, Sam can be searching, Nina updating their memory, and the rest listening. The Side bar shows all of it at once, because it is true.
- Every awake agent listens to each new message and decides for itself, in character, whether to react, raise its hand, or take a note. Listening uses the agent's own model, so each agent is one mind, kept light: its lowest reasoning effort, a short maximum length (a global setting) and a slim view of the salon.
- **Engagement:** as it listens, each agent judges how relevant a new message is to it — its role, positions, motivation and assumptions — and whether it challenges them; the Director weighs those judgements with its traits. It also reports, privately, whether it agrees, whether the message keeps to the thread, whether it was moved, and its tone; these measure the salon as a whole (see *Conversations have an arc*). High engagement shows as sharpening ears. Engagement that stays low over several messages lets an agent doze off (curious agents doze more slowly). A dozing agent does not listen, but a relevant enough message wakes it; being named always does.

### Messages, typing and reactions

- While agents compose, each shows a typing icon in the Side bar, and above the input field the salon shows "X is typing…" or "X, Y and 3 more are typing…", with an animation of our own (not the usual three dots). The Chair and Rapporteur show the same way.
- Anyone can react to a message with any emoji — shown on the message, without interrupting the beat. Not every message earns one: an agent lets a few messages pass between its reactions (a setting), fewer the more a message matters to it, and none when the message names or challenges it (settled 2026-12-20, phase 4b). The agents see a reaction where it happened in the conversation, quoting the start of the message it belongs to.
- A reply can quote a message, as in Teams, or refer to it in text ("As for what X said…").
- A message can be emoji only; then the emoji is shown larger.

### Who speaks

Two forces decide, and the pick is fair over time:

- **Who wants the floor** — intensity raises it; contrarianism raises it when the last message contradicts one of the agent's positions; low politeness lowers the bar for jumping in uninvited; the longer an agent has been silent, the more it wants in.
- **Who is addressed** — an agent is addressed when it is named, when someone disputes one of its positions or assumptions, or when its role or motivation is touched. Curiosity widens what counts as "about me" (tangents, questions); contrarianism makes an opposing claim count.
- **@-mentions** — anyone can address an agent directly with @name. The mode alone sets how much an @-mention weighs (below); the Chair's weighs exactly like an agent's. An @-mention waits until the named agent has had a turn in which it could read it: one that has just spoken, or is writing, answers a little later instead of never (settled 2026-12-20, phase 4b).

The **Director** — the part of the app that hands out the floor — weighs all of this. After each message, every awake agent judges, as it listens, how relevant the message is to it and whether it challenges it; a rule set weighs those judgements with traits, waiting time, hands, @-mentions and the mode, and gives more weight to an agent who was challenged (the right of reply) or who disagrees with the majority. A dozing agent is woken by rules: being named or quoted, or a message that shares words with its role, positions, motivation or assumptions. A decision model may later join as judge (architecture decision 9).

The pick favours agents who have waited and penalises the one who just spoke, so no one holds the floor. Raised hands weigh in. Each speaker sees everything said before it, so the salon is **mostly one voice at a time, with occasional bursts of two or three** when several are provoked (Babylon aside). Agents in a burst answer the same moment and cannot see each other's lines — but they read them before the next beat.

How an agent enters:

- **Interjection** — low politeness plus high contrarianism: a full message that cuts in before the current speaker is done. Babylon (several at once) and Free floor (one at a time).
- **Outburst** — a short reaction out of turn when provoked. Every mode but Chair-led.
- **Raised hand** — high politeness: it asks and waits. The agent raises and lowers its own hand; the mode sets what a hand weighs.

The three are independent: an interjection or an outburst needs no raised hand.

Intensity sets how forcefully it speaks; Verbosity how long.

### Modes

Five points from chaos to the most order, set by the Chair and changeable while the salon runs (the change takes effect at the next beat, and the agents see it). Each mode is a **preset in global settings**: its Director settings and its prompt norms. A salon only chooses a mode; it never changes one, and editing a mode changes it for every salon that uses it. The modes differ along two lines, not one: how turns are structured, and how strictly the thread is kept. The details, mode by mode, are in the conversation dynamics spec (`2026-12-09-conversation-dynamics-design.md`).

- **Babylon** — everyone talks: big bursts, several interjections at once; hands and @-mentions weigh little. The topic and goal are there for whoever wants them, and personal jabs are allowed. Chaos, on purpose.
- **Free floor** — the engine picks freely from whoever is provoked; bursts of up to three, one interjection at a time, outbursts; raised hands are hints; an @-mention all but ensures the named agent speaks next, or soon after when it has just spoken.
- **Town hall** — one main speaker at a time, in a fixed order: an @-mention first, then the earliest raised hand, then the highest score; a floor the Chair has given beats all three. Outbursts allowed, no interjections.
- **Montaigne** — conversation in its purest form, as Michel de Montaigne described it in *Of the art of conference* (*Essais* III.8): no chair, the salon governs itself. Frank and in good faith — contradiction welcomed, the thread followed, conceding honourable, reasons over rank — rather than merely polite. One voice at a time, a strong right of reply, quick repartees; no hand queue, no interjections. It aims at a good hunt, not a verdict. Its twelve rules, derived from the essay, are in the dynamics spec.
- **Chair-led** — strictly one at a time, in the Chair's order; hands are a waiting list the Chair draws from; an @-mention raises the named agent's hand, which the agent may lower to decline. Agents' states still show in the Side bar, but nobody speaks until the Chair gives the floor.

**House rules, every mode:** never agree just to be agreeable; if you disagree, say so. The mode sets the salon's norms; traits set each agent's manner within them.

### The Chair (the human)

- The Chair is the human — dormant, only watching, or actively moderating. The agents read which and respond as to a real chair.
- The Chair can set or change the Conversation topic and the Conversation goal (agents try to stay within them, as far as their traits and the mode allow), choose the mode, post, react, and leave, pause or close the salon. Only in Town hall (calling on someone) and Chair-led (giving the floor) does the Chair decide who speaks; in every mode its @-mention weighs like an agent's.
- With no topic set, the agents talk about whatever they like; they do not set the topic themselves.
- The Chair can hand the chair to **auto mode**, where the Chair agent, built in like the Rapporteur, takes the chair until the human takes it back. How it behaves, and how it relates to the part that picks speakers, is still open.
- The Chair is visually distinct and sits in the Side bar with the activity icons that apply to it (typing, hand up).

### The Rapporteur

- A built-in agent, not created by the user, but configurable in global settings: its model, its reasoning effort and the length of its summary; no traits and no tools (settled 2026-12-22, phase 5). It takes no part in the floor and its remarks count in no measure (architecture decision 15).
- It keeps the record and the running summary, and stays silent most of the time. It asks no questions about what it cannot follow: its summary names what is unclear or still open. It writes with the little markdown messages allow, uses no emoji and never reacts (settled 2026-12-22, phase 5). The running summary can be read on the salon dashboard.
- When the whole salon — Chair included — has been silent for five minutes, or for three beats in a row (an agent that passes still costs a call), it asks whether anyone has more to say. If the salon stays silent, it writes an interim summary and suggests concluding, and the salon pauses; the Chair then closes or resumes it. The rule is the same whether the Chair is there or away (settled 2026-12-22, phase 5).
- When the salon is stuck — agreeing too early, circling, scattering, or past its mode's Glasl ceiling — it makes a short **remark** to the whole salon, an observation rather than an order, from our own texts (never model-written). In some modes it also remarks once at the midpoint. Remarks are visible to everyone; the engine never steers in secret (the dynamics spec).
- Its summary is not a blunt digest: it condenses, and singles out the findings and highlights.
- Its summary is the discussion's summary. Every agent reads the final one, updates its memory from it and may react to it, but writes no message, or the ending would become a new conversation (settled 2026-12-22, phase 5).
- Concluding is gentle: the Chair can resume a salon that paused after a silence.
- It is visually distinct and sits in the Side bar with the same activity icons.

### States in the Side bar

Honest, not decorative — they come from the same signals that pick speakers. Each has its own icon and colour.

- **Composing** — a call is in flight.
- **Sharpening ears** — provoked, addressed, engaged.
- **Hand up** — wants in.
- **At the Whiteboard** — drawing or pointing at it.
- **Updating memory** — tidying its notes, the only part that takes time. A note or a change shows as a mark by the agent's name until its next message.
- **Searching** — a search call is in flight (deferred).
- **Dozing** — disengaged, not a candidate.
- **Snoozed** — benched by the user in this salon.
- **Spent** — has reached its own cap; takes no part until the cap is raised. The screen says *Cap reached*.

### The salon dashboard

A panel that slides in and out of the salon, for the user only — never shown to agents. Two views:

- **Map and statistics** — figures about the salon and the conversation (from the database), and an **opinion map**: where the agents stand relative to each other — scattered, clustered, with outliers, or all alike. Every so many messages, one call on the utility model names two axes (each a pair of opposite poles) and places every agent on them. The axes stay put unless a new split clearly explains more, so the map does not jump; agents' movement over time shows the conversation's arc. The chart is drawn by our own code; its calls are counted like any other.
- **Salon stream** — every agent's own stream merged in time order, with the salon's status (the arc's phase, its heat): "John Tanaka raised a hand.", "Nina Berg sent a message.", "Fred Faraday updated their memory.", "You changed Sally Suede's politeness from 1 to 5.". Each line is written from the app's own templates and names what happened, never its content, so the stream does not flood and never shows model text unescaped.

The Side bar stays the friendlier, at-a-glance view of the same states.

### Conversations have an arc

A good conversation is not flat: it warms up, gains or loses intensity, escalates or reconciles — depending on the mode. Nor does it start in agreement, and language models agree far too easily. How a salon behaves as a conversation is settled in the conversation dynamics spec (`2026-12-09-conversation-dynamics-design.md`), with its sources. In short:

- No script of phases. The salon's phase (Opening, Exploring, Debate, Converging, Settling), its heat and its disagreement are measured from what the listeners report, and shown to the user; nothing acts on heat.
- The engine acts only when the salon is stuck — agreeing too early, circling, scattering, or past the mode's ceiling on Glasl's stages of escalation — and only through the Rapporteur's remarks, after some patience, visible to all.
- It never tells an agent what to say or think, and never appoints a devil's advocate; it gives more weight to an agent who genuinely disagrees.
- When a salon is first started, a cast whose positions sit too close together gets the Chair a warning.

It draws on Bales, Tuckman, Gersick, Janis, Sunstein, Moscovici, Nemeth and Glasl, and on research into how language models agree. The dialectic's triad — thesis, antithesis, synthesis — is Fichte's wording, popularised by Chalybäus as Hegel's; Hegel did not use it (Mueller, 1958). Ideas are paraphrased in our own words; quotations of Montaigne come only from public-domain translations.

### Guardrails

Hard limits that hold in every mode, Babylon included, and at any Glasl ceiling: no hate, no sexual content, no threats or incitement against real people or groups, nothing about real private individuals, no dangerous instructions. They stop an act, not a subject: a salon may discuss slurs, it may not use them. The rules are in every agent's prompt, and a guard model checks each message before anyone sees it, failing closed: a withheld message never enters the salon, and the Chair gets a toast. Each category can be switched off only with a confirmation. Details in the dynamics spec.

### Stopping and cost

- Use models whose host caches the prompt: highly recommended. Every agent listens to every message with its whole prompt, and on a host that caches, most of that prompt is read from the cache, far cheaper. The counters show cached tokens apart.
- Caps and counters are in tokens only. Money is capped where it is spent — in the gateway or provider account — so the app never keeps prices that drift.
- Token counters, visible at the salon level and per agent — possibly in the Side bar — with listening and speaking shown apart.
- Every salon has a cap — a salon setting with a global default, which cannot be turned off — and every agent a cap of its own. As the salon cap nears, the discussion winds down gracefully — the Rapporteur sums up and the salon pauses — rather than being cut off. It begins when what is left just covers the ending, estimated from the cast and at most a quarter of the cap; raising the cap ends it (settled 2026-12-22, phase 5).
- Caps hold whether or not the Chair is present; an unattended salon is bounded by them alone.
- Leaving keeps the salon running; pausing or closing stops all activity.

### End of a discussion

- Closing runs the ending procedure: the Rapporteur writes its final summary, its last message in the salon, and the agents read it and update their memory. Once the Workspace exists (phase 6), a copy goes there (settled 2026-12-22, phase 5).
- The app, not the Rapporteur, exports the **complete transcript**, built from the database at each download and never stored: everything that was said or done in the salon, in order — not the agents' private streams. A model could drop or smooth things; code does not. It is there to look things up and to diagnose.
- A closed salon is kept — topic, goal, cast, transcript, summary and Workspace — to be reopened later, to read or to resume. Archiving and deleting are separate steps (see *Salons and their lifecycle*).
- Resuming has a cost the user should see: a long transcript makes each beat expensive. Resuming leans on the summary and each agent's memory rather than replaying the whole transcript, and uses prompt caching where the gateway offers it. A reopened salon is paused; its prompts start from the final summary and the last part of the conversation, and its page shows the estimated tokens a message before it is resumed (settled 2026-12-22, phase 5).

### Settings

Three levels:

1. **Global settings**, reached from the salon overview, hold everything:
   - The model endpoint, and the models with fixed jobs: a small **utility model** for small jobs (one-line summaries for salon tiles, titles for saved discussions, summaries of long documents; it joins the settings in phase 5, which first uses it), and the **guard model** (by default each agent's own model), with its temperature (0 by default, so that the same message should get the same verdict). There is no shared listening model: each agent listens with its own.
   - The Rapporteur's configuration: its model, temperature and reasoning effort.
   - How agents remember and change: the memory size, how long a view may become, the trait step, the wait between trait changes and the trait reach.
   - The ceiling on model calls in flight, the maximum length of a listen call, the allowance for reasoning, and the size above which an agent's knowledge gets a warning.
   - **Agent defaults:** model (none at first), max length, temperature, reasoning effort and the token cap. A new agent gets a copy; changing a default changes no existing agent (product principle 1).
   - **The five modes**, each a preset showing every setting with a one-line explanation. The floor settings (who speaks) are editable, with limits, defaults and a reset; the arc settings are shown read-only, except the Glasl ceiling (a value above 5 needs a confirmation) and patience.
   - **The guardrails:** a switch per category, on by default; turning one off needs a confirmation.
2. **Salon settings** have a global default and may be overridden per salon: the Workspace on or off, the maximum number of agents, the caps, how much conversation the agents read word for word, and how long the summary may be. A cast takes at least two agents (a conversation needs two) and at most the maximum number; building a cast shows that each added agent means more listen calls per message.
3. **Agent settings** are the whole agent (see *The agent builder*).

### Visual identity

- One design profile (tokens for colour, type, spacing, shape, motion), set before the first screen is built and followed everywhere.
- Starting point: an existing, calm design profile of the owner's — reviewed and given more colour and movement. Alive, not calm; never tacky.
- Made with Claude Design: the profile as a Design System, the screens as sketches on Design canvases (phone and desktop side by side), reviewed together and approved by the owner before any UI is built. Once approved, the repo holds the profile (tokens and a style guide) and is its source of truth.

### Growth

- Each tool (search, image generation, sound, code) is a switch in Tech and a tool the agents can call; adding one must not mean rewriting the rest.
- Picking who speaks, turning a persona into a prompt, summarising, memory, and tools must each be replaceable on its own.
- Three kinds of change must stay quick and safe (owner, 2026-12-10): tweaking how the salon behaves; giving the agents more tools, such as web search and tools that work on the Workspace's files; and new modes, including modes whose aim is to produce something or solve a problem rather than only to discuss, with the Whiteboard and the Workspace holding the result.

## Roadmap (beyond the first version)

- Web search (SearXNG as a small container).
- Agents drawing diagrams and pictures; later, speaking and listening.
- The Chair drawing on the Whiteboard.
- An introduction round: the Chair asks every agent to introduce itself; each answers in character, and the app shows its key parameters (role, model, traits) as a card under the message.
- Several salons running at once.
- Modes that produce or solve: the Conversation goal becomes a result to deliver (a document in the Workspace, a board), and the salon is done when it is delivered. What counts as a problem changes with the aim.
- Tools that process data in the Workspace. A tool that runs code a model wrote needs a sandbox, never the app's own process.

## Open

- Architecture and solution design.
- Auto-mode Chair: its parameters, and how it works with the part that picks speakers.
- How avatars and Whiteboard drawings are made while image tools are deferred (vector drawings written by the models are a candidate).
- More personality traits to make agents feel like thinking beings? *Openness* is on the watchlist, looked at after phase 5b's demo (roadmap).
- The gateway key: which team the app's key belongs to, given the gateway's own rules for new clients.
