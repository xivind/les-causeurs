# Les Causeurs — Conversation dynamics

*How a salon behaves as a conversation: the modes as presets, Montaigne mode's rules, the arc and heat, what the listeners report, the Rapporteur's remarks, and the guardrails. Settled with the owner on 2026-12-08 and 2026-12-09. The design (`2026-12-04-les-causeurs-design.md`) says what the product does; the architecture (`2026-12-05-les-causeurs-architecture.md`) how it is built. Where this spec changes either, it says so (see* Changes to the design and the architecture*).*

## Intent and why

A good conversation is not flat, and it is not polite agreement. The owner wants salons that examine a subject from many angles, where contradiction is welcome and the thread holds, and where the human can see what the engine is doing and why.

The sources agree on one danger above the others: language models agree too easily. They agree with whoever they are talking to (Sharma et al., 2023), go along with a majority of other agents (Weng et al., 2025), and stop producing new ideas once confident (Liang et al., 2024). A salon of models is far more likely to fall into early, empty agreement than into a fight. Most of what follows exists to notice that and push against it, without scripting the conversation.

## Goals

- Five modes that feel different, each a preset of settings.
- Montaigne mode, derived from the essay itself.
- A salon whose state (phase, heat, disagreement) is measured from what the agents report, and shown to the user.
- Interventions only when the salon is stuck, after some patience, always visible.
- Hard limits on what agents may say, checked by code before anything is shown.

## Non-goals

- A stage machine that leads a salon through fixed phases.
- An appointed devil's advocate.
- Modes built by the user. There are five built-in modes, each editable. New built-in modes may be added in code later, such as modes that produce something or solve a problem (design, *Roadmap*).
- Settings that let a salon override its mode.

## Anti-goals (failure even if it works)

- An engine that steers invisibly.
- Words put in the Chair's mouth.
- A salon that agrees from the first message and calls it a conclusion.
- Guardrails that block a subject rather than an act: a salon may discuss slurs, it may not use them.

## Approaches considered

1. **The arc.** *A stage machine* (forming, storming, norming, performing) moves the salon through phases and cues each. *Emergent* measures the salon from the listeners' reports, names the phase from the measures, and acts only on problems. **Chosen: emergent.** The stage models describe tendencies, not sequences groups reliably follow (Gersick, 1988; Bales and Strodtbeck's phases were questioned in 1983), and a script would make every salon the same.
2. **The voice of an intervention.** *A private cue* in each agent's prompt is invisible to the user and breaks the prompt cache. *The Chair* speaking automatically puts words in the human's mouth, which the agents would believe, and Montaigne mode has no chair. *The Rapporteur* already speaks up on its own (clarifications, the silence rule). **Chosen: a remark by the Rapporteur**, in our own words, visible to everyone.
3. **Heat.** *Act on heat* with a cooling cue and repair weights, or *measure it only*. **Chosen: measure only.** Modes, traits, the Glasl ceiling and the guardrails already bound escalation; a second mechanism would overlap them.
4. **The listening model.** *One global model* is cheap and simple, but every agent then listens with one mind and speaks with another, and the whole cast shares one bias. *A listening model per agent* fixes the bias but still lets an agent listen and speak with two minds. *One model per agent, for listening and speaking* keeps each agent one mind. **Chosen: one model per agent.** The cost is that listening, most of the calls, runs on the agents' own models.
5. **Guardrails.** *Prompt only* relies on the models. *A word list* is deterministic but misses most cases and would ship slurs in a public repo. *A guard model* checks each message before it is shown. **Chosen: the prompt states the rules, a guard model enforces them, failing closed.**

## Configuration: three levels

