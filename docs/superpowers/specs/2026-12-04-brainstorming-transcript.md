# Les Causeurs — brainstorming transcript, 2026-12-04

*The conversation that produced the design, extracted from the original session export: the user's and the assistant's messages only (no tool calls or reasoning). The design document is the source of truth; this is background.*

## User

Ok, so I have a pretty bold idea here! I would like to create an app where different agents talk to each other, 100% autonomously. I imagine something like this: 1. First you go to a web page that should be visually appealing, giving a vibe of people engaging in conversation. On the middle of the page there is a login, I think we dont need a username, only a password. 2. You then enter the conversation room. The first time you enter you have to configure the agents. You can create as many as you like, all of the should be built on the same template: Basics (Name, role, company if applicable), Personality (different personality traits that will impact how they engage in the conversation, all traits should be possible to grade with a slider. For example politeness, intensity and three more maybe?), Knowledge (the user can either input text directly, maybe in markdown?, or upload documents). Tech (which model to use, the temperature and other model parameters). All of these sections and their attributes will go into the prompt and API-call for the agent. All of these agents must also be possible to change afterwards, to delete and also to add more. It should also be possible to snooze agents, so even though they are defined, they are sleeping and not responding to anything. 2a. When you enter the room the next time, all agents should automatically spin up and start discussing. If no topic is set for the room, they will just pick a random topic and talk about that. 3. The agents should respond to each other and reflect on what the other are saying. Unless the moderator guides the conversation, more of them can submit messages at the same time. 4. However, there should also be possible to have a moderator in the room, lets call it something nice, maybe the chair or something suitable for signalling its about facilitating the discussion. The chair could set a topic, and the agents should try to stay within that topic, but their traits decide to which degree they will be able to do that. 5. I am thinking that the moderator could both have the option to be very relaxed, where the agents talk whenever they feel like, but the moderator could also choose a more strict approach, where each agent need to wait their turn before talking. For this to work we need a kind of a sidebar or something showing which agents are participating in the meeting, and they should have the option to raise their hands, respond with reactions, think a typical teams-meeting. Also, just above the text bar agents that are typing something should have an indication, like in tema, e.f. Lazy Lizard is typing.., or Lazy Lizard, Fearless Fred, Hungry Hank, and three more is typing. That should also be reflected in the navigation sidebar. 6. There should also be a secretary, lets come back to what that role should be called, that will help summarise and try to single out the key takeaways. Typically that role will be active towards the end of the meeting, but be passive otherwise. I already have an LiteLLM gateway with many models available, and I have a runtime environment to run this in. I am thinking maybe that we could run everything in one container, but we can discuss that. Can we brainstorm about this together?

## Assistant

Using brainstorming to work out what you want before we design anything.

Here's your idea back, as I understand it: a web app — a salon of autonomous LLM agents that talk to each other. A password-only door, an agent builder (basics, personality sliders, knowledge, model settings), and the ability to add, edit, snooze and delete agents. A live room with a Teams-like feel: typing indicators, raised hands, reactions, a participant sidebar. An optional **Chair** who sets a topic and can be loose or strict about whose turn it is. A **Secretary** who stays quiet and summarises at the end. LiteLLM supplies the models; it runs in a container.

What I found that bears on it:

- The repo is empty except a README that says *"they confer, they disagree, and no one presides."* That sits oddly with your Chair — worth deciding which wins, or making the Chair opt-in.
- Your existing LiteLLM gateway pins models to zero-data-retention OpenRouter endpoints and has **no embeddings model**. So "upload documents" likely means stuffing text into the prompt (bounded by context) unless we add an embedding route.
- No Node/npm in this environment, so no React/Vite build step. The house style here is FastAPI + Jinja2 + Bootstrap — we can make that look good.
- 100% autonomous agents can talk — and spend — forever. The gateway caps the budget, but the app needs its own stop condition (max turns, idle, or spend).

Before we get to the how, one thing: **why this?** What are you hoping to get out of a room of agents that talk to each other — is it performance/entertainment, a toy for watching multi-agent dynamics, or a tool to actually get a useful discussion out of? That answer changes a lot: whether agents remember past sessions, whether we need transcripts and exports, and how much the conversation engine matters versus the UI.

## User

