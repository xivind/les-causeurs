# Les Causeurs — Memory and change

*How an agent remembers, and how it changes itself: phase 5b. Discussed with the owner on 2026-12-25 and 2026-12-26; approved by the owner on 2026-12-27. The design (`2026-12-04-les-causeurs-design.md`) says what the product does; the architecture (`2026-12-05-les-causeurs-architecture.md`) how it is built. What this spec changed in either is listed at the end.*

## Intent and why

Agents become someone over time. They remember each other from salon to salon, and sometimes they really change their minds. The user can always see what changed, when and why, and can take it back.

The danger is that agents change too easily, not too seldom, and end up all alike:

- Models that debate move toward consensus by themselves, also on sensitive topics (Reza, 2025).
- They conform under what looks like peer pressure, and do not always keep their personas and opinions. Telling them to argue for their opinions made this worse, not better (Baltaji et al., 2024).
- In the Generative Agents town, one agent rarely said no to the others' ideas, and "over time, the interests of others shaped her own interests" (Park et al., 2023).

Our own runs show the other side: in the demos up to phase 2f, no listener ever reported being moved. So a change must be possible and easy to make, but it must rest on something.

## Goals

- An agent notes what it wants to keep at once, and brings it to its next salon.
- An agent can change its views and its temperament, and says why.
- The user always sees which words are theirs and which are the agent's.
- Memory costs a known, limited number of tokens per call.

## Non-goals

- Searching a large store of memories. The Generative Agents and AI Town do that because their characters live day by day and gather far more than fits a prompt. Our agents take a few notes per salon, so one small, tidied text fits.
- Agents changing their name, role, company, colour or Tech, or anything of another agent's.
- Memory at the end of a discussion. Phase 5c does that, with the tidying built here.
- Drawing conclusions about the salon from a change (its phase, its measures). The listeners' reports stay the only source.
- *Openness* as a sixth trait: looked at after this phase's demo.
- Avatars. An agent will draw and change its own in phase 6, once the drawing vocabulary exists. It then follows the rules here: a change like any other, with a reason, checked by the guard, in the evolution log. Until then it has its initials.

## Anti-goals (failure even if it works)

- A cast that agrees more with every salon, until its agents could be swapped.
- An agent so tied to its starting views that nothing moves it.
- The user's own words overwritten or lost.
- A change the user can only find by searching for it.

## Approaches considered

**What it takes to change a view:**

1. *Name what moved it*: the change points to a message by someone else and gives a reason. Costs almost nothing, but a weak argument can win.
2. *Also show the agent where it started.* A stronger anchor, at the risk of stubbornness.
3. *Limit the number of changes per discussion.* Simple, but blocks a real change as readily as a false one.

**Chosen by the owner: 1 and 2 together.** To avoid stubbornness, the agent reads its start as its history, not as an instruction. The starting view is shown only where it differs from the present one, so it costs nothing until something changes.

**What happens when the memory is full:** drop the oldest notes, take no new ones until the discussion ends, or let the agent tidy. **Chosen by the owner: the agent tidies**, since only it knows what matters to it.

## What is whose

| | The user's | The agent's |
|---|---|---|
| **Documents** (phase 6) | all of it; the agent only reads | nothing |
| **Knowledge** | the text of today; the agent only reads | its own notes, in a field of their own |
| **Memory** | a part of its own; the agent only reads | its own part, in a field of its own |
| **Positions, motivation, assumptions, the five traits** | what the user last wrote, always kept | its changed version, the one in use |

- The app enforces this, not the prompt: a reply has no field that can reach the user's text.
- The user can edit and clear the agent's notes. They stay the agent's notes, and the log says the user edited them.
- Everything stored before this phase is the user's.
- **"What the user last wrote"** is read from the evolution log: the user's latest record for that field, a reset or the creation. It is not stored twice. When the user edits a field the agent has changed, the whole new text becomes the user's.

## Notes

- **When:** at once, in the agent's structured reply, when it speaks and when it listens. At most one note per reply, of one kind, in one short sentence; none is the normal answer. The reply has a single field for it, shaped as the one for a change: with a field for each kind, a model filled both in nearly every reply, and tidied every few seconds (the owner's demo, 2026-12-28).
- **Which:** would the note make sense to someone who was not there? Yes: knowledge. No: memory. A memory note names the people and the subject, since the agent will read it in another salon.
- **The guard does not check notes**: no other agent reads them, and whatever they lead the agent to say is checked as always.
- A note in a reply that is lost, withheld or too long is lost with it.