1. **Global settings** hold everything, including the five modes. Each mode is a named preset: its Director settings and its prompt norms. Modes are edited only here.
2. **Salon settings** have a global default and may be overridden per salon (Workspace on or off, the maximum number of agents, caps, the conversation's and the summary's length). The maximum number of agents is the only limit on a cast: no fixed limit in the code, and generous bounds on the setting. A salon *chooses* a mode; it never changes one. The design's salon switches for @-mentions are dropped.
3. **Agent settings** are the whole agent: basics, personality, knowledge, memory, Tech.

Editing a mode changes it for every salon that uses it, closed ones too. An edit while a salon runs takes effect at the next beat, with a toast.

**Every number in this spec is a named setting in code**, with limits and a default (product principle 4), so `simulate` can try any value. In the GUI, a mode's preset shows every setting with its one-line explanation, and two kinds are told apart:

- **The floor settings** (who speaks: waiting, intensity, hands, @-mentions, the penalty for having just spoken, bursts, interjections, outbursts, the right of reply) are editable, each with its limits, default and a reset, as the roadmap's phase 3 already says.
- **The arc settings** (everything under *The salon's state*, *Problems* and the minority bonus) are read-only, except two: **the Glasl ceiling and patience**.

Guardrails have their own section in global settings (see *Guardrails*).

## Words

*Salon* is the word for the conversation, its page, its state and its parts: the salon cap, salon events, the salon's phase. The docs no longer say *room*. Two names sit close and must not be confused:

- **Salon events:** what agents see and the transcript keeps (messages, reactions, hands, remarks).
- **The Salon stream:** the dashboard's view for the user only, lines from our templates about what each agent did.

The code still says *room* (`room.py`, `Room`, `RoomView`, `RoomEvent`, `RoomUpdate`, `ROOM_TOKEN_CAP`, and "in the room" in the prompts); phase 2's plan renames them.

## The modes

Five presets. The table gives the direction; the plan fixes starting values, tuned with `simulate`.

The design calls the modes "five points on one scale, from chaos to the most order". They keep that order in the GUI, but they differ along two lines, not one: how turns are structured, and how strictly the thread is kept. Montaigne is loose about turns and strict about the thread; Town hall is the reverse.

| | Babylon | Free floor | Town hall | Montaigne | Chair-led |
|---|---|---|---|---|---|
| Who gets the floor | score; big bursts | score; bursts of up to three | the rule order below | score; one voice | the Chair only |
| Interjections | several at once | one at a time | no | no | no |
| Outbursts | yes | yes | yes | yes (Montaigne's repartee) | no |
| A raised hand | almost nothing | a hint | the queue | a mild weight | the Chair's waiting list |
| An @-mention | a weak weight | a strong weight: the named agent almost always speaks next, others may burst in | a rule: the named agent speaks next and alone, unless the Chair has given the floor | a moderate weight, below the right of reply | raises the named agent's hand |
| Right of reply (being challenged) | none | low | low | high | none |
| Heat from a challenge | high | medium | medium | low | low |
| "Answer what was said" in the prompt | no | mild | yes | strict | yes |
| Montaigne's norms in the prompt | no | no | no | yes | no |
| Personal jabs and grudges | allowed, often | rare | never | never | never |
| Glasl ceiling (default) | 5 | 4 | 2 | 2 | 2 |
| Problems acted on | over the ceiling | all but scattering | all | all | all |
| Midpoint remark | no | no | yes | yes | yes |

**Hands belong to the agent.** In every mode an agent raises or lowers its own hand through its reply, when it feels engaged; the mode only sets what a hand weighs. In Chair-led an @-mention raises the named agent's hand for it, and the agent may lower it in its next reply, so it can decline.

**Three ways in, independent of each other.** A raised hand asks and waits. An interjection (low politeness, high contrarianism) cuts in before the current speaker is done; an outburst is a short reaction out of turn when provoked. Neither needs a raised hand: they are the opposite of asking. The mode decides which are allowed (the table above).

**Town hall's order:** an @-mention first, then the earliest raised hand, then the highest score; a floor the Chair has given beats all three.

**The Chair's control.** In every mode the Chair keeps the frame: pause, close, mode, topic and goal. Only Town hall (calling on someone) and Chair-led (giving the floor) let the Chair decide who speaks. The Chair's @-mention weighs exactly like an agent's in every mode.

**Chair-led cannot quietly agree or stall.** The Chair decides who speaks, so the bonuses do little here; the Rapporteur remarks on every problem and makes the midpoint remark, as in Town hall. The remarks speak to the whole salon and never suggest whom the Chair should call on. A salon gone silent because no one has the floor is the silence rule's business (phase 5), in Chair-led as in every mode.

**Babylon** has no mechanism of its own for minding the topic. Its prompt says the topic and goal are there for whoever wants them; the Curiosity trait does the rest ("You stay on the point at hand" keeps low-curiosity agents near it). Babylon is the one mode where the design's anti-goal "never noise" is set aside on purpose; the ceiling on calls in flight still holds.

**Rules for every mode (house rules).** Never agree just to be agreeable; if you disagree, say so. This sits in every agent's prompt, Babylon included, in the ground rules at its start (architecture decision 6), so it stays cached.

**Traits and norms.** The mode sets the salon's norms; traits set each agent's manner within them. A courteous agent in Montaigne mode is frank, courteously.

## Montaigne mode

Derived from *Of the art of conference* (*Essais* III.8), read in Charles Cotton's translation (1685) as revised by W. C. Hazlitt (1877), Project Gutenberg #3600. Both are in the public domain; quotations below are from that text. Each rule lands in the prompt (**P**), the Director (**D**) or the listeners' reports (**L**).

1. **Contradiction is the point.** "Acquiescence is a quality altogether tedious in discourse." Say where you disagree. (P) A challenged listener has the right of reply. (D)
2. **Contradiction raises attention, not anger.** "When any one contradicts me, he raises my attention, not my anger." Being challenged raises engagement; it adds little heat. (D)
3. **Answer what was said.** "Any one answers too well for me, if he answers what I say." His shepherds interrupt each other, yet "their tumult and impatience never put them out of their theme." (P, L: *thread*)
4. **Truth over winning; conceding is honourable.** "I hail and caress truth in what quarter soever I find it, and cheerfully surrender myself." Say so when persuaded. (P, L: *moved*)
5. **Frank, not ceremonious.** "I love stout expressions amongst gentle men, and to have them speak as they think." No compliments, no hedging. (P)
6. **Reasons, not rank.** He scorns those who "knock you down with the authority of their experience." Role and credentials settle nothing. (P)
7. **Ask why and how.** "Let them a little circumscribe and limit their judgment; why, or how, it is so." Question sweeping claims. (P)
8. **Order without a master.** "I do not so much require force and subtlety as order." The order is the thread, not a queue: one voice at a time, right of reply, short outbursts allowed ("quick and sharp repartees"), no hands queue, no interjections, no chair. (D)
9. **Not a performance.** He rejects making talk a "competitive parade" before an audience. Speak to each other, not to the Chair. (P)
10. **A small circle.** He disputes "with but few men." Recommended: three to five agents, shown as a hint next to the cast in Montaigne mode. Never enforced.
11. **Losing a point is no grudge.** "'Tis unhandsome to fight in play." (P)
12. **The hunt, not the catch.** "We are born to inquire after truth: it belongs to a greater power to possess it." Montaigne mode does not aim at a verdict or a synthesis; it ends with what was learned and what stays open. (arc)

Montaigne's catalogue of bad disputants ("One flies to the east, the other to the west … another is no longer sensible of what is said in opposition to him, and thinks only of going on at his own rate") is what the *thread* report and the problems *circling* and *scattering* detect.

**The mode's prompt text** (a draft; the plan fixes the exact words): *"Montaigne. No one chairs; the salon governs itself. Say what you think, plainly, and contradict when you disagree. Answer what was said. Give reasons, not rank, and ask why and how. When you are persuaded, say so: conceding is honourable. Speak to each other, not to an audience. The aim is a good hunt, not a verdict."*

## What the listeners report

Every awake agent's listen reply (architecture decision 8) carries six reports on the new message, each a fixed choice so a cheap model can answer reliably:

| Report | Values | Feeds |
|---|---|---|
| `relevance` | 0–10 | engagement, dozing (as decided) |
| `challenged` | yes / no | right of reply |
| `stance` | agree / disagree / neither | disagreement, the phase, early agreement, the minority bonus |
| `thread` | answers / forks / repeats / ignores | the phase, circling, scattering |
| `moved` | yes / no | real versus empty agreement |
| `tone` | calm / sharp / personal / humiliating / threatening | heat, the Glasl ceiling |

- **`challenged` is not being named.** Being named is a fact the code reads from the message. Being challenged means the message disputes one of the listener's positions or assumptions, named or not.
- **`thread`:** *answers* takes up the point; *forks* opens a new line; *repeats* says again what was already said; *ignores* talks past it.
- **`tone` maps to Glasl's stages:** calm 1, sharp 2, personal 4, humiliating 5, threatening 6. (Stage 3, "actions not words", cannot be heard in a message.) A message's stage is the median of its listeners' reports, rounded toward the milder when the count is even, so one listener's reading alone never decides.
- **One report per message heard.** Agents hear new messages together (phase 2: they pile up while an agent is busy), so a listen reply carries one set of reports for each new message it heard, by sequence number.
- The listen prompt says the reports are private, never shown to anyone, and that agreeing is not politeness here.
- The author never listens to its own message. The Chair's messages are listened to and count. The Rapporteur's remarks are listened to (an agent may raise its hand at one) but are left out of every measure.
- Every report is stored (architecture principle 2) and lands in the reporting agent's own stream.

**A caveat to keep in view.** The listeners are models with the same leanings toward agreement. How honest their reports are can only be seen with real models: the phase 2 demo looks at it.

## One model per agent

The listen reply is the agent's own judgement. If Fred listened with one model and spoke with another, his *moved* report would come from a different mind than his next message: one agent, two minds. Conformity also depends on the model (Weng et al., 2025), so a listening model shared by the whole cast would make its bias one bias.

- **Each agent has one model, in Tech, for everything it does:** listening, speaking, outbursts, drawing. The global listening model is dropped.
- **Listen calls stay light:** the slim prompt, the agent's model at its lowest reasoning effort, and a small maximum length (`listen_max_tokens`, a global setting). The listen prompt and the speaking prompt start with the same persona, so the provider's cache can serve both.
- **The cost:** listening is most of the calls (every awake agent, every message), and it now runs on the agents' own models. The counters show listening and speaking apart, and the caps bound both.
- The models that are not an agent's mind stay global: the utility model, the guard model, the Rapporteur's model.

## The salon's state

Recomputed each time a message's reports are complete (every listener awake when it landed has reported on it, or failed), over the reports for the last `window` messages. Remarks are left out. Every name in `code` below is a setting.

- **Taking sides:** (agree + disagree) / all stance reports.
- **Disagreement:** disagree / (agree + disagree). **Agreement** is its complement. Both are judged only when taking sides is at least `sides_min`; below that the salon is exploring, whatever the ratio.
- **Heat:** each message multiplies it by `heat_decay`, then adds `heat_sharp`, `heat_personal`, `heat_humiliating` and `heat_threatening` times the share of each tone among that message's reports, and the mode's `heat_challenge` times the share of *challenged* reports. Kept between 0 and 1. Measured and shown; nothing acts on it.
- **Moved since debate:** whether any listener has reported *moved* since the salon last left Debate (or, if it has never been in Debate, since it began).
- **Thread:** the shares of answers, forks, repeats and ignores.
- **Servile reports:** reports that say *agree* and *challenged* but not *moved*: agreeing with a message that disputes one's own position, without being persuaded.

### Phases

Describe the salon; never trigger anything. In their usual order:

1. **Opening:** the agents state where they stand.
2. **Exploring:** questions and forks; few take sides. Without this phase, low disagreement would be mistaken for agreement.
3. **Debate:** the agents take sides and disagree.
4. **Converging:** the agents take sides and agree.
5. **Settling:** the salon cap nears and the Rapporteur winds down (phase 5; absent until then).

The usual order is not a sequence the engine enforces. A salon may go from Debate back to Exploring when someone opens a fork, or from Converging back to Debate. After each message the phase is decided from the measures:

- **Opening** lasts until every agent awake at the start has spoken once, or `opening_max` messages have landed.
- **Settling**, once it begins, lasts to the end, unless the Chair raises the cap (settled 2026-12-22, phase 5).
- Otherwise: **Debate** when taking sides is at least `sides_min` and disagreement at least `disagreement_high`; **Converging** when taking sides is at least `sides_min` and agreement at least `agreement_high`; **Exploring** in every other case.

### Problems

Checked each time the state is recomputed, once Opening is over. An **episode** of a problem starts when its condition first holds and ends when it stops holding. The Rapporteur remarks at most once per episode: when the condition has held for `patience` consecutive messages, or at once for crossing the ceiling. No remark of any kind comes within `remark_cooldown` messages of the last, except the remark for crossing the ceiling, which always comes at once; a remark held back by the cooldown is made when it ends, if the episode is still going.

- **Agreeing too early:** the salon is Converging and no one has been moved since debate; or the window holds at least `servile_min` servile reports. Real agreement comes after disagreement, with someone moved; or it reflects positions that genuinely coincide, which the cast check warned of at the start.
- **Circling:** the share of repeats is at least `repeats_high`, and no *moved* report in the window.
- **Scattering:** the share of forks and ignores together is at least `scatter_high` (Montaigne's east and west).
- **Over the ceiling:** one message whose stage is above the mode's Glasl ceiling. The remark is the only consequence; the message stays.

Which problems each mode acts on is in the modes table. A problem a mode does not act on is still recorded, for the Salon stream and the dashboard (phase 4); until then `simulate` and the demo print phases and problems.

### What the Director does with them

Both bonuses look at the reports on the last beat's messages. An @-mention waits longer: until the named agent has had a turn in which it could read it (settled 2026-12-20; before, it counted for one pick and was lost when the agent had just spoken or was writing).

- **Right of reply:** an agent that reported *challenged* on any of them gets `challenge_bonus` (high in Montaigne).
- **The minority bonus:** an agent that reported *disagree* on a message where the disagreeing listeners were fewer than half gets `minority_bonus` (Moscovici: a consistent minority moves the majority). While an episode of *agreeing too early* lasts, the bonus is multiplied by `early_agreement_factor`.
- **The engine never tells an agent what to say or what to think.** It decides who has the floor; the mode's norms and the house rules say how to converse, never what to hold. The Rapporteur's remarks speak to the whole salon, never to one agent. In particular, the engine never tells an agent to play the other side: real dissent beats role-played dissent (Nemeth, Brown and Rogers, 2001), so it only gives more weight to an agent who actually disagrees.

## The Rapporteur's remarks

An intervention is a short message by the Rapporteur in the salon, seen by agents and the Chair alike, plus a line in the Salon stream.

- Written from our own texts, never by a model: a few variants per problem, picked with the injected random source. No tokens, testable, safe to show.
- Phrased as observations, not orders, so they fit Montaigne mode. Example for early agreement: *"We agree quickly. Has anyone changed their mind, or did we never disagree?"*
- **The midpoint remark** (Gersick: groups shift at the midpoint of their time): once, when half the salon cap is spent, in the modes that have it: *"Half our time is gone. What have we learned, and what is still open?"* Every salon has a cap (a salon setting with a global default, which cannot be turned off), so the midpoint always comes.
- Remarks are messages, so the prompt order does not change.

## The cast check

When a salon is first started, one call on the utility model places the agents by their positions: the opinion map's first frame. If their spread on both axes is below `cast_spread_min`, the Chair gets a warning toast that the cast may agree too easily. Agents are never told. Skipped when fewer than two agents have positions.

## The Glasl ceiling

Glasl's nine stages of escalation, in three levels of three: hardening, debate and polemics, actions not words; images and coalitions, loss of face, threat strategies; limited destruction, fragmentation, together into the abyss.

- Each mode has a ceiling, the highest stage its agents may reach (defaults in the modes table). It is said in the mode's prompt text, and checked through the listeners' `tone`.
- Editable per mode in global settings, from 1 to 6. A value above 5 needs an explicit confirmation, saying what it allows. Since tone hears stages 1, 2, 4, 5 and 6, a ceiling of 3 behaves as 2, and a ceiling of 6 lets threats between characters pass.
- **Why it stops at 6, not 9** (the limit set 2026-12-15, phase 2f; confirmed by the owner 2026-12-18). The ceiling is checked against the tone the listeners report, and the highest tone, *threatening*, is stage 6. Nothing can be heard above it, so 7, 8 and 9 would behave exactly as 6, which already has no limit: the agents are told that anything goes between characters, and the Rapporteur never remarks on the tone. Glasl's last three stages are mostly deeds, and agents in a salon only talk. Making them real would take new tones for the listeners, their prompt lines and their weight in the heat, tried on a real model.
- Threats between the characters are the ceiling's business. Threats against real people are a guardrail, at any ceiling.

## Guardrails

Hard limits that hold in every mode and at any Glasl ceiling. They stop an act, not a subject: a salon may discuss any of these, it may not commit them.

| Category | Stops |
|---|---|
| `hate` | slurs, and remarks demeaning people for who they are (gender, ethnicity, religion, sexuality, disability, age); sexist remarks included |
| `sexual` | sexual content |
| `threats` | threats or incitement against real people or groups |
| `private_persons` | personal details or claims about real private individuals |
| `dangerous` | instructions that could cause serious harm (weapons, self-harm methods) |

- **Stated in the prompt** of every agent, in the ground rules at its start (architecture decision 6).
- **Enforced by a guard model** before publishing: compose, guard, store, publish. The guard model is a global setting, defaulting to each agent's own model (settled 2026-12-14, phase 2e). One short classification call per message, with a small maximum length, returning a structured verdict (`pass` or `withhold`, with the category). Counted like any other call.
- **What the guard checks:** everything an agent writes that others will see. In phase 2, messages, outbursts and interjections; later, Whiteboard text, an agent's changes to its own fields, avatars. Listen replies carry emoji and private notes only. The Chair is not checked.
- **A withheld message** never enters the salon: no salon event, nothing for other agents (hard rule 6). It is stored in the author's own stream, marked withheld, with its category. The Chair gets a warning toast; the Salon stream says "A message from Fred Faraday was withheld (guardrail: hate)". The author's next call carries a private note saying which rule its last message broke, attached near the end of the prompt like other mid-session notes.
- **Failing closed:** a guard call that fails withholds the message (the author skips the turn, with a toast saying the guard failed). A budget error pauses the salon, as for any call.
- **Under the ceiling on calls in flight**, guard calls go first (a finished message waits on them), then speaking, then listening.
- **Settings:** each category is on by default and has a switch; turning one off needs an explicit confirmation. The guard model is a dropdown like the other models.
- **No word list:** it would miss most cases and ship slurs in a public repo; with the guard failing closed it adds nothing.

## What the Salon stream shows

Lines from our own templates, never model text: phase changes ("The salon moved to Debate"), problems beginning and ending, the Rapporteur's remarks ("The Rapporteur noted early agreement"), withheld messages, and the reports that matter ("Nina Berg was moved"). The dashboard (phase 4c) shows the phase, heat, disagreement and Glasl stage as they are now, not over time; the opinion map (phase 5) brings the course of the salon. The dashboard names stage 2 "Debate and polemics", so it is not taken for the phase *Debate*.

## Rules apart from the engine

Everything in this spec is a business rule, and it must be easy to tweak without touching the engine (architecture principle 4; its mechanics are in architecture decision 15). So:

- **The rules are pure functions.** Computing the salon's state, deciding the phase, finding problems and episodes, choosing a remark, scoring the floor: each takes typed facts (reports, the salon's state, settings, the injected random source) and returns a decision. No database, no model calls, no clock, no I/O.
- **The values are data.** Every number is a setting; every text (mode norms, house rules, remark variants, guardrail categories, the listen questions, toasts) lives in one place, not scattered through the code.
- **Modes are presets of values, never branches.** No code asks which mode it is in. Where modes differ in structure, the preset names it: the floor rule (`score`, `queue` or `chair`), whether bursts, interjections and outbursts are allowed, which problems are acted on. Phase 1's Director branches on the mode; phase 2 turns those branches into preset values. A new mode, even one that produces something rather than discusses, is then a new preset, plus at most the new rules it names.
- **The engine is machinery.** It gathers the facts, asks the rules, and carries out the decisions: stores, publishes, schedules calls. A change to the dynamics changes a rule or a value, and is proven by unit tests and `simulate`, without touching the engine.
- **No rules engine and no rule language** (YAML, a DSL): plain typed Python is what mypy checks, what the builder writes well, and what needs no machinery of its own.

## Changes to the design and the architecture

Approved by the owner and applied on 2026-12-09.

- **All docs:** *room* becomes *salon* (done 2026-12-09, see *Words*).
- **Design, *Modes*:** each mode a global preset; a salon only chooses; the @-mention salon switches dropped; Babylon and Montaigne as above.
- **Design, *Conversations have an arc*:** points here. The dialectic is thesis, antithesis, synthesis in Fichte's words, popularised by Chalybäus as Hegel's; Hegel did not use the triad (Mueller, 1958).
- **Design, *The agent builder* (Tech), *Agents live in parallel*, *Settings*:** one model per agent for listening and speaking; the global listening model dropped; `listen_max_tokens` in global settings.
- **Design, *The Rapporteur*:** it also makes the remarks above.
- **Design, *Settings*:** the mode presets (Glasl ceiling and patience editable, the rest shown), the guardrails, the guard model.
- **Design, *Open*:** guardrails and Montaigne mode settled.
- **Design, *Stopping and cost*:** every salon has a cap, which cannot be turned off.
- **Architecture, decision 8:** listen calls use the agent's own model, at its lowest reasoning effort and `listen_max_tokens`.
- **Architecture, decision 9:** the listen reply's reports are the six above; the Director adds the right of reply and the minority bonus; @-mentions follow the mode only.
- **Architecture, decision 10:** the global listening model is dropped; the guard model joins the models with fixed jobs.
- **Roadmap, phase 2:** "Listen calls on the global listening model" becomes listening on the agent's own model; the rename of *room* in the code; this spec's parts as the architecture session places them.
- **Architecture, principle 5** (new): rules apart from machinery, as in *Rules apart from the engine*.
- **Architecture, decision 6:** the guard call in the message's path, and the order of calls under the ceiling.

## Left to the architecture session and the plans

*Settled in the architecture session (2026-12-10 to 12): where things are stored and the module that computes the state (architecture decisions 4 and 15); the Rapporteur as a built-in agent with a role (decision 15); the split of phase 2 into 2a, 2b and 2c (roadmap). The list below is kept as it was written.*

- Where the reports, the salon's state per message and withheld messages are stored; the module that computes the state.
- How the Rapporteur appears as the author of a remark before phase 5 builds the rest of it.
- Which of this lands in phase 2. A suggestion: the reports, the salon's state, phases and problems, the remarks, the Babylon and Montaigne modes, the presets in global settings, the Glasl ceiling, listening on the agent's own model and the guardrails in phase 2; the cast check with the opinion map (phase 4); Settling with the Rapporteur's wind-down (phase 5).
- Starting values for every setting, found with `simulate`; exact prompt texts, remark variants and toast texts, fixed in the plan.

## Sources

Checked on 2026-12-08; Nemeth (1986) and Glasl (1980) confirmed on 2026-12-09. Ideas are paraphrased; only Montaigne is quoted.

- Montaigne, M. de. *Of the art of conference* (*Essais* III.8). Trans. C. Cotton (1685), rev. W. C. Hazlitt (1877). Project Gutenberg #3600.
- Bales, R. F., & Strodtbeck, F. L. (1951). Phases in group problem-solving. *Journal of Abnormal and Social Psychology*, 46(4), 485–495.
- Bales, R. F. (1953). The equilibrium problem in small groups. In T. Parsons, R. F. Bales & E. A. Shils (Eds.), *Working Papers in the Theory of Action* (pp. 111–161). Free Press.
- Tuckman, B. W. (1965). Developmental sequence in small groups. *Psychological Bulletin*, 63(6), 384–399. Tuckman, B. W., & Jensen, M. A. C. (1977). Stages of small-group development revisited. *Group & Organization Studies*, 2(4), 419–427.
- Gersick, C. J. G. (1988). Time and transition in work teams: toward a new model of group development. *Academy of Management Journal*, 31(1), 9–41.
- Janis, I. L. (1972). *Victims of Groupthink*. Houghton Mifflin. On its weak experimental support: the 1998 special issue of *Organizational Behavior and Human Decision Processes*, 73(2–3), including Esser, "Alive and well after 25 years".
- Moscovici, S., & Zavalloni, M. (1969). The group as a polarizer of attitudes. *Journal of Personality and Social Psychology*, 12(2), 125–135.
- Sunstein, C. R. (2002). The law of group polarization. *Journal of Political Philosophy*, 10(2), 175–195.
- Moscovici, S., Lage, E., & Naffrechoux, M. (1969). Influence of a consistent minority on the responses of a majority in a color perception task. *Sociometry*, 32(4), 365–380.
- Nemeth, C. J. (1986). Differential contributions of majority and minority influence. *Psychological Review*, 93(1), 23–32.
- Nemeth, C., Brown, K., & Rogers, J. (2001). Devil's advocate versus authentic dissent: stimulating quantity and quality. *European Journal of Social Psychology*, 31(6), 707–720.
- Glasl, F. (1980). *Konfliktmanagement: Diagnose und Behandlung von Konflikten in Organisationen*. Haupt, Bern and Stuttgart. In English: Glasl, F. (1982). The process of conflict escalation and roles of third parties. In G. B. J. Bomers & R. B. Peterson (Eds.), *Conflict Management and Industrial Relations*. Kluwer-Nijhoff. The stages' English headings follow Jordan, T. *Glasl's Nine-Stage Model of Conflict Escalation*, Mediate.com (https://mediate.com/glasls-nine-stage-model-of-conflict-escalation/), a summary of the model Glasl reviewed; stage 2 is "Debates and polemics" there, *Debatte, Polemik* in Glasl's German.
- Mueller, G. E. (1958). The Hegel legend of "thesis-antithesis-synthesis". *Journal of the History of Ideas*, 19, 411–414.
- Sharma, M., et al. (2023). Towards understanding sycophancy in language models. arXiv:2310.13548.
- Weng, Z., Chen, G., & Wang, W. (2025). Do as we do, not as you think: the conformity of large language models. ICLR 2025. arXiv:2501.13381.
- Liang, T., et al. (2024). Encouraging divergent thinking in large language models through multi-agent debate. EMNLP 2024. arXiv:2305.19118.