Great questions! First the name and description: "they confer, they disagree, and no one presides". Thats kind of  a tag line to make it feel catchy, but not necessarily accurate. The idea is based on Michael Montaigne, the art of making conversation. What I wish to achieve is to have a discussion about a topic in order to shed as much light on it as possible, and possibly to come to new insights. The moderatory (human) can opt in, but the agents can also improvise. We need to discuss if the agents can search the internet, that might be a good idea. In any case, this could be use for many different purposes, for example for stress testing a draft on something work related, for example how to deal with information governance, but it could also be used to discuss more philosophical matter, e.g. what is the practical implications of the triangle of thoughts from Ogden and Richards, or it could be used just as a novel excercise, to see what these agents actually talk about if left alone. About stopping the conversation, we need some indications on tokens spent, and maybe a limit there, which should also be visual in the gui, and maybe even displayed pr agent. In any case, when the user / moderator exits, all activity ceases. I think our setup, if done right, would work for all kinds of cases. You might be right that we need embeddings, but it could also be that they could have folders and put documents there and just read them when they wake up. I agree we need to discuss what happens at the end of a conversation. I am leaning towards letting the user save or discard.

## Assistant

Good — that gives me the compass. A Montaigne salon: the point is to turn a subject over from many angles and maybe strike an insight, not to win or finish a task. That means the agents should feel like *characters with views* rather than helpful assistants, and the room should be worth watching even when nobody is steering. The tagline can stay as flavour.

On your open points, here are the calls I'd make so we can keep moving — correct any:

- **Documents as folders, read at wake-up.** I agree, and I'd skip embeddings to start: each agent gets a folder, and at the start of a discussion it reads what's in it. It's bounded by context, so we tell the user to keep files small, and an agent can ask to re-read one mid-discussion.
- **Stopping.** Per-agent and room-level token counters, visible in the GUI, with a cap you set. As the cap nears, the discussion winds down gracefully — the Secretary sums up — rather than being cut off mid-sentence. Leaving the page halts every call.
- **End of a discussion.** Save or discard. Saving stores a *discussion* — topic, cast, transcript, the Secretary's summary — which you can reopen read-only later.

On internet search: yes, feasible, but it needs a backend (SearXNG, Brave, Tavily). Tell me later what you have and we'll wire it in as a tool the agents can call.

One thing the whole design hangs on that I can't settle for you: **is the Chair you, an agent, or both?** I can read your messages two ways. Either the Chair is the *human's seat* — you set the topic, choose loose or strict, and post when you like, with agents talking around you. Or the Chair is an *agent* that facilitates on its own — sets topics, picks who speaks, keeps order — so the room runs 100% autonomously while you watch, and you override when you want. Which did you have in mind?

## User

Great! A few further clarifications: 1. I agree characters with views (and in some cases also positions). Know positions could be a separate attribute under maybe knowledge. 2. We dont have Searxng, but we might be able to spin up such a container. 3. The moderator is definitely human. But the human can be very passive, alsmost dormant, only watching, or moderating actively . The agents should respond to that, just like a regular meeting.

## Assistant

Good — that settles the Chair. So: **the Chair is you.** You can sit dormant and just watch, or lean in — set the topic, tighten the rules, call on someone, drop in a message. Either way the agents read your presence as part of the room, the way people read a quiet chair versus an active one. And agents are characters with views *and positions* — stances they hold and defend — with positions living under Knowledge next to the documents. SearXNG: easy enough to add as a small container in the compose and expose a `search` tool to the agents.

Now the part I most want to get right, because everything hangs off it: **how the room decides who talks.**

Here's the shape I have in mind. The room runs in *beats*. Each beat, the app picks a small set of awake agents and they compose in parallel — so in loose mode you see two or three messages arrive at once, and in strict mode exactly one at a time, either called on by you or taken in turn. Who gets picked depends on your current policy: in loose mode a cheap "director" (a small, fast model call, or just rules) looks at the last exchange and picks whoever is most provoked by it; in strict mode the queue is in your hands. An agent can also **raise its hand** — a marker in its message that says "I want back in" — which the sidebar shows, and which you and the director honour. Underneath, the Secretary keeps a rolling summary so a long talk never blows the context window. And your moves — new topic, tighter rules, calling on someone, posting — are injected as events the agents see and react to.

So the question: in loose mode, do you want the **app to pick the speakers** (a conductor that chooses the most provoked, with raised hands as a strong signal), or do you want the **agents to volunteer** and the app mostly follow them, or something in between? My pick is the conductor — it's cheaper and keeps a coherent thread — but tell me if that feels too managed.

## User

This is really good, in loose mode, lets call it free-soul and in strict model lets call it dictatory, or maybe something a bit more professional? This is super import to get right, since we actually laying the foundation for the group dynamic here.

## Assistant