## Size and tidying

- **Memory size**, 600 tokens by default (about 400 words), from 200 to 2,000. It covers the agent's memory notes and knowledge notes together, never the user's text. One global setting for all agents. With five agents it adds at most about 3,000 tokens per message, one call each, most of it read from the cache where the host caches.
- **When:** right after the note that takes the notes past the size. The note is stored first. The agent takes no turn and hears nothing until it is done, and the next beat waits for it as it waits for a listener. The others hear the latest message meanwhile.
- **What:** one call on the agent's own model, asked not to reason (a model that refuses that reasons as it likes). The agent reads who it is, the user's part of its memory, and its own notes, and writes both fields anew. It is asked to keep what matters to it, draw conclusions rather than only shorten, keep who said what, and drop what is settled or stale. The conclusions are borrowed from the Generative Agents' *reflections*. It is asked for less than half the size, so the next note does not set off another tidying. The length is asked in lines, never as a limit in words: in the owner's demo (2026-12-28) a model spent its whole reply drafting and counting words, and wrote nothing. More room did not cure it, so it is asked not to reason at all.
- **The old text stays in the evolution log.**
- **It counts** under the salon's cap and the agent's own, as speaking. An agent that has reached its cap does not tidy.
- **If it fails** (no answer, not valid, empty, or over the size and no shorter than before), the old notes stay, a toast says so, and the next note sets off a new try.
- **The bound:** a note that would take the notes past the size times *Length slack* (1.5) is not kept, and a toast says so. This only happens when tidying fails, or when a single note is very long. So a prompt stays bounded whatever a model does.
- **If the user edits the notes while the agent tidies them**, the user's text stays and the tidied one is dropped.

## Changing itself

Common to every change:

- Only when the agent speaks (a turn, an interjection or an outburst), never as it listens, and only with a message that is shown. So the salon hears it from the agent.
- At most one change per reply, with a reason in the agent's own words.
- **The guard** reads the change and its reason together with the message, in the same call. If it withholds, neither goes through.
- **A change the app refuses** leaves the message standing. The agent is told why in its next speaking prompt, so it does not believe it has changed. It goes into the agent's own stream, not into a toast.
- A switch in the agent's Tech turns changes off (see *Settings*).

### Views: positions, motivation, assumptions

- The agent **names the message that moved it**, by number. The app checks that it exists in this salon and was written by another agent or the Chair; the Rapporteur's remarks do not count.
- **Positions and assumptions change one line at a time:** revise one, let one go, or add one. The rest stays word for word. Motivation is changed whole.
- **View length**, 300 tokens by default, from 100 to 1,000: how long a field may become through the agent's own changes. Each of the three fields has this room to itself, apart from the others and from the memory size. A field the user has written longer can only be shortened by the agent; a motivation, which is changed whole, to within the limit at once. The reason for a change has the same limit, since it stands in the agent's prompt for as long as the change does.
- The prompt says that changing one's mind takes an argument, never the company's agreement, and that holding on is as honourable as conceding.

### Temperament: the five traits

- **With a reason but no message:** temperament shifts through experience, not because of one argument. One trait at a time, up or down.
- **Trait step**, 1 by default, from 1 to 5: how far a trait may move in one change.
- **Messages between trait changes**, 10 by default, from 0 to 100: how many of its own messages the agent lets pass after one trait change before the next, whichever trait, counted across salons.
- **Trait reach**, 3 by default, from 1 to 10: how far a trait may move from the user's number. At 10 there is no limit. **Why:** intensity raises an agent's chance of the floor, and low politeness with high contrarianism lets it cut in, so an agent could otherwise creep to 10 and dominate every salon. At 3, a trait at 5 can still cross into another wording of the prompt (they change at 4 and 7).
- When the user moves the slider, the reach counts from the new number. If the reach is lowered, nothing jumps back; the agent can then only move toward the user's number.

## What the agent reads

