# Les Causeurs — Roadmap

How the first version gets built, phase by phase. What the product does is in `docs/superpowers/specs/2026-12-04-les-causeurs-design.md`; how it is built, in `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`. Features beyond the first version are listed in the design, under *Roadmap*.

## Now

- **Done:** the design and the architecture; the repository set up (tooling, the check, the container, CLAUDE.md); phase 1, built by the builder, reviewed, its demo run by the owner, and merged (2026-12-06).
- **Done (2026-12-06):** the architecture principles; the prior art for phase 2; the owner's additions to the design (agents that evolve, with an evolution log, reset and duplicate; each agent's own stream; the salon dashboard with an opinion map and the Salon stream; Conversation topic and goal; archive and delete; the Babylon and Montaigne modes; conversation arcs).
- **Done (2026-12-09):** the conversation dynamics spec (`docs/superpowers/specs/2026-12-09-conversation-dynamics-design.md`), written with the owner, reviewed and approved; its changes applied to the design, the architecture and this roadmap (*salon* for *room* in the docs; architecture principle 5; one model per agent; the guard model; modes as global presets; every salon capped).
- **Done (2026-12-12):** the architecture session on modules and concerns, read by a fresh reviewer and approved by the owner: the principles rewritten (eight); decisions 15 (modules, layers and kinds of agent), 16 (migrations) and 17 (orders to the running engine); the prompt that grows only at the end; listening with the speaking prompt; the Rapporteur and the auto Chair as built-in agents; *Who builds what* in CLAUDE.md; phase 2 split into 2a, 2b and 2c.
- **Done (2026-12-12):** the plan for phase 2a (`docs/superpowers/plans/2026-12-12-phase-2a-new-structure.md`), eleven tasks, read by a fresh reviewer and approved by the owner; decision 17 now says how orders are applied (synchronously, between the engine's awaits).
- **Done (2026-12-12):** phase 2a, built by the builder, reviewed (three fixes: a stale lint cache that hid an import-order error, the Chair's presence on resume, a salon paused after its last beat), its demo run by the owner against a real model (prompt caching confirmed) and its container on the host, and merged (d2efe1d). Decision 12 rewritten: the container's data in a named volume, with an online backup command (built in phase 2b).
- **Done (2026-12-12):** phase 2b split into 2b (listening and engagement), 2c (interruptions and two new modes) and 2d (settings in the database); the arc and the guard become 2e. The plan for phase 2b (`docs/superpowers/plans/2026-12-12-phase-2b-listening-and-engagement.md`), twelve tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: the budget-error rule made permanent; the gateway key and its models (the app's own gateway client, made 2026-12-12).
- **Done (2026-12-13):** phase 2b, built by the builder, reviewed (seven fixes: four tests that did not prove their Review Focus item, a listener that outlived an engine stopped by an error, two unnamed numbers, and a backup command that did nothing when run), its demo run by the owner with listening, the container on the named volume and the backup checked on the host, and merged. A failed listen call is not retried (wording settled with the owner).
- **Done (2026-12-13):** the plan for phase 2c (`docs/superpowers/plans/2026-12-13-phase-2c-interruptions-and-two-modes.md`), eight tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: interjections decided at the pick, outbursts from listen replies, capped per beat (a cap per message let five provoked agents chain outbursts without end); sharpening ears after three reports of 9 (`smoothing` 0.3, `sharp_ears_from` 7.5); `mention_bonus` per mode (Free floor 6, Montaigne 4, Babylon 1); the five modes' prompt texts.
- **Done (2026-12-13):** phase 2c, built by the builder, reviewed (one fix: a test that hung instead of failing when the outburst cap broke), its demo run by the owner in Montaigne and Babylon, and merged (49ad023). The demo showed Babylon's bursts; no agent cut in or burst out (see *Phase 2c*), so the outbursts still need a look on a real model.
- **Done (2026-12-13):** the plan for phase 2d (`docs/superpowers/plans/2026-12-13-phase-2d-settings-and-built-in-agents.md`), eight tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: only overrides are stored, the code's presets and defaults stay the defaults; the floor settings, the call ceiling, the listen length, the reasoning allowance and the defaults for new agents and salons are editable, the rest read-only (`minority_bonus` too, as an arc setting); a saved setting reaches a running salon from its next beat; the Rapporteur and the auto Chair made by migration, with no model until one is set; most agents 6 (2 to 20), salon cap 500,000 (10,000 to 10,000,000), agent cap 100,000 (1,000 to 10,000,000). Decision 15 gains the `catalog/` package.
- **Done (2026-12-13):** phase 2d, built by the builder, reviewed (two fixes: the migration test now checks that the old rows survive, and a branch for settings that cannot be saved is gone), its demo run by the owner in Free floor and Babylon with the blunt architect, the container started on the real database (migration step 3), and merged (bf3ab44). The demo showed outbursts and interjections on a real model, and four things for 2e (see *Phase 2d*).
- **Done (2026-12-14):** phase 2e split in two: 2e is the phase 2d demo's four fixes and the guard, and 2f is the arc, so the arc's thresholds are tuned on listen reports whose fix has been seen on a real model. The plan for phase 2e (`docs/superpowers/plans/2026-12-14-phase-2e-demo-fixes-and-the-guard.md`), nine tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: an agent who cuts in waits for the speaker's message; a length slack of 1.5; listeners told who wrote each message and whether it names them, a missing report noted, never repaired; the cap held by reserving each call's tokens before it starts; the guard on each agent's own model unless `guard.model` is set, failing closed, its tokens a third kind on the author's counters, a private note to the author after a withheld message.
- **Done (2026-12-14):** phase 2e, built by the builder, reviewed (two fixes: a test that the guard's share of a reservation is released when no guard call follows, and the withheld note reading only withheld entries), its demo run by the owner in Free floor and Babylon, the container started on the real database, and merged (9a660b4). The demo showed all four fixes on a real model, the guard at 5 to 7% of the tokens, and notes for 2f (see *Phase 2e*).
- **Done (2026-12-15):** the plan for phase 2f (`docs/superpowers/plans/2026-12-15-phase-2f-the-arc.md`), ten tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: the 2e demo's notes 1 and 4 go in (the reported-on numbers, each call's seconds), note 3 stays as it is, note 2 (the blunt contrarian dominating Free floor) becomes phase 2g; simulate's stand-in listeners report at the shares of the owner's real runs; the Rapporteur's remarks take turns between their variants, with the owner's own texts; the Glasl ceiling per mode, its line at the end of every speaking prompt.
- **Done (2026-12-15):** phase 2f, built by the builder, reviewed, its demo run by the owner in Free floor, Montaigne and Babylon, the container started on the real database (migration step 4), and merged (6d578e5). Four fixes: the salon no longer measured when it stops with messages unheard, two guards proven by tests (the midpoint remark made once, the reported-on numbers leaving out what was heard), and a bug from phase 2a found by the demo: the conversation numbered messages by their event number, so listeners reported on numbers no message had (see *Phase 2f*).
- **Done (2026-12-15):** the plan for phase 2g (`docs/superpowers/plans/2026-12-15-phase-2g-the-interjection-cooldown.md`), three tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: the cooldown counted from the message an agent cut in on, as the outburst cooldown counts from the message that provoked it; 5 by default, 0 in Babylon; the repair call reserved under the salon's cap (2f's first note for later); *forks* waits for more runs.
- **Done (2026-12-16):** phase 2g, built by the builder, reviewed (no fixes; the reviewer corrected three docstrings that still said a repair is always made), its demo run by the owner in Free floor with the blunt architect, and merged (6fbf3fb). Phase 2 is done.
- **Done (2026-12-16):** the design track, on branch `design-track`, waiting for the owner's merge: the design profile and the sketches (phone and desktop, the screens listed under *Design track*), made with the owner in Claude Design and approved; in the repo the tokens (`src/causeurs/static/css/tokens.json`, and `tokens.css` written from it), the contrast check over both themes, the style guide (`docs/style-guide.md`) and the 100 Lucide icons it names. Settled with the owner: light and dark themes, light first; Inter with Fraunces for the salon's own voice; the landing page's wallpaper of our own line icons; the archive as a bar that opens.
- **Done (2026-12-16):** phase 3 split in three (3a the shell and the agents, 3b the salons, 3c the settings), and the plan for phase 3a (`docs/superpowers/plans/2026-12-16-phase-3a-the-shell-and-the-agents.md`), six builder tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: five traits stay (*openness* a later candidate); an agent is deleted only when it was never in a salon; the model dropdown shows every model the key is given; the session (a signed cookie for 30 days, the secrets from the environment); the favicon; the design test and its breakpoint tokens.
- **Done (2026-12-17):** phase 3a's services, built by the builder and reviewed (five fixes: no two agents share a name, case ignored, settled with the owner; the model list waits ten seconds, not ninety; the design scan skips JavaScript comments and checks SVG colours in templates; three test gaps). Then the screens, built by the reviewer: the landing page, the gate and the session, the layout, toasts, the agents list, the agent builder and the evolution log, the fonts vendored; looked at in a browser at phone and desktop widths in both themes. The API documentation pages are no longer served. The owner picked the favicon (a row of three discs), ran the container on the host (migration step 5 on the real database, signed in, made an agent, toasts seen on a phone), and merged (38b341b).
- **Done (2026-12-17):** the plan for phase 3b (`docs/superpowers/plans/2026-12-17-phase-3b-the-salons.md`), four builder tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: the salon page read-only until phase 4 (no start or pause from the browser); close and delete confirmed, archive and restore not; any salon that is not running may be deleted; the cast fixed until phase 4; at least two agents in a salon.
- **Done (2026-12-18):** phase 3b's services, built by the builder and reviewed (two fixes: a salon still finishing its last calls is not archived, and two guards on a salon's closing date proven by tests). Then the screens, built by the reviewer: the overview with its tiles and the archive bar, the new salon, the read-only salon page that closes, archives, restores and deletes; signing in lands on the salons; looked at in a browser at phone and desktop widths in both themes. The design's *Settings* now says a cast takes at least two agents. The owner ran the container on the host (made, closed, archived, restored and deleted a salon) and merged (42f04ed).
- **Done (2026-12-18):** the plan for phase 3c (`docs/superpowers/plans/2026-12-18-phase-3c-the-settings.md`), three builder tasks, read by a fresh reviewer and approved by the owner. Settled with the owner: each setting saved on leaving its field, with no Save button; typing the default back is a reset; turning a guardrail off and a Glasl ceiling above 5 confirmed, and the service insists on it; a whole mode can be reset; every setting shown, the read-only ones too; the Rapporteur's model only, the rest of its configuration in phase 5; the Glasl ceiling stays 1 to 6, since no tone is heard above 6 (the reasoning is in the dynamics spec).
- **Done (2026-12-18):** phase 3c's services, built by the builder and reviewed (three tests added for guards the plan had not named: saving a default reaches a running salon, every guardrail and every ceiling asks, resetting a mode leaves a read-only override alone). Then the screens, built by the reviewer: seven sections, each setting saved on leaving its field, the confirm dialog opened by the server's answer; looked at in a browser at phone and desktop widths in both themes. The owner ran the container on the host and asked for two changes, made before the merge: a card's heading sits in a band, and dropdowns draw our own arrow (both in the style guide). Merged (2773237). Phase 3 is done.
- **Done (2026-12-19):** the plan for phase 4a (`docs/superpowers/plans/2026-12-19-phase-4a-watch-and-run.md`), five builder tasks, after a spike of the live stream, read by a fresh reviewer and approved by the owner. Settled with the owner: phase 4 split into 4a, 4b and 4c, the opinion map and the cast check moved to phase 5; one salon page for every state, with a Start button; the reason a salon paused shown on its page; an agent edited while its salon runs is taken up at its next call, its name locked once the salon has started; closing the browser tab is not leaving; giving the floor in 4a, raising a salon's token cap in 4b; reopening a closed salon stays in phase 5.
- **Done (2026-12-19):** phase 4a's services, built by the builder and reviewed (no fault in the code; tests added for sixteen guards that had none, most of them not named by the plan). Then the screens, built by the reviewer: the live salon page with its stream, the Chair's moves, the typing line and the Side bar; looked at in a browser at phone and desktop widths in both themes, and with the connection cut. The owner ran it on the host with real models, and asked for four changes, made before the merge: messages in bubbles with the quote inside (picked from three sketches), salon tiles that count live, the token bar amber from 75% of the cap and red from 90%, and the bar above the conversation coloured by what it asks of the Chair (all in the style guide). Merged (9b86501).
- **Done (2026-12-20):** the plan for phase 4b (`docs/superpowers/plans/2026-12-20-phase-4b-take-part.md`), six builder tasks, after a spike of everything below the screens, read by a fresh reviewer and approved by the owner. Settled with the owner: an agent invited late, or woken from snooze, reads the conversation like everyone else (at most about 7,000 tokens) and makes no calls to catch up; the agent limit (called *Most agents* until now) counts the agents awake, and must be raised before inviting past it; every one of the Chair's moves works in a paused salon and none in a closed one; one Salon settings panel for the topic, the goal, the mode, the agent limit and the token cap, the cast in the Side bar.
- **Done (2026-12-20):** phase 4b's services, built by the builder and reviewed (two faults, both the plan's: names spelled with a dotted or dotless i, and the Chair's mentions passed along beside the text that already says them; tests added for seven guards that had none). Then the screens, built by the reviewer from sketches the owner approved: the message box with replies and @-names, reactions, the Salon settings panel, inviting, snoozing and waking from the Side bar; looked at in a browser at phone and desktop widths in both themes. Settled with the owner: what is replaced is removed in the same phase; a final review before release (phase 8); what is locked looks locked (all in the working method, this roadmap and the style guide).
- **Done (2026-12-20):** the owner ran phase 4b on the host with real models; raising a salon's cap worked. Ten remarks, settled the same day before the merge: agents react less often (a new setting, *Messages between reactions*, 4 by default, the wait shorter the more a message matters to the agent and none when it is named or challenged); nobody writes or reacts unless the salon runs; reactions sit at the left corner of the Chair's messages too; a way back from an agent to its salon; *Wake agent* and *Raise the cap* under the seat; bold and lists in messages; *Cap reached* in place of *Spent*, shown in every state; the count when inviting; full names after @; agents at their cap not offered there. Kept: a snoozed agent does not count toward the agent limit, since the limit is there for the listen calls and a snoozed agent makes none. The owner's second run found a fault from phase 2b: an @-mention of an agent that had just spoken, or was writing, was lost after one pick; it now waits until the agent has had a turn in which it could read it. The two token checks passed: an agent invited late read 3,878 tokens in its first call, and one woken from snooze made no calls to catch up.
- **Done (2026-12-20):** phase 4b merged (169c3e3); it runs on the host.
- **Done (2026-12-20):** the plan for phase 4c (`docs/superpowers/plans/2026-12-20-phase-4c-study-it.md`), five builder tasks, after a spike of the merge and its paging, read by a fresh agent and approved by the owner. Settled with the owner: eight small tiles (phase, heat, disagreement, Glasl, messages, calls, tokens in, tokens out) and the salon's tokens across the full width; the Glasl stage coloured by the mode's ceiling, its text only; no chart until the opinion map; the Salon stream's rule for an agent's lines (what it chose, and changes with consequences; not the steps of every message); an edit to an agent shown in every salon it sits in, naming the salon it was made from; the filters All, Messages, States, Changes and Status. Also settled: every plan and review is checked against the architecture, and the builder reads the whole code against it after 4c.
- **Done (2026-12-21):** phase 4c's services, built by the builder (it stopped twice, rightly, at faults of the plan: a test that pinned the stream kinds, and a read-only setting the plan had a test save) and reviewed. One fault: an agent renamed after its salon closed showed its role in the invitation's line. Also fixed in review: the words that join names moved to `texts/`; one place finds when a salon closed (the salon list and the stream each had their own); three checks for cases that cannot happen dropped; tests added for seven guards that had none. Then the screens, built by the reviewer: the salon dashboard from *More*, with its tiles and the Salon stream (filters, Earlier, live while open), also for a closed salon; the agent page names the salon an edit was made from. Looked at in a browser at phone and desktop widths in both themes, on a salon run against the simulator's stand-in model. The style guide gains the panel, the tiles and the stream; the dynamics spec names Glasl's stage 2 *debate and polemics*, with its source.
- **Done (2026-12-21):** the owner's run of 4c on the host. Real models rate-limited upstream (429 from a shared provider pool): turns were skipped with error toasts, as decision 6 has it; a fallback is the gateway's to set. Settled with the owner, on the 4c branch before the merge, all built by the reviewer (the owner's exception: the skipped-turn line is below the screens, too small for a builder round): a lost turn or outburst (failed call, cut-off or invalid reply) now has a line in the Salon stream in its toast's words, and an overlong outburst is no longer worded as a skipped turn; the Phase tile shows the phase's icon; Heat and Disagreement get bars in the accent, not the urgency colours, since neither is good or bad. Reactions in the stream were already settled. Error toasts staying until closed is as designed. The figures move once per measured message, smoothed over the window, so a calm salon barely moves them.
- **Done (2026-12-21):** 4c merged. The plan for the architecture check (`docs/superpowers/plans/2026-12-21-architecture-check.md`): six builder tasks, three that turn rules into tests (each table read by its owner only; time and chance injected; reasons on silenced checks; commands run as `python -m`; one Uvicorn worker; raw HTML only where read) and three that read the code against the principles, the Constraints and the decisions, and for duplicates, workarounds and leftovers. Every test spiked against `main`, read by a fresh agent (13 fixes), approved by the owner. Settled with the owner: every word a Python module shows lives in `texts/` (decision 15 says so now); time and chance are injected in the whole app (hard rule 4 widened).
- **Done (2026-12-21):** the architecture check, built by the builder and reviewed. Ten tests now hold six rules (`tests/test_code_rules.py`), strengthened in review where the scans missed a way of writing a breach. 56 findings (`docs/architecture-check.md`): 52 real, mostly words outside `texts/` (decision 15), the salon owner reading the `Agent` table, two real-clock calls, a migration step on the live table classes, duplicates and leftovers, and an engine module of six concerns. Settled with the owner: everything is fixed, except three findings that are no breach (each with its reason in the document); nothing goes to *Later*.
- **Done (2026-12-21):** `architecture-check` merged.
- **Done (2026-12-22):** the plan for the architecture fixes (`docs/superpowers/plans/2026-12-22-architecture-fixes.md`): nine builder tasks below the screens, then the reviewer's part in `web/` on the same branch. Spiked against `main` (all but the words of the `demo` and `simulate` commands), read by a fresh agent (nine small fixes), approved by the owner. Settled with the owner: the salon owner asks the agents owner for names; the design scan moves to the tests, and the `tokens scan` command goes; the simulator's stand-in model moves to `llm/`; the resets become `PUT /agents/{id}/version` and `DELETE /settings/modes/{mode}/values`; `RUNNING_STATES` and `TRAIT_SCALE` live in `facts/`. A seventh rule becomes a test: shown words live in `texts/`.
- **Done (2026-12-22):** the architecture fixes, run by the owner on the host and merged. The builder's nine tasks needed no fixes; the review added tests for three guards that had none (only an older database file is backed up; the built-in agents are found by id; the guard model is told why its verdict was refused). Then the reviewer's part in `web/`: the two reset routes, the stream's quiet wait on the injected clock, the words in `texts/`, one accessor per service (`web/access.py`), one copy of the web tests' fixtures (`tests/web_rigs.py`). Every page was compared with `main`: only the two reset buttons' requests differ. Every list of known breaches is empty.
- **Done (2026-12-22):** the owner's finds from that run, on the branch `agent-page-saves` (merged), all built by the reviewer (screens only; settled with the owner). An agent's page lost every change when left without *Save agent*: each field now saves on leaving it, as in Settings, so each change is a record of its own in the evolution log and reaches a running salon at its next call; a new agent keeps its button, and leaving anything unsaved is asked about first. *Reset* stands beside *Duplicate* and *Delete* too. The Disagreement tile says why it shows a dash, and has a marker that an even split no longer hides. Found on the way: browsers kept old scripts and styles after an update, and now ask each time (`Cache-Control: no-cache` on `/static`).
- **Done (2026-12-22):** the engine split, built by the builder (seven tasks), reviewed, run by the owner on the host with real models, and merged (5c076a2). A salon behaves as before: the golden test and the prompt tests did not change. The review added eight tests for guards that had none (among them: an agent hears a message once after its outburst; a turn waiting for a slot has not read what came since; speaking goes before listening when both wait; an outburst is told why the last message was withheld), made the parts' own fields private as the plan asked, and removed a line in the beat loop that did nothing.
- **Done (2026-12-22):** phase 5's open questions settled with the owner, and the phase split in four (see *Phase 5*); the answers are in the design, the architecture and the dynamics spec. Changed on the way: the Rapporteur asks for no clarifications; a salon that falls silent pauses, the Chair there or not; the transcript is built at each download, never stored; the final summary is the Rapporteur's last message; *openness* stays on the watchlist.
- **Done (2026-12-23):** phase 5a's services, built by the builder (six tasks, no stops, no deviations) and reviewed. One fault against the plan, without effect today: a summary lost as the salon stopped was counted as a loss. Also fixed in review: the engine and the services each had their own way of telling that a summary is under way; guards for cases that cannot happen; eight tests added for behaviour that had none (among them: a summary whose guard call fails is lost, not withheld; letting a part go keeps the summary so far; what a cut-off summary cost is counted). Then the screens, built by the reviewer: the Rapporteur's reasoning effort beside its model; both lengths on the new-salon page and in the Salon settings; *The Rapporteur is summing up…* in the typing line; *Summary so far* on the dashboard. With the form complete, the default for a form without the lengths went. Looked at in a browser at phone and desktop widths in both themes, on a stand-in model.
- **Done (2026-12-25):** phase 5a, run by the owner on the host with real models, and merged (7b61f5e); the database is at version 11. What the host showed on the way: the first run (2026-12-23) lost four summaries and then stored one that was our own instructions wrapped in JSON: the model client asked for JSON on every call, also for the summary, which is plain text. A request now says when it wants plain text, and the toast and the log say why a summary was lost. `./causeurs.sh summary` then showed two limits that are real for one model: its reasoning took more than the shared allowance, and its text ran past the length, so the prompt gives the length in words. With reasoning off the same model wrote good summaries of about 600 tokens in 4 seconds; with its own default it lost one of two. *Test the model* came out of this too: a link under every model field, asked for by the owner. Where the conversation was cut, a line in the feed opens the summary; the Chair's alone, the agents never see it. Each written summary is kept with its text in the Salon stream; those written before 2026-12-24 have no text there, and no line. A fresh agent then reviewed the whole branch (2026-12-24, asked for by the owner) for shortcuts left by the many small fixes: no lost data, and a dozen half-done ends, all fixed.
- **Done (2026-12-27):** phase 5b's spec, memory and agents changing themselves (`docs/superpowers/specs/2026-12-26-memory-and-change-design.md`), written with the owner and approved (an agent's role is the user's alone, settled the same day); its changes applied to the design, the architecture and the style guide.
- **Built (2026-12-27):** phase 5b's services, by the builder (seven tasks) and reviewed: five faults and 23 behaviours without a test went back to the builder, whose fixes were reviewed the same way (every guard broken again; two small tests added). The screens, built by the reviewer: the agent's memory with its two writers, *Changed by Nina* with the undo, the hard reset, the log a page at a time, the mark and *Updating memory* in the salon; looked at in a browser at phone and desktop widths in both themes.
- **Done (2026-12-29):** phase 5b, run by the owner on the host with real models over two days, and merged (1d07118); the database is at version 12. What it showed, and what was changed: a tidying spent its whole reply reasoning and counting words, so it is asked for lines, without reasoning, and whatever comes back shorter is kept; agents filled both note fields in nearly every reply, so a reply holds one short note at most; the Rapporteur's summary outgrew its length and was lost, so one that is too long goes back once to be shortened. A fresh agent read the screens, and its findings are fixed. The names on the agent's page, who can change what and the size of the notes were settled with the owner. Cost, accepted by the owner: about 20,700 tokens a message with four agents, 70 percent of the prompt tokens from the cache. A second salon with two agents' models exchanged showed that the model decides more than the traits whether an agent changes its mind. The demo's many queries became one command, `./causeurs.sh diagnose`. What is still to be tuned is under *To settle before the phase that needs it*.
- **Next, in order:** (1) **phase 5c** (endings): settle its open questions with the owner, then its plan. Then 5d (the map); (2) after phase 5, the owner moves the app's secrets from `.env` to a secret store command (`SECRETS_SOURCE=command`), in a session of its own (postponed by the owner, 2026-12-21).

## How a phase runs

1. The reviewer writes the phase's plan in `docs/superpowers/plans/`: test-first tasks, exact names and texts, no gaps. Open questions the phase depends on are settled with the owner first. Every approach in the plan is checked against each principle and decision it touches, and the fresh reader of the plan checks it again (added 2026-12-20, after the first sketch of the Salon stream nearly had one query read several owners' tables). Who builds what is in CLAUDE.md: the builder builds below the presentation layer; the reviewer builds the presentation layer itself.
2. The builder implements it on the phase's own branch, one commit per task, keeping the progress log.
3. The reviewer reviews the branch, against the plan and against the architecture's principles and decisions; anything the browser shows gets a browser check by the reviewer or the owner. Each Review Focus test is checked by breaking, for a moment, the code it guards: it must fail (phase 2b had one that passed without testing anything). Plans ask for every command to be tested as it is run (`python -m …`), not only through its function.
4. The owner checks on the host what needs the host (the container, real models, real tokens), merges, and notes how the builder did.

Each phase ends with the app working and the check green. Nothing is half-built across a phase boundary.

The whole method, step by step and with what we learned: `docs/working-method.md`.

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

### Phase 2 — split into 2a to 2g

Phase 2 grew with the conversation dynamics spec and the architecture session (2026-12-12), so it is built as seven phases, each with its own plan, each ending with the app working and the check green. (First split into 2a, 2b and 2c; 2b split again on 2026-12-12, so the old 2c is now 2e; 2e split on 2026-12-14 into 2e, the guard, and 2f, the arc; 2g, the interjection cooldown, added on 2026-12-15.)

### Phase 2a — The new structure — done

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

### Phase 2b — Listening and engagement — done

Agents that listen, and a Director that weighs what they hear. Plan: `docs/superpowers/plans/2026-12-12-phase-2b-listening-and-engagement.md`.

- Each member listens on its own model, one call at a time (new messages pile up and are heard together), at its lowest reasoning effort (*off* stays *off*, everything else *low*) and `listen_max_tokens` (400), with its speaking prompt and a listen ending (decision 8). Speaking calls before listening calls under the ceiling. The next pick waits until the listeners have heard the last messages. A failed listen call is not retried: the agent gives no report on those messages, but still sees them in its prompt.
- The listeners' six reports, one set per message heard, stored and in each agent's own stream; reactions and hands from listen replies. No notes until phase 5.
- Engagement from the reports (decision 9); sharpening ears; dozing, and waking by rules (named, quoted, or words shared with the agent's role, positions, motivation or assumptions). No decision model.
- The right of reply and the minority bonus; only the last beat's messages count as @-mentions, and a message naming several agents splits `mention_bonus`.
- The agent's new fields, motivation and assumptions; the salon's Conversation goal.
- A budget error pauses the salon at once, with one toast (permanent rule, settled 2026-12-12: HTTP 402, or an error whose text contains "budget" or "credit"). A reply cut off at its length limit gets its own toast and no repair. A model that refuses the reasoning field is called without it from then on, with one toast.
- **The data in a named volume, and an online backup command** (decision 12, rewritten 2026-12-12).
- From the phase 2a review and demo: reasoning tokens on the demo's `tokens:` line; the cause of a failed connection in the log; a clearer answer when start is refused while a paused salon's calls still land. Baseline for listening, the 2a demo: 14 messages, 54% of input tokens cached, about half of the output hidden reasoning, about 50 seconds a message; a 4-beat run on gpt-oss-120b (2026-12-12): 686 to 1,292 tokens in per call, about two thirds of the output reasoning, about 22 seconds a message, caching patchy.

**Done when:** simulations cover engagement, dozing and waking, call priority under the ceiling, and a budget error pausing the salon; the owner has run a demo with listening, and the container with the named volume.

### Phase 2c — Interruptions and two new modes — done

Plan: `docs/superpowers/plans/2026-12-13-phase-2c-interruptions-and-two-modes.md`.

- Bursts, interjections and outbursts, per mode. An outburst is a short speaking call on the agent's own model, granted by rules from its listen reply.
- Babylon and Montaigne join as presets, with their prompt texts (the dynamics spec).
- From the phase 1 demo: nearly every message @-mentioned everyone, so revisit `mention_bonus` with `simulate`, now that listening is in.
- From the phase 2b demo (gpt-oss-120b, 4 beats, 5 messages, 2026-12-13): 27,654 tokens, 65% of them listening (two listen calls per message, 1,219 to 2,037 tokens in each); 66% of input cached, but speaking and listening calls cache apart, since the model writes the reasoning level at the start of its prompt (kept: one cache would cost more reasoning); about 25 seconds a message. Settled with the owner (2026-12-13): listening stays one call per message as it lands, so an agent can react to the first message of a burst while the second is still being written (the extra calls come only in bursts, and only in modes that have them); tune `sharp_ears_from` (and, if needed, the smoothing) with `simulate` so that sharpening ears takes several high reports, not one: one report of 9 lifts engagement from 5 to 7, and every agent was sharpening its ears after the first message. Every report gave relevance 8 or 9 and agreed: judge their honesty in 2e, on a topic that divides.
- From the phase 2c demo (gpt-oss-120b, Montaigne and Babylon, 30,000-token cap each, 2026-12-13): the cap ran out after 3 or 4 beats (5 and 6 messages); listening took 65% and 63% of the tokens. Babylon burst (three agents in its first beat, two in its third); Montaigne kept one voice at a time. No agent cut in: none of the demo's three personas is blunt and contrary enough (politeness at most 3, contrarianism at least 7). No agent burst out: every report was *agree* or *neither*, and *calm*. Montaigne's agents agreed and praised each other rather than contradict. Some listen replies gave no report, or relevance 0 for a message addressed to the listener. Agents still @-mentioned both others. Prompt caching stayed patchy (several calls had 64 of about 1,900 tokens cached). In simulate, Babylon's two blunt contrarians cut in nearly every beat (busiest to quietest up to 2.21 on other seeds): kept, to be judged on a real model (owner, 2026-12-13).

### Phase 2d — Settings in the database — done

Plan: `docs/superpowers/plans/2026-12-13-phase-2d-settings-and-built-in-agents.md`.

- Global settings, mode presets, salon settings' defaults and the defaults for new agents (max length, temperature, reasoning effort, token cap; copied on creation) stored in the database, with each setting's limits, default and one-line explanation (for phase 3's settings screen), checked on save. Every salon capped; the maximum number of agents a salon setting.
- The built-in agents, the Rapporteur and the auto Chair (decision 15), created with their models from global settings.
- From the phase 2c demo: a demo cast that can cut in (one persona blunt and contrary), so the owner can see interjections and outbursts on a real model: their length, their tokens, and whether an agent stays silent when offered an outburst.
- From the phase 2d demo (gpt-oss-120b, Free floor and Babylon, 6 beats, 30,000-token cap, 2026-12-13): the blunt architect made the listeners disagree and feel challenged, so outbursts came: three agents provoked, none stayed silent. Two outbursts were short and sharp (99 and 110 tokens out, about 1,500 in); the third was refused at 69 tokens against the outburst length of 60. Prompt caching much better than in 2c: most later calls had 75 to 90% of their input cached. Four things for 2e:
  1. **Interjections come out empty.** Each run had one agent cut in, and both times it wrote no message, only raised a hand, for 2,000 to 2,500 tokens (mostly reasoning). Likely cause: the agent who cuts in is called at the same time as the speaker, so it cannot see what it cuts into; the newest message it sees was its own outburst. A gap in the 2c design.
  2. **The outburst length is too tight.** Models count tokens badly; one outburst in three went over 60 and was lost (about 1,900 tokens). Raise it (to about 80) or allow some slack.
  3. **Careless listen reports.** Relevance 0 and *ignores* for a message that named the listener with @, and for a question put to everyone; one listen reply gave no report at all.
  4. **The cap is overshot.** 33,093 and 34,949 tokens used against 30,000: calls in flight when the cap is reached still land, and one message arrived after the salon paused. Small against a real cap of 500,000, but the cap is meant to be hard.

### Phase 2e — The four fixes and the guard — done

Plan: `docs/superpowers/plans/2026-12-14-phase-2e-demo-fixes-and-the-guard.md`. Split from the old 2e (the arc and the guard) on 2026-12-14.

- The four things from the phase 2d demo (see *Phase 2d*): an agent who cuts in waits for the speaker's message and cuts in on it; a length slack, so a reply a little over its length is still shown; listeners told who wrote each message and whether it names them, and a missing report noted; the salon cap held by reserving each call's tokens before it starts.
- The guard model and the guardrails: compose, guard, store, publish; failing closed; a withheld message in the author's stream only, with a private note in the author's next speaking call; the guard call in the slot of the call that wrote the message (decision 6). The guard model and five switches as settings; the hard limits in every agent's ground rules.

**Done when:** a test shows a withheld message stays out of every prompt; a test shows the cap holds with calls in flight; the owner has run a demo with real models and looked at the interjections and outbursts, the guard's tokens and time per message, and how honest the listeners' reports are now.

From the phase 2e demo (gpt-oss-120b, three runs of 6 beats: Free floor at 30,000 and 60,000 tokens, Babylon at 60,000, 2026-12-14):

- **The four fixes hold.** Two agents cut in, each with a real message written after the message it cut in on. All six outbursts landed (95 to 134 tokens out, 17 to 51 of them reasoning). Relevance was 6 to 9 in every report but one (a 3), and 7 to 9 for messages that named the listener, with more *disagree*, *sharp* and *challenged* than before. Tokens used stayed under the cap in every run: 22,980 of 30,000, 54,413 and 52,337 of 60,000.
- **The guard is cheap.** 261 to 413 tokens in and 22 to 48 out a message, 5 to 7% of a run's tokens; nothing was withheld. Its time a message was not measured: the demo prints no time per call.

Notes for 2f:

1. **Every missing report was on an outburst** (three in three runs: two listeners on one outburst in Babylon, one in Free floor). The listen replies were valid; the report on the outburst was missing. A report on a message the listener was not asked about is skipped without a trace (`actions/reports.py`), so a likely cause is a report on the message the outburst quotes or answers. To tell, keep the skipped numbers in the `no_report` entry.
2. **The blunt architect dominates Free floor.** In the 60,000-token Free floor run the architect wrote 4 of the 8 messages (one outburst, two cut-ins); the teacher wrote one. Look at it with `simulate` when tuning the arc.
3. **The cap stops early.** A turn reserves about 6,500 tokens (prompt, length, the 2,000 reasoning allowance, the guard's share) while real reasoning was 5 to 620 tokens, so Free floor stopped 7,000 under its 30,000 cap. Small against a real cap of 500,000; revisit only if it matters.
4. **The demo could print each call's time**, so the guard's seconds a message can be read.

### Phase 2f — The arc — done

Plan: `docs/superpowers/plans/2026-12-15-phase-2f-the-arc.md`.

- The salon's state per message, phases, problems and episodes, as pure rules (the dynamics spec), stored.
- The Rapporteur's remarks, from our own texts, their variants taking turns; the midpoint remark; `early_agreement_factor` on the minority bonus.
- The Glasl ceiling per mode, and its line in every speaking prompt.
- `simulate` and the demo print phases and problems; `simulate`'s stand-in listeners report like the real ones.
- From the phase 2e demo: a missing report notes what was reported on instead; each call's seconds.

**Done when:** a simulation shows each problem leading to its remark; the owner has run a demo with real models and looked at the phases and at the remarks they lead to.

From the phase 2f demo (gpt-oss-120b, 60,000 tokens and 8 beats: Free floor, Montaigne and Babylon, then Montaigne again after the numbering fix, 2026-12-15):

- **The arc works on a real model.** Every run reached Debate; one Montaigne run passed through Exploring first. Scattering began in three of the four runs, but no remark followed: Free floor and Babylon do not remark on it, and in Montaigne the midpoint remark came first and the cooldown held back the next. No listener reported being moved, again.
- **The midpoint remark works.** In both Montaigne runs the Rapporteur asked at #6 what had been learned, and the next speaker answered it point by point: what was learned, what is still open, where they agree and disagree.
- **Every missing report had one cause.** The conversation labelled each message with its event number, which also counts reactions and salon changes, while the listen turn, reactions and quotes used the message's own number. After a few reactions, message #6 showed as "#14", and listeners reported on #14. The reported-on numbers made it visible: seven missing reports in the first three runs, all on numbers no message had, and none after the fix. The bug dates from phase 2a; it also explains why every missing report in 2e came after an outburst, which follows a burst of reactions.
- **Each call's time.** Speaking 2 to 12.5 s (the long ones reason for 250 to 615 tokens), listening 2 to 9 s, the guard 0.7 to 2.5 s a message: about a tenth of a turn.
- **A remark costs one listen call per agent.** The midpoint remark cost about 7,500 tokens with three agents, late in the salon (about 2,350 in and 150 to 200 out each), more than the plan's estimate of 5,000.

Notes for later:

1. **A repair call is not reserved** (done in phase 2g). When a reply does not parse, the engine asks once more, and that second call is not in the reservation. One Montaigne run ended at 60,364 of its 60,000 tokens. Small and rare; reserve the repair, or stop it when it does not fit.
2. **Listeners report "forks" often**, perhaps because agents ask two people a question at once. Scattering then begins easily (`scatter_high` 0.5). Count the shares again from more runs before tuning it.

### Phase 2g — The interjection cooldown — done

Found while tuning the arc (2026-12-15). A blunt contrarian (politeness 3 or less, contrarianism 7 or more) may cut in whenever it disagrees or is challenged, and nothing limits how often. Real listeners disagree in 65% of their reports (43 reports from three demo runs), so such an agent qualifies at almost every beat. In `simulate` with the real report shares, an agent with politeness 2 and contrarianism 9 wrote 166 of 369 messages in 200 beats (the others 66 to 70), with 158 cut-ins. The arc does not change it: the early-agreement factor at 2.0 or 1.0 moves that agent by a few messages either way.

Plan: `docs/superpowers/plans/2026-12-15-phase-2g-the-interjection-cooldown.md`.

- An `interjection_cooldown`, like `outburst_cooldown`: no cut-in by an agent within that many messages of its last one.
- From the phase 2f demo: the repair call reserved under the salon's cap (note 1 for later).

**Done when:** `simulate` with the real report shares shows the blunt contrarian at no more than about twice the quietest agent's messages; the owner has run a demo with the blunt architect.

From the phase 2g demo (60,000 tokens and 8 beats, Free floor, the blunt architect in the cast, 2026-12-16):

- **The architect wrote 3 of 8 messages** (4 of 8 in the 2e demo; a fair share is 2.7): one ordinary turn, one outburst and one cut-in, on #5. Its next cut-in could come on #11 at the earliest, past the end of the run, so the cooldown itself shows only in `simulate` (the golden case: 10 cut-ins in 60 beats, 52 without it).
- **The cap held:** 56,531 of 60,000 tokens. No reply needed a repair, so the repair's reservation is not yet seen on a real model.

### Design track — in parallel with phases 1 and 2a–2g — done

- The design profile in Claude Design, as a Design System: starting from the owner's existing profile, with more colour and movement.
- Sketches on Design canvases, phone and desktop side by side: the landing page, the salon overview, the agent builder, settings, the live salon (Side bar, typing line, Whiteboard sliding in), toasts; added at review: a new salon, the archive, the Workspace, the salon dashboard with the salon stream, the evolution log.
- Reviewed together, approved by the owner. Then into the repo: the tokens (`tokens.json`, `tokens.css`), the style guide, the chosen Lucide icons, the contrast checker and its tests.

**Done when:** the owner has approved the profile and the sketches, and they are in the repo.

### Phase 3 — The web shell — done

Everything before the live salon. Needs the design track. Split in three (owner, 2026-12-16), agents first, since the host's database holds no member yet:

- **3a, the shell and the agents (done, 2026-12-17):** the landing page, the gate and the session, the favicon, the fonts, the layout, toasts, the design test; the agents list, the agent builder, the model dropdown, the evolution log, reset, duplicate, delete. Plan: `docs/superpowers/plans/2026-12-16-phase-3a-the-shell-and-the-agents.md`.
- **3b, the salons (done, 2026-12-18):** the overview with the archive bar, a new salon, closing, archiving, restoring, deleting, and a plain salon page until phase 4. Plan: `docs/superpowers/plans/2026-12-17-phase-3b-the-salons.md`. An untitled salon's tile shows "Salon 7"; titles from the utility model wait for phase 5.
- **3c, the settings (done, 2026-12-18):** global settings, the Rapporteur's model, the modes, the guardrails. Plan: `docs/superpowers/plans/2026-12-18-phase-3c-the-settings.md`.

The whole phase:

- The landing page and the password gate; the session.
- A favicon, drawn in the profile's own style.
- The salon overview with tiles; creating a salon (cast, mode; topic and goal optional); closing, archiving and restoring, deleting.
- The agents' evolution logs; reset, soft or hard; duplicate from the blueprint.
- The agent builder: five sections, sliders, greyed-out capabilities, action switches, the model dropdown from `/v1/models` (chat models only).
- Global settings and the Rapporteur's configuration; salon settings with a global default, overridable per salon; every salon capped.
- The modes in global settings: each preset with every value's limits, default and one-line explanation; the floor settings editable with a reset to defaults, the arc settings shown read-only except the Glasl ceiling (above 5 with a confirmation) and patience. The guardrails' switches and the guard model.
- Toasts (architecture decision 4).
- The design test: no colour, size, spacing or motion value outside the tokens (architecture principle 8).
- The container verified on the host.

### Phase 4 — The live salon — split into 4a to 4c

Split with the owner (2026-12-19). One salon page for every state: the conversation in the middle, the Side bar beside it.

- **4a, watch and run:** start, pause, resume, leave, return, close, give the floor; the SSE stream with replay; messages with the agents' quotes and reactions, emoji-only messages larger; the typing line; the Side bar with states and token counters (listening and speaking apart), an offcanvas on a phone; why a salon paused; editing an agent in a running salon, taken up at its next call, its name locked. Plan: `docs/superpowers/plans/2026-12-19-phase-4a-watch-and-run.md`.
- **4b, take part:** the Chair's post, @-mention, quote and reaction; the topic, the goal and the mode; changes to the cast, also while the salon runs (inviting, snoozing); raising a salon's token cap. In the messages: @-mentions highlighted, italics, bold and lists from markdown (the text still escaped), and short counts rounded right ("10k", not "10.0k"). Plan: `docs/superpowers/plans/2026-12-20-phase-4b-take-part.md`.
- **4c, study it:** the salon dashboard's figures and the Salon stream.

### Between 4c and 5 — The architecture check

The owner's wish (2026-12-20). Once 4c is merged, the code is read against the architecture's principles and decisions 1 to 17, before phase 5 adds more. Done by the builder, to spare the reviewer's tokens; the reviewer checks what it finds, not the whole code.

- **Rules a test can check become tests.** Each table read and written only by its owner in `store/` (decision 15; no test holds this today). No real clock, sleep or random source outside `wiring` and the clock and random modules (hard rule 4). More where a rule turns out checkable.
- **The rest is read**, one principle and decision at a time, and written as a list of findings, each with its file and line and the rule it breaks. One is known already: the conversation's lines for the Chair's changes (`CHANGE_TEXTS`, `CLEARED_TEXTS`) live in `web/live.py`, though decision 15 puts every text in `texts/`. Another: `cast()` and `author_name()` in `store/salon.py` read the agents owner's `Agent` table.
- The reviewer checks each finding; the owner goes through the list: fix, leave (with the reason written down), or move to *Later*. Fixes get a plan of their own if they need one. No features.

**Done (2026-12-21).** Findings and the owner's decisions: `docs/architecture-check.md`. Plan: `docs/superpowers/plans/2026-12-21-architecture-check.md`.

### Between 4c and 5 — The architecture fixes

Every finding the owner marked *fix* in `docs/architecture-check.md`, except F3 (the engine split, below). No features, no change in how a salon behaves; each fix strikes its entry off the known lists in `tests/test_code_rules.py`, which end empty. Built as a phase: the builder fixes everything below the screens, then the reviewer fixes the screens (`web/`) on the same branch.

- **Texts** (F10–F29, F31–F41): every word a Python module shows moves to `texts/`, the commands' help and output included. The prompts must stay the same byte for byte.
- **Owners** (F42–F44): the salon owner stops reading the `Agent` table; the plan settles how agents' names reach it.
- **Time** (F5, F6): the migrations and the live stream's quiet wait take the injected clock.
- **Migrations** (F45): step 2 rewritten in frozen SQL.
- **Routes** (F8, F9): the two resets become changes to resources.
- **Duplicates, workarounds and leftovers** (F4, F30, F46–F56): one copy of each, the design scan out of `cli/`, the simulator's stand-in model out of its command, the leftovers removed.

### Between 4c and 5 — The engine split

F3: `engine/salon_engine.py` (994 lines) holds the beat loop, speaking and the guard, listening, outbursts, the arc's measures and the caps. Phase 5 adds to it, so it is split by concern first, in a plan of its own: the behaviour stays and the golden test does not move. Thirteen lines in other tests change, since they look inside the engine.

### Phase 5 — The Rapporteur, memory and endings — split into 5a to 5d

Split with the owner (2026-12-22), each part with its own plan:

- **5a, the running summary:** the Rapporteur's configuration, its summary, and the summary's place in prompts. First, because today the older part of a long conversation is dropped with nothing in its place, and the endings need the summary.
- **5b, memory:** memory and knowledge notes, agents changing themselves. Before the endings, which have agents update their memory.
- **5c, endings:** silence, wind-down, closing, the transcript, reopening. With its screens, a small wish of the owner's (2026-12-26): on the salon dashboard, *Summary so far* also says when the summary was written (*Summary so far · 14:02*, with the date when it is not from today); with no summary, the heading stays as it is. The card and its live redraw both get their text from `_summary_context` in `web/dashboard.py`, so the time is added there and in the template, not in `web/live.py`; it is already stored (`SummaryView.at`).
- **5d, the map:** the utility model, the opinion map, the cast check, titles and tile lines. Its details are settled when it is planned.

The whole phase:

- The Rapporteur's configuration beyond its model (reasoning effort; the summary's length is a salon setting), and the utility model as a global setting (phase 3c shows the Rapporteur's model only).
- The running summary, and its place in prompts.
- The opinion map on the salon dashboard, and the cast check when a salon is first started (a warning when positions sit too close together); both need the utility model (moved from phase 4, 2026-12-19).
- The utility model's small jobs: one-line summaries for salon tiles, and titles for untitled salons (phase 3b shows the topic, or "Salon 7").
- The silence rule: asking, suggesting to conclude, the Chair confirming; an unattended salon falling silent.
- Graceful wind-down as the salon cap nears.
- Memory and knowledge notes: written mid-discussion and at the end; memory in the agent's configuration, split and editable.
- The ending procedure; the Rapporteur's highlights; the complete transcript exported by the app; reopening to read or to resume, leaning on the summary and memory.
- Agents changing themselves (traits, positions, motivation, assumptions), logged.

### Phase 6 — Files and drawing

- Agent documents: upload, extraction with markitdown, images to the model, the size budget, re-reading on request.
- The Workspace: shared files, agents writing to it, the Rapporteur's report.
- The drawing vocabulary and its SVG renderer.
- The Whiteboard: boards, edit operations, versions, authorship, sliding in and out; download as SVG.
- Avatars: drawn and changed by the agent itself, by the rules of phase 5b for a change (a reason, the guard, the evolution log); the default one.

### Phase 7 — The auto-mode Chair and polish

- The auto-mode Chair, once its behaviour and its relation to the Director are settled.
- Greetings on entry, agents with the same name, the landing page's animation.
- Performance on the Raspberry Pi with a full salon.

### Phase 8 — The final review

The owner's wish (2026-12-20). The whole app read as one, by a fresh session with no plan in hand, once every other phase is merged. Each phase removes its own leftovers (`docs/working-method.md`); this one finds what no single phase could see.

- **Legacy:** code, settings, texts, styles, icons and dependencies nothing uses; two ways of doing one thing; names that no longer say what a thing is.
- **The documents against the app:** the design, the architecture's decisions, the style guide, the README and CLAUDE.md each say what is true now.
- **The tests:** guards broken across the whole app, not only a phase's own; tests that repeat each other.
- **Safety:** every route behind the session, everything a model writes escaped, no secret in a log or in the repository's history, a backup restored on an empty host.
- **A long run on the host:** a full salon for hours with real models, then the database, the logs and the memory looked at.

It ends with a list the owner goes through: fix, leave (with the reason written down), or move to *Later*. It adds no features.

### Later — Continuous integration

- A GitHub Actions job: build the container image, call `/health`, run the check. Not needed while the owner's host builds the image; useful for catching a commit that skipped the check, and for other users' images.

### Later — First-run setup

- The owner's wish (2026-12-12): on its first start the app shows a setup screen where the user enters what `.env` holds today, instead of editing the file by hand. A container cannot write the host's `.env`, and Compose refuses to start without its required values, so this most likely means moving those values into the app: only the address and port stay in `.env`; the password (stored as a hash), the model endpoint and its key are entered on the setup screen and stored in the data folder; the session secret is generated there. Until setup is done, the screen must not be open to anyone on the network: for example, a one-time setup code printed in the log. Weigh against keeping secrets in a secret store (README, option B). Settled before it is built.

### Later — A *General* section in the global settings

- The owner's wish (2026-12-29). Its first setting is the theme: *Light*, *Dark* or *System*. Today the app follows the system.

### Later — More settings the user can change

- The owner's wish (2026-12-29): the settings under *Calls and lengths* that are shown but locked, *Outburst length* first. Each has its limits already, and one mark in the catalog says whether it can be changed; to settle is which of them are safe to open. *Outburst length* went from 60 to 130 the same day (refused above 195, not above 90): two good outbursts of about 125 tokens were lost in 5b's demo. Watch whether outbursts stay short.

### Later — A health check before a salon starts

Asked for by the owner (2026-12-28), to be discussed: when a salon is defined, or just before it starts, the app says whether its settings fit together. The first case: ten agents under a cap of 500,000 tokens. From 5b's demo: a listen call takes about 4,850 tokens and everything else about 6,400 a message, so ten agents take about 50,000 a message, and that cap ends the salon after about ten messages, one for each agent. To settle: what else it checks (a model that does not answer or is slow, a *Summary length* against the conversation's), whether it only warns, and whether it goes by the salons already held.

### Later — A JSON API

- The first use for one may be the diagnosis: the owner asked (2026-12-29) for a stream of what happens in a salon, switched on and off in the global settings. Settled for now: `./causeurs.sh diagnose` prints it, and its service can feed an API as it is.
- A JSON API next to the HTML one, so scripts or another app can drive Les Causeurs: a second presentation layer over the same services, with the same resource URLs. Not in the first version; nothing in it may block one (settled 2026-12-11).

### Later — A decision model as judge

- When a decision model is available on acceptable terms (for a gateway: the host pinned and zero data retention), it joins as a judge behind the `Director` interface: engagement for every agent, dozing ones included, with the rules as fallback (architecture decision 9). Its name and the cap on its input become settings; the decision-model names return to `.env.example`.

## To settle before the phase that needs it

| Question | Before |
|---|---|
| A sixth trait, *openness* (how readily an agent changes its mind)? No listener has yet reported being moved. Settled 2026-12-16: five traits for now. On the watchlist (owner, 2026-12-22): 5b's demo shows whether agents change their minds. 5b's demo (2026-12-28), one salon of four: they do change, and *contrarianism* does not foretell it. The one at 8 changed its positions four times; of the three at 5, one did twice, one once and one never. The one that never did, and was moved once, was also the only one on another model, so the model may count for more than the traits. Tried with the models exchanged (2026-12-29, one salon of 35 messages): the stubbornness went with the model. The agent moved once before was moved nine times and changed its positions three times; the one now on that model was moved six times before and never now, and changed once. It is also the slow model, but that is not why: it reported on 28 messages, as many as the agent that was moved nine times. It took 4 notes where the others took 15 to 20. So two questions: does the trait still add something once the model is known, and should the app say that a model hardly changes its mind? | After more salons, on more than one model, before phase 5 ends |
| Should a view rest after it has changed, as a trait does (10 messages)? In 5b's demo (2026-12-28) one agent changed its positions four times in three minutes, each time for an argument it named, mostly by adding a condition to the same line, which grew long. One agent in one salon is too little to go by (owner and reviewer). The second salon (2026-12-29), four agents and 35 messages: six changes by three agents, two or three each at most, and every one added a line or a condition; none gave up a line without a longer one in its place. Look at: how often each agent changes a view, whether lines only grow, and whether the agents still disagree after two or three salons. If lines only grow, a rest alone does not cure it; also to weigh: a smaller size for a view (300 tokens today), or a change that must give up a line to add one. | After more salons, before phase 5 ends |
| Should the salon's phase be steadier? In 5b's demo (2026-12-29) it changed 13 times in 35 messages, twice within a second. Agents never read it, so only the user is misled; *early agreement* looks at it too. | Before phase 5 ends |
| Do agents bring up earlier salons as people do, or do they recite their notes? 5b's demo did not settle it. | After more salons, before phase 5c, whose endings add to the notes |
| The auto-mode Chair: its parameters, and how it works with the Director | Phase 7 |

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