On names: I'd drop "dictatory" — it reads like an insult, and strict isn't mean, it's just chaired. The real difference is *who decides who speaks*, so I'd name the pair for that: **Free floor** and **Chair-led** — plain, professional, self-explaining. If you want the salon flavour: **Free-for-all** and **Round-table**. My pick is Free floor / Chair-led.

Now the foundation, since I agree this is the heart of it. Two forces decide who speaks:

- **Wanting to speak** — how much an agent wants in, set by its traits (intensity, assertiveness) and by how long since it last spoke; the longer silent, the more it itches to jump in.
- **Being addressed** — how much the last exchange is *about* it: someone named it, disagreed with a position it holds, or touched its expertise. The more it is, the more it jumps in.

Each beat the scheduler scores every awake agent on those two, plus a penalty for having just spoken, plus raised hands — then picks the top one or two (free floor) or the next in your queue (chair-led). A tiny director call can sharpen the pick and nudge the tone: "X was just challenged — let X answer."

The thing that decides whether this feels like a conversation or a row of monologues is **whether the agents see each other**. So the real choice:

- **One voice at a time** — each message sees everything before it: a tight thread that feels real, but slower and less Teams-like.
- **Several at once** — fast and lively, but they all answer the same snapshot and partly talk past each other.

I'd go mostly one-at-a-time, with an occasional **burst** of two or three when several are provoked and hands are up — the way a lively room does overlap. Chair-led is always one, in your order.

Does that match the room you picture — mostly one voice, with bursts of overlap — or do you want many voices at once more of the time?

## User

Your approach sounds perfect!

## Assistant

Glad it lands. Two more shape questions before I sketch screens.

**One salon or several?** You first said "the room" — singular — and *les causeurs* is one salon. But you also said it's for many purposes: a work draft one day, Ogden & Richards another. One cast switching topics would drag your colleagues into a philosophy chat. So I'd let you keep **several salons**, each its own cast and its own room, and move between them. That's my call, cheap to do.

**Do the agents remember?** When you come back tomorrow, should they recall last night — "as you said, Fearless Fred, …" — or start fresh? Fresh is simpler and stops them drifting into a rut. Memory makes them feel like they genuinely know each other, which suits the Montaigne idea. There's a cheap middle path: an agent's folder already holds notes, so at the end of a discussion each writes a few lines to a `memory.md` and reads it at wake-up. No new machinery — it's the folder mechanism again.

I'd take the middle path: fresh unless they've written themselves notes, and you can clear those notes whenever you like. Does that feel right, or do you want them truly stateless each time?

## User

Super good point from you! I totally agree. There should be several salons. And I think these agents should be defined indepedently of the salons, and then invited when the salon is created. They could also be invited when the salon has opened. As for memory, I think your middleway is the right one. That way the kind of automatically evolve, at the same time, its easy to modify their context/memory, since it would be visible in their configuration, both what the user have entetered and what the agent has entered itself. I came to think of a few more things also: We should have a function to automatically generate just random names, something like the way docker creates random names both first- and lastname, og the Ubuntu releases. The auto generated names should be possible to replace of course, and they should be neutral, so Furious Fred or Sad Sally would typically not pass. Also, in the navigation bar it would be great if we could see what the agents are currently up to, for example if they are currently searching the internet, dozing of it the conversation does not feel very engaging or relevant, or sharpening their ears if the conversation triggers them or feels relevant. Lets not go into solution choices yet, but I am thinking htmx or something like that, to make the ux super smooth and real-time, without the need to refreshe the whole page all the time. Also we have to remember cpu and ram usage, this will of course draw on resources, and thats fine, but its just something we need to keep in mind. The sketching I will handle elsewhere, so right now, lets just focus on describing the spec and not miss out anything in this conversation. Two other thing also: for that director you were talking about, who decides who gets to talk, you mentioned rules, could this be a case for decision models? I know LiteLLM (the gateway we use) supports them now. Also, when it comes to the architecture here, we need to think about modularisation, so we can easily improve this product over time, for example we would like to refactor the director, without having to rewrite the whole app. You also mentioned beats, what exactly did you mean by that?

## Assistant

**What I meant by "beats."** A beat is one turn of the engine's wheel. The engine is a loop: (1) read the room — recent messages, raised hands, each agent's state; (2) score every awake agent and pick who speaks; (3) let the chosen ones compose, in parallel, streaming into the room; (4) their messages land, and the loop starts again. One pass of 1→4 is a beat, and it's the unit the director runs once per. In Free floor a beat usually yields one message, sometimes a burst of two or three; in Chair-led it's exactly one, in your order. Between beats the room sits idle, and your own moves — posting, setting a topic, calling on someone — are events that can start a beat at once, the way a cough restarts a lull. Beats also give us two handles: cost (calls per beat × agents chosen) and a clean place to check the token cap each cycle.