- **Order:** ground rules → who it is → knowledge (the user's, then its own notes) → **memory (the user's, then its own)** → the salon → the conversation → the ending. The two parts are labelled.
- **Its history:** beside each view that differs from the user's version, what it came in with, what it holds now, and who moved it: *"You came in holding: … Fred Faraday moved you. You now hold: …"* The same for a trait, with its reason. Only the start and the present, not the steps between. More than that must be in its memory, if it found it worth keeping.
- **What is new since it woke** (notes and changes) stands near the end, before "you have the floor", so the cached start stays valid. It moves up into its section when the salon is started or resumed, when the agent is invited or woken from snooze, and when the conversation is cut.
- **The engine uses a change at once:** the next pick and the next wake-up check already count with the new trait or position.
- **An edit by the user** reaches the agent at its next call, as today.
- **The other agents** learn of a change from what the agent says.

## What the user sees

The user only. No agent ever reads any of this.

### The agent's page

- **Memory:** the placeholder becomes two fields, *Memories written by you* and *Memories stored by Nina*, with the tokens used of the memory size. The card is there once the agent has been created.
- **Knowledge:** the agent's own notes in a field under the user's text.
- **A field the agent has changed** says so, and shows the user's version:

```
Positions                                   [Changed by Nina]
  Meaning is settled by use.
  Definitions help, once the use is known.
    You wrote: "Definitions come first."
    Moved by #12, Fred Faraday · Evolution log · Undo Nina's changes

Politeness                                             6
  ----------------o---------
    You set 5 · Evolution log · Undo Nina's changes
```

- **Undo Nina's changes** (the agent's first name) puts the whole field back to what the user last wrote, as a new record by the user. It does not ask first, since nothing is lost.

### The salon page

- **The state *Updating memory*** has its icon before its word, like every other state (`notebook-pen`, plum; fixed in the style guide). It shows while a tidying call runs, and only then: it is the only part that takes time. An agent that dozed off with its note tidies in its sleep, and goes on showing *Dozing*.
- **A mark by the agent's name** after a note or a change: an icon (`sparkles` for a change, `notebook-pen` for a note) and a few words ("Politeness 5 to 6", "Changed a position", "Took a note"), linking to its evolution log. It shows the latest one, and goes when the agent posts its next message after it.

### The Salon stream

One line for each, under *Changes*, and never the text itself:

- "Fred Faraday changed their politeness from 5 to 6."
- "Fred Faraday changed their positions."
- "Fred Faraday updated their stored memories." (a note, or a tidying)
- "Fred Faraday updated their stored knowledge."

### The evolution log

- **Everything is kept as long as the agent exists.** Agents never read it, so it costs no tokens. A tidying is about 5 KB, so a thousand of them are about 5 MB.
- A note is a record of its own. A tidying keeps the text before and after. A change keeps the reason and, for a view, the number and the author of the message, but not its words. This remains when the salon is deleted.
- The page shows the newest 50 records, with *Earlier* for more.

## Reset and duplicate

- **Soft reset:** every field back to the first record, and the agent's knowledge notes removed. Both parts of the memory stay.
- **Hard reset** (a checkbox): also the agent's part of its memory. The user's part stays; it is the user's to clear. The old text can still be read in the log, but the agent has forgotten it.
- **Duplicate** copies the first record only: no notes and no memory, the user's part included.

## Settings

In global settings, each with its limits, default, *Changed* badge and *Reset to default*:

| Setting | Default | Range |
|---|---|---|
| Memory size | 600 tokens | 200 to 2,000 |
| Trait step | 1 | 1 to 5 |
| Messages between trait changes | 10 | 0 to 100 |
| Trait reach | 3 | 1 to 10 |
| View length | 300 tokens | 100 to 1,000 |
| Tidied size (shown, read-only) | 0.4 of the memory size | 0.3 to 0.9 |