**On decision models for the director:** yes, promising. A decision model isn't a prose LLM — it answers a typed question with a choice and probabilities, and "which of these eight agents is most provoked by the last message?" is exactly that shape. It'd likely be cheaper and steadier than a small chat model. Two caveats: your gateway lists none today, so we'd add and test one; and we shouldn't hard-wire it — the director should sit behind a small seam so we can start with plain rules, then swap in a small chat model or a decision model without touching the rest. That's your modularisation point, and the director is the first seam to draw. I'd hold the actual choice for later.

Locking in what you just decided:

- **Several salons.** Agents are defined **independently** of salons and *invited* — at creation or any time after.
- **Memory, the middle path.** Each agent keeps notes; they're per-agent and therefore shared across every salon it's invited to. Visible in its config, split into what *you* wrote and what *it* wrote, both editable, both clearable.
- **Names.** Neutral first + last, generated on creation, replaceable, unique within a salon. Neutral by construction — Fred and Sally pass, Furious and Sad don't.
- **Agent states in the sidebar.** They fall straight out of the scheduler's own signals, so they're honest, not decorative: *composing* (call in flight), *sharpening ears* (provoked), *hand up* (wants in), *searching*, *dozing* (disengaged, not a candidate), *snoozed* (you benched it). Snooze and doze are different things.
- **Real-time, no full refresh.** A requirement, not a solution yet — htmx noted as a candidate.
- **Resource-aware.** CPU/RAM matter; so a cap on concurrent generations in a burst.

Two things I think we haven't settled:

- **If every agent dozes, the room falls silent.** We need a rule: the Chair nudges, one agent stirs to restart, or the discussion is declared over.
- **The Secretary's name.** Since it keeps the record: **le Greffier** (the court clerk who writes everything down), or plainly **the Scribe**.

What have I missed — anything in your head that hasn't made it into this?

## User

Good explanation about beat, I really like that approach. For your question: if every agent dozes for five minutes, the secretary takes the word and concludes the meeting, but the secretary first asks if anyone has something more to say, if not, the meeting is concluded. I was thinking maybe Merovingian, from Matrix, the one who knows all he can know, or is that silly?

## Assistant

I like the closing rule, and I'd sharpen it a touch: after five quiet minutes the Secretary asks "does anyone have anything more?" and waits one short beat; if the room stays silent, it concludes and writes the summary — which is exactly the discussion summary you save. The timer counts silence from *everyone*, and "concluded" is gentle, not final: post again and the room wakes. That covers the case where you're just sitting there reading quietly.

On **Merovingian**: it's charming, and the French connection fits *les causeurs* — but I'd push back on it as the *role* name. The Merovingian is a talkative information broker and an antagonist; the Secretary is a quiet record-keeper who winds things up. A pop-culture proper noun as a role also ages badly and tells a newcomer nothing about what it does. Keep Merovingian as a name you might give one of your *agents* — that'd be a fun persona — but name the role for its job. My pick: **le Greffier** (the court clerk who records proceedings and reads the conclusion). Plain-English runners-up: **the Rapporteur** (prepares the report, as in real assemblies) or **the Scribe**.

Now a gap I don't want to leave: **the personality traits.** You suggested politeness and intensity plus three more. Here's the set I'd wire in, with what each actually changes:

- **Politeness** — how they address others: high = courteous, credits others, hedges; low = blunt, cutting.
- **Intensity** — how forcefully they argue, and how readily they jump in: high = passionate, strong claims; low = measured.
- **Verbosity** — message length: high = long and discursive; low = terse.
- **Curiosity** — appetite for tangents and questions: high = asks, explores, builds on others; low = sticks to its own line.
- **Contrarianism** — willingness to disagree: high = challenges, plays devil's advocate; low = builds consensus, supports.

Intensity and verbosity are the two the *engine* uses directly — who jumps in, and how long the message runs. The other three shape the prompt. Does that set feel right, or would you swap one out — say Formality, for register?

## User

I agree with you then, The Rapporteur, or maybe just Rapporteur is a good name. Good call on the traits, we go with these, but I would say that all of them would have something to say for the engine, for example one being not very polity and very contrary, its likely that agent would interrupt. Do you agree?

## Assistant

Yes — you're right, and I under-sold it. All five should feed the engine, not just two:

- **Who wants the floor:** intensity raises it; contrarianism raises it when the last message contradicts a position the agent holds; low politeness lowers the bar for jumping in uninvited.
- **Who is addressed:** curiosity makes tangents and questions count as "about me"; contrarianism makes an opposing claim count as addressed.
- **How it enters:** low politeness + high contrarianism → it **interjects**, starting while someone else is still talking. High politeness → it raises a hand and waits.
- **Length:** verbosity sets how long it runs.

So your example falls straight out: impolite and contrary → interjects. Two guards keep it sane: interjections are a Free-floor behaviour only (in Chair-led they become a raised hand), and we cap them at one at a time, so the room never turns into a shouting match.

Rapporteur it is: the record-keeper, and the one who closes.

I think the "what" is nearly complete. The last bits on my list: the builder's **Tech** section (temperature plus which other knobs — max length, reasoning effort?) and your **own seat** (do your messages appear as "the Chair" alongside the agents?). Shall I propose those, or is there something else in your head first?

## User

About the Free floor vs. Chair-led, I agree those being the outer ends of a scale, but maybe we should have third option, which is a mix of those two, called Town hall or something like that? As for the tech session, temperature, max lenght and reasoning efforts are good ones, another tech switch could be which tool the agent has, for example searching, creating pictures, sounds mv. We wont implement any of those three right now,  but we can visualise them as greyed out switches or something? That would also mean making the architecture in a way that we can easily add such options later. What do you think, anything more we should add under tech?

## Assistant

**Three modes — yes.** I'd make them presets over a few engine knobs, not three separate engines:

- **Free floor** — the engine picks freely from whoever is provoked; bursts and interjections allowed; raised hands are just hints.
- **Town hall** — one main speaker at a time, but the engine builds the order from raised hands and provocation, and agents may still drop short reactions out of turn; you can jump the queue by calling on someone.
- **Chair-led** — strictly one at a time, in your order; no bursts, no interjections; hands are a waiting list you draw from.

That keeps the scale real, gives the middle its own character, and means changing modes doesn't change the machinery underneath.

**Tech.** Agreed on model, temperature, max length, reasoning effort. I'd group the tools as a **capabilities** list under Tech — search, images, sound, maybe code execution — each a switch, all greyed out for now, each sitting behind a tool seam, so adding one later is just implementing the seam and flipping the switch. Two notes: max length and the Verbosity trait are different things (a hard cap versus a style), so both stay; and I'd add a per-agent **token/spend cap** here, since you wanted spend visible per agent.

For your own seat, my call: your messages appear as **the Chair**, visually distinct from the agents.

One thing to pin down, because it changes scope: you earlier wanted web search via SearXNG, but you've just put searching among the deferred tools. **Is search in the first build, or is it a greyed switch too?**

## User

Good point, search is a greyed out switch too. And also, good call as having the Char as visually distinct, lets do the same for Rapporteur. Although it would mainly be silent, it could be that it something has something to say, for example when closing, and it would be good to clearly see when the Rapporteur is saying something. Both Chair and Rapporteur should appear in the navigation bar, and show the same activity icons as the other when typin.

## Assistant

Locked: all tools greyed for now, search included. And **Chair** and **Rapporteur** both sit in the sidebar with the same activity icons as the agents — visually distinct — so you can see the instant either takes the floor.

I think we now have the whole "what". If anything's still nagging, say now; otherwise the next step is *how* to build it. I'll lay out the real choices, then write the whole thing up as a design doc for you to approve before any code.

Three forks actually matter:

**1. One container or several.**
- *One container*: a single Python app (FastAPI) with SQLite inside, calling your LiteLLM gateway over HTTP. Lowest RAM, one thing to run and back up — matches your "maybe one container".
- *Split*: web container, a separate engine worker, Postgres, SearXNG. Cleaner separation, but three or four things to keep alive — overkill for a single-user app.
My pick: **one container**. (SearXNG is deferred anyway.)

**2. How the page stays live.**
- *htmx + SSE*: the server renders fragments, a stream pushes new messages and status changes, htmx swaps them in. Almost no JavaScript, and it fits the house style (FastAPI + Jinja2 + Bootstrap).
- *WebSocket + a small JS client*: one duplex channel and more control over animation, but more JavaScript to write and maintain.
- *A JS framework*: nicest to build, but needs Node, which this box doesn't have. Dropped.
My pick: **htmx + SSE**, messages appearing whole when finished, with a "composing…" indicator in the meantime — which is how Teams behaves anyway. Token-by-token streaming can come later if we want it.