Every number that decides how an agent remembers or changes is in this table. What is not a setting: that a reply holds one change and one note (the shape of the reply, as it holds one message), and how many log records a page shows (a constant beside the Salon stream's).

In each agent's Tech, two switches, both on by default, also for the agents that exist today: **Take notes** and **Change itself**. A switch that is off removes the field from the agent's reply and its instructions. What it has already noted or changed stays in use.

## One writer

One agent cannot be in two running salons: only one salon runs at a time, and the next cannot start before the last has finished its calls. Within a salon an agent makes one call at a time, so only the user can write at the same moment. That case is settled under *Size and tidying*.

## The architecture

- **Actions** (decision 7): two modules, taking notes and changing itself, each with its reply field, texts, handler and switch.
- **Rules** (decision 15): whether a change is allowed, and what the user's version and the agent's history are, are pure functions over facts.
- **Owners:** the notes, the switches and the log belong to the `agents` owner. How many messages an agent has written since its last trait change is asked of the `salon` owner.
- **The engine:** tidying is a module of its own beside `summarizing`, so the test that holds the engine's imports changes with it.
- **As at wake-up:** the running engine holds what the agent read when it woke. Nothing of it needs storing, because starting or resuming a salon is a wake-up, and a restart leaves every salon paused.
- **Store first, then publish:** a note or a change and its record are stored in one transaction, then published.
- **Any vendor's model:** plain JSON fields, one repair, no tool calls.
- **Migration:** new columns and record kinds, tried on a real version 11 database.

**Nothing old stays beside the new:**

- The *Not available yet* card for Memory goes, and so do the sentences in the evolution log that no longer hold ("may change anything but its name and its Tech"; a reset puts back "every field").
- A record's author is always given by whoever writes it. The fixed *you* and the empty reason in the store go; no default takes their place.
- The user's version of a field the agent has changed is read from the evolution log. No second column holds a copy of it.
- One path for a change, whoever makes it: the user's edit, the undo, the reset and the agent's own change all go through the same owner and leave the same kind of record.
- No code branches on whether an agent is from before this phase: the migration gives every agent the same fields.

## The demo: what to look at

- Does an agent remember the others in a second salon, and use it without reciting it?
- Does anyone change a view? Is the reason about the argument? Does the same agent still disagree with others?
- After three salons with the same cast: are the views further apart, or closer than they started?
- Does a tidied memory still hold what mattered?
- Tokens per call before and after, and how long the floor waits for a tidying.
- Whether *openness* is needed.

## Left to the plan

- Exact prompt, toast and stream texts; names, signatures and tests.
- Whether a listen reply with notes still fits *Listen length* (400 tokens), found by a spike on a real model.
- Which section of Settings holds the new settings.

## The reviewer's calls

Approved with the spec (the owner, 2026-12-27); the first was reworded after the owner's remark:

1. *Undo Nina's changes* on the button. *Default* already means the app's own value; *your* leaves some users asking whose (the owner, 2026-12-27); *original* would promise the agent's first record, which is what a reset gives, while this gives what the user wrote last.
2. It undoes the whole field, not one line of it: an undo is an edit by the user, and would otherwise make the agent's other lines the user's as well.
3. *View length*, so that positions cannot grow without end.
4. A change goes through only with a message that is shown, and the guard reads both in one call.
5. Two switches, on for the existing agents too.
6. Hard reset leaves the user's part of the memory, and duplicate does not copy it.
7. One memory size for all agents, not one per agent.
8. An agent cannot change its company or its colour.
9. The mark shows for notes too, not only for changes.

Settled after the approval (the owner, 2026-12-27): **an agent cannot change its role either.** The role is what it is, its profession: an argument changes what a teacher thinks, not that they are a teacher. The cast is chosen for its different backgrounds, and roles that drift would make the agents alike. An agent that comes to see itself otherwise can say so in its positions or its memory.

## Changes to the design and the architecture

Applied on 2026-12-27.

- **Design:** *How agents evolve*, *The agent builder*, *Memory*, *States in the Side bar*, *The salon dashboard* and *Settings* say what is settled here in short, and point here. Role, company and colour join name and Tech as what an agent cannot change.
- **Architecture:** decision 6 (what *wake-up* means, the history), decision 7 (the two actions), decision 15 (the engine's new module, what the `agents` owner holds).
- **Style guide:** the mark, and the look of a changed field.

## Sources

- Baltaji, R., Hemmatian, B. and Varshney, L. R. (2024). *Persona Inconstancy in Multi-Agent LLM Collaboration: Conformity, Confabulation, and Impersonation.* arXiv:2405.03862 (abstract read).
- Park, J. S. et al. (2023). *Generative Agents: Interactive Simulacra of Human Behavior.* arXiv:2304.03442 (its sections on reflection and on instruction tuning read).
- Reza, Z. (2025). *The Social Laboratory: A Psychometric Framework for Multi-Agent LLM Evaluation.* arXiv:2510.01295 (abstract read).