**3. Where the engine lives.**
- *Inside the web process*, as one async task per open salon: simplest, shares memory, stops when you leave.
- *As a separate worker*: survives web restarts, but needs coordination.
My pick: **inside the process**, with SQLite as the source of truth so a restart loses nothing.

Underneath all of it, the modularisation you asked for: the **Director**, the **Composer** (persona → prompt), the **Summariser**, the **Memory store** and the **Tools** each sit behind a small seam — so the Director can be refactored, rules today and a decision model later, without touching the rest.

Do you want to go my way on all three, or change one?

## User

One question first, if we go with one container, will we be able to handle parallell threads, so that agents can run simultaneously? This is an import requirement.

## Assistant

Yes — and the number of containers has nothing to do with it. Concurrency here comes from the code, not the box.

Almost all the time an agent is "running", it's waiting on the network: the LiteLLM call to OpenRouter takes seconds, during which our process does nothing but wait. Asyncio lets one Python process hold many such waits at once. Three agents composing in one salon, plus three other salons each mid-beat, is just a handful of in-flight HTTP requests on one event loop. One container handles that comfortably — it's I/O concurrency, not CPU concurrency.

The real limits are elsewhere, and we handle them in the app:

- **The gateway.** Your LiteLLM/OpenRouter setup has rate limits and a budget; that caps how many calls can truly fly at once. We'll put a small configurable cap on simultaneous generations — the concurrency limit we already noted — so a twelve-agent salon can't fire twelve requests in one beat and trip a rate limit.
- **SQLite.** Parallel agents all want to append messages, so we'll use WAL mode and funnel writes through one path; they never fight over the file. Writes are tiny and seconds apart, so it's a non-issue.
- **RAM.** Each in-flight call holds its request and response — modest, and bounded by that cap.

If we ever did something CPU-heavy locally — parsing a huge document, say — we'd push just that piece to a thread pool. Nothing in this design needs it.

So: one container, fully parallel, as many salons open at once as you like. Shall I go with my picks on all three forks?

## User

Ok, so what I would like to do now is to compose the design, according to our discussion above, but we do not need to go into architectural choices or solution design at this point. Can you do that?

## Assistant

Here it is — the whole discussion, written up as a design. I've kept it to what and why, with no architecture or solution design, as you asked. (I'm in plan mode, so I can't write it into the repo yet; read it here, and when you're happy I'll save it to `docs/superpowers/specs/2026-12-04-les-causeurs-design.md`.)

---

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
- Built to grow later — new tools, a smarter chair of procedings — without a rewrite.

## Non-goals (for now)

- No web search, image, sound, or code tools. They appear only as greyed-out switches.
- No accounts or multiple users.
- No token-by-token streaming; a message appears whole when finished.
- No embeadings or document retrieval; documents are read from folders.

## Anti-goals (failure even if it works)

- Agents that monologue or ignore each other.
- Runaway cost.
- Agents that read as generic assistants.
- A chaotic cacophany where no thread can be followed.
- Losing a discussion the user wanted to keep.

## Constraints

- Runs on the owner's own host, alongside existing services; must stay light on CPU and RAM.
- Uses the existing LiteLLM gateway for every model call.
- No Node/npm: no JavaScript build step.
- Names are neutral.

## The parts we decided

### Entry

A single landing page, visally appealing, with the feel of people in conversation; a password field in the middle; no usernames. On entry you choose or create a salon.

### Salons and agents

- Several salons. Each is a room with its own cast and its own topic.
- Agents are defined independently of salons. An agent is invited to a salon when it is created, or at any time after.
- An agent can be edited, deleted, added, or snoozed. *Snoozed* means you have benched it — it takes no part. This is distinct from *dozing* (below).

### The agent (builder)

Four sections:

- **Basics** — name, role, company (optional).
- **Personality** — five traits, each a slider: Politeness, Intensety, Verbosity, Curiousity, Contrarianisem. All five feed the engine (see *Who speaks*).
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
- The room runs in **beats**. A beat: read the room (recent messages, raised hands, each agent's state) → score every awake agent and pick who speaks → the chosen ones compose in parrallel → their messages land → the loop begins again.
- Between beates the room rests. The user's own moves — posting, setting a topic, calling on someone — are events that can start a beat at once.

### Who speaks

Two forces decide:

- **Who wants the floor** — intesety raises it; contrarrianisem raises it when the last message controdicts a position the agent holds; low polteness lowers the bar for jumping in uninvited.
- **Who is adressed** — curiosty makes tangents and questions count as "about me"; contrarrianisem makes an opposing clame count as adressed.

How an agent enters: low polteness plus high contrarrianisem → it **interjects**, starting while someone else is still talking. High polteness → it raises a hand and waits. Intesety sets how forcefully; verbosity sets how long it runs. Interjections are a Free-floor behaviour only, and at most one at a time.

### Modes

Three — the two outer ends and a middle:

- **Free floor** — the engine picks freely from whoever is provoked; bursts and interjections allowed; raised hands are hints.
- **Town hall** — one main speaker at a time, but the engine builds the order from hands and provocation, and agents may drop short reactions out of turn; the chair can jump the queue by calling on someone.
- **Chair-led** — strictly one at a time, in the chair's order; no bursts, no interjections; hands are a waiting list the chair draws from.

### The Chair (the human)

- The chair is the human. The human may be dormant, only watching, or actively moderating; the agents read that and respond as they would to a real chair.
- The chair can set the topic (agents try to stay within it, as far as their traits allow), choose the mode, call on someone, and post.
- If no topic is set, the agents pick one themselves.
- The chair is visally distinct and sits in the sidebar with the same activity icons as the agents.

### The Rapporteur

- A built-in role, not a user-created agent. It keeps the record, stays silent most of the time, and sums up.
- When the room has been silent for five minutes, it asks whether anyone has more to say; if not, it concludes the meeting and writes the summary.
- It can speak — at the close, for instance — is visally distinct, and sits in the sidebar with the same activity icons.
- Its summary is the discussion's summary.

### States in the sidebar

Honest, not decorative — they come from the same signals that pick speakers:

- **Composing** — a call is in flight.
- **Sharpening ears** — provoked / adressed.
- **Hand up** — wants in.
- **Searching** — a tool call is in flight (deffered).
- **Dozing** — disengaged, not a candidate.
- **Snoozed** — benched by the user.

### Stopping and cost

- Token and spend counters, visible in the GUI, at the room level and per agent.
- A cap the user sets. As it nears, the discussion winds down gracefully (the Rapporteur sums up) rather than being cut off.
- When the user leaves, all activity stops.

### End of a discussion

The user saves or discards it. Saving stores the discussion — topic, cast, transcript, and the Rapporteur's summary — to be reopened read-only later.

### Growth

- The tools (search, images, sound, code) are deffered but must be easy to add later: each is a switch in Tech and a tool the agents can call.
- The part that picks who speaks, the part that turns a persona into a prompt, the summariser, the memory store, and the tools must each be replaceable without rewriting the rest of the app.

## Open / next

- Architecture and solution design (not covered here).
- The speaker-picker's implementation: rules first; a small model or a decision model later.
- SearXNG and the other tools.
- Final wording of the mode names and the Rapporteur name.

---

Read it and tell me what's wrong or missing. Once you're happy with the what, we add the how, then I'll save the file.

## User

Great stuff! Please write it down and commit. I will read it and modify later, if needed.

## Assistant

I introduced a pile of spelling errors there. Let me rewrite the file cleanly.

## (The session compacted here; its summary is left out, as it repeats the conversation above.)

## Assistant

The design doc is saved and reads cleanly. Let me commit it.

## User

Thanks! I noticed that our session compacted during the write. Can you compare the written document to our entire conversation and make sure we didnt miss anything?

## Assistant

Using brainstorming to check the doc against what we agreed.

One warning up front: the earliest stretch of our talk reaches me only as the compaction summary — detailed, but not the raw turns. The last several turns are verbatim. Within that, here's the diff between the document and what we actually decided, most important first.

**Missing, or thinner than we agreed**

1. **Being addressed is under-specified.** We said an agent counts as addressed when it is **named**, when someone **disagrees with a position it holds**, or when its **expertise/role is touched**. The doc only gives curiosity and contrarianism, generically. I'd restore the three signals — "named" and "expertise" are what keep agents on-thread and stop them ignoring each other.

2. **Nothing stops an agent monologuing.** We agreed the pick favours agents who have **waited** (time since last spoke) and **penalises the one who just spoke**, weights raised hands, and takes **one or two** in Free floor. The doc has no such rule; as written an eager agent could hog the floor — which is one of our anti-goals. I'd add a line.

3. **The typing indicator.** You asked for **"X, Y and 3 more is typing,"** shown in the nav. The doc lists "typing indicators" only as a goal — it doesn't say they're aggregated, or where they show. I'd name the side bar as the place and the aggregation as the behaviour.

4. **Reactions.** You wanted emoji reactions; the doc mentions them once in passing, with no behaviour — who can react, to what, whether agents react to each other. I'd add a short paragraph.

5. **Documents.** We agreed an agent **may re-read its documents mid-discussion** (and keep files small). The doc only says they're read when it wakes.

6. **The closing rule lost its gentleness.** We said the Rapporteur asks "anyone more?", **waits one short beat**, and if the room stays silent concludes — and that conclusion is **gentle: post again and the room wakes**. The doc says "concludes the meeting" with no way back, and reads it as the same thing as saving/ending. I'd separate the Rapporteur's conclusion from your save/discard.

**One requirement not stated**

7. **Concurrency.** You asked whether agents can run simultaneously — yes, and it's a requirement. The doc hints at it ("compose in parallel") but never says several agents, and several salons, run at once. I'd add one line to Goals. (The mechanism — one container, the concurrency cap — is architecture, so I left it out; say if you want it in.)

**Small things**

8. We called out that **max length** (Tech) and **Verbosity** (trait) are different things — the doc doesn't say so.
9. "chair"/"Chair" is inconsistent, and I used "side bar" where you said "navigation bar."

**Genuinely open — your call**

- **Snooze scope.** Per-salon or global? If an agent sits in two salons and you bench it, does it sit out both?
- **The close and the save.** Does the Rapporteur's conclusion prompt save/discard automatically, or is that always your move?

Want me to fold 1–6 (and 8–9) into the doc, plus your answers to the two open ones, then commit?

## User

Yes, please fold in 1-6 and 8-9 into the document, lets use Chair and Rapporteur with capital letters. Also Side bar is better than Navigation bar. We havent discussed, but ux should work on both mobile and desktop. Snooze-scope is definitely per salon. The Rapporteurs closing is a suggestion, but it asks the Chair to confirm. One more thing we should include, a salon can be reopened after its closed, but we need to consider caching and tokens implications when reopening a salon.

## Assistant

I'll fold everything in, then commit. Let me rewrite the document cleanly.

## Assistant

Let me proofread the file carefully, since spelling slipped in last time.

## Assistant

File reads cleanly. Staging and committing.

## Assistant

Done — folded in and committed.

**`e717e15`** — Fold remaining decisions into the Les Causeurs design (`docs/superpowers/specs/2026-12-04-les-causeurs-design.md`, +30/−18)

What changed:

- **1 — Addressed signals.** "Who speaks" now names all three: named, disagreed with a position it holds, or expertise/role touched (curiosity and contrarianism still widen it).
- **2 — No monologue.** Added: the pick favours agents who have **waited** and **penalises the one who just spoke**, raised hands are weighted, one or two in Free floor.
- **3 — Typing indicator.** New "Typing and reactions" section: aggregated in the Side bar — "X, Y and 3 more is typing" — same icons as Chair and Rapporteur.
- **4 — Reactions.** Added: Chair and agents react to each other; shown on the message, no interruption.
- **5 — Documents.** Knowledge now says an agent may re-read mid-discussion, and keep files small.
- **6 — Gentler close.** Rapporteur asks, waits a short beat, then **suggests** concluding — and now, per your new rule, **the Chair confirms**; the close stays gentle (post again wakes the room).
- **8 — Max length vs Verbosity.** Noted they are independent (hard cap vs style).
- **9 — Naming.** Chair and Rapporteur capitalised throughout; "Side bar" used consistently.
- **New:** mobile and desktop (Constraints); concurrency (Goals: several agents and salons at once); **snooze is per salon** (Salons and agents, and the Snoozed state).
- **New — reopening.** "End of a discussion" now says a saved salon can be reopened to read **or to resume**, and flags that resuming sends the growing transcript each beat, so it must lean on the summary and memory and use prompt caching where the gateway offers it. Also added to Open / next as "the caching and token strategy."

I also dropped "final wording of the mode names and the Rapporteur name" from Open / next, since both are now settled.

Read it when you like. If it looks right, the next step is the *how* — the three forks from before — but only when you say so.

## User

Great, did you commit?

## Assistant

Yes. Let me show the evidence rather than just say so.

## Assistant

Yes — committed, and the working tree is clean.

- **`e717e15`** — Fold remaining decisions into the Les Causeurs design (the edits we just discussed)
- **`d5ee95f`** — Add product design for les causeurs (the first version)

Both are local on `main`; I haven't pushed, as usual. Nothing is staged or modified.
