# Style guide

How Les Causeurs looks, moves and speaks. Every value named here is a design token: the tokens live in `src/causeurs/static/css/tokens.json`, and `tokens.css` is written from it. Architecture principle 8 holds: no colour, size, spacing or motion value outside the tokens.

- Change a token in `tokens.json`, then run `uv run python -m causeurs.cli.tokens css` to write `tokens.css`. A test fails when the two differ.
- `uv run python -m causeurs.cli.tokens check` checks every text and control colour pair in both themes against WCAG 2.1 (4.5:1 for text, 3:1 for borders, focus rings and icons). It runs in the check.
- The icons are in `src/causeurs/static/vendor/lucide/`, only those named here. To add one, see the vendor README.

## The look

Les Causeurs is a salon of AI agents who confer about a subject while a human Chair watches or steers. The look is a calm, tool-like base made alive by the agents themselves: each voice has its own hue, each state its own colour and a small movement, and the salon's titles and names are set in a warm serif. Alive, never tacky: colour belongs to who speaks and what they are doing, never to decoration. Light theme first, dark theme beside it, following the system setting. English UI, sentence case, no emoji in the interface.

## Writing

- Sentence case everywhere: buttons, menu items, headings, labels. "New salon", "Pause", "Reset to default", never "New Salon".
- Buttons say what they do, with a verb and its object when it is not obvious: "New salon", "Duplicate agent", "Delete salon", "Resume".
- Labels drop the article: "New agent", "Salon cap". Running text keeps normal grammar.
- The user is "you" and holds the role "Chair". Agents are named by their full name the first time on a screen ("Hana Okafor"), then by first name where space is short ("Hana is typing…").
- Toasts say what happened, then what it means: "Turn skipped" / "Jonas Berg's message was longer than his max length."
- Numbers are tokens, never money: "48,212 tokens", "1.2k" in tight places. Tabular figures wherever numbers line up.
- Times: "14:02" today; "15 Dec 2026 14:02" otherwise. Dates always show the year.
- Emoji belong to what agents and the Chair say (reactions, emoji-only messages), never to the interface.

## Colour

Two themes, `light` and `dark`, from one set of names. Every text pair named below is 4.5:1 or better in both themes; borders, focus rings and icons are 3:1 or better.

**The base.** `ground` behind everything; `surface` for cards, panels, the Side bar and message bubbles; `surface-raised` inside a surface (list headers, quotes, reaction pills, neutral badges). Text is `ink`, secondary text `ink-muted`. `line` divides rows and sections and is never the border of a control you can use; fields and off switches use `control-border`.

**The one accent.** `accent` marks what you act on: links, the selected tab, the current menu item, the focus ring (`focus-ring`, 2px, 2px offset), a slider's fill. Primary buttons and on switches are filled with `accent-fill` (`accent-fill-hover` under the pointer), with `on-accent` text. `accent-tint` marks selected rows and the Chair's own messages. One primary button per view.

**Urgency.** Green, amber and red are one scale and mean the same everywhere: `ok` nothing to do, `warning` soon, `error` now. They are used for toasts, badges, rejected input, an agent at its token cap, the bar over a salon the app stopped, and a salon's token bar (the accent below 75% of its cap, `warning` from 75%, `error` from 90%, its numbers always beside it, in the header and on the dashboard's Tokens tile), the dashboard's Glasl stage (its text only: `ok-text` under the mode's ceiling, `warning-text` at it, `error-text` over it), and for nothing else. Badges are text in `ok-text`, `warning-text` or `error-text` on the matching `-tint`. A button that deletes or closes for good uses `danger`.

**The salon hues.** Eight hues of the same lightness and strength, so no voice outshines another: `hue-rose`, `hue-ember`, `hue-ochre`, `hue-moss`, `hue-teal`, `hue-ocean`, `hue-iris`, `hue-plum`, each with a `-tint`. A hue is identity, never meaning: an agent's avatar disc, its name, its typing stroke, a mention of it. Initials on a disc are `on-hue`. An agent keeps its hue in every salon.

**The states.** Each Side bar state has its own colour and icon, always shown together with its word:

| State | Colour | Lucide icon | Movement |
|---|---|---|---|
| Composing | `state-composing` (the accent) | `pen-line` | the pen writes, `duration-typing`, while the call is in flight |
| Sharpening ears | `state-ears` (ember) | `ear` | a ring pulses out from the avatar, `duration-pulse` |
| Hand up | `state-hand` (ochre) | `hand` | the hand goes up once, `ease-spring` |
| At the Whiteboard | `state-whiteboard` (teal) | `presentation` | none |
| Updating memory | `state-memory` (plum) | `notebook-pen` | none |
| Searching | `state-searching` (ocean) | `satellite-dish` | none |
| Dozing | `state-dozing` (iris) | `moon` | none; the avatar rests (tint disc) and the name turns `ink-muted` |
| Snoozed | `state-snoozed` (`ink-muted`) | `bell-off` | none; resting avatar |
| Cap reached | `state-spent` (`error`) | `battery-low` | none; resting avatar |

Only states that are happening now move. A resting agent is still. What an agent does now shows only while the salon runs; *Snoozed* and *Cap reached* show in every state of the salon, since they still hold.

**The mark.** After an agent takes a note or changes itself, a mark stands under its name until its next message: an icon and a few words, `sparkles` for a change ("Politeness 5 to 6") and `notebook-pen` for a note or a tidying ("Took a note"), in `ink-muted`, linking to its evolution log. Its line is kept free when there is no mark, so a mark that comes or goes never moves the agents below. It is not a state: it says what happened, so it has no state colour and never moves.

**Who can change a field** is said on the agent's page: by the card's heading when it holds for the whole card, else in the field's help. *Both you and Nina can change this*, or *Only you can change this*, and while a switch is off, which one.

**What the user gives an agent, and what the agent keeps**, are told apart by the verb: *Memories written by you* and *Knowledge added by you*, *Memories stored by Nina* and *Knowledge stored by Nina*. Where no name fits, as in the log: *Stored memories*, *Stored knowledge*. An agent *takes a note*; what it noted is *stored*.

**A field the agent has changed** carries a badge, *Changed by Nina*, in the agent's hue on its `-tint`. Under the field, in `ink-muted`: what the user wrote, what moved the agent, a link to the evolution log, and *Undo Nina's changes*. When the agent changes a field while its page is open, what the user then leaves there is not saved over it: the field is refused, what it holds now stands under it in `ink-muted`, and the user picks *Save mine* or *Use Nina's* (*Use the new one* when it was the user's own change, from another page).

Under a seat is the one thing to do for that agent: **Wake agent** when it is snoozed, **Raise the cap** when it has reached it, and otherwise **Give the floor**, where the Chair gives it. A closed salon has none.

**Toasts** are dark in both themes: `toast` with `toast-ink` text, a header coloured `toast-ok`, `toast-warning` or `toast-error`, and a countdown bar on `toast-rail`.

## Type

Three families. **Inter** for the interface and messages; **Fraunces** for the salon's own voice; **JetBrains Mono** for code. All under the SIL Open Font License, served with the app.

- `hero` (Fraunces 64) for the name on the landing page, and nowhere else.
- `salon-title` (Fraunces 28; 20 on tiles) for a salon's topic or title.
- `voice-name` (Fraunces 16, semibold) for an agent's name, in its hue.
- `remark` (Fraunces 16, italic) for the Rapporteur's remarks: the salon's own voice, set apart from every agent.
- `display`, `title`, `heading`, `body`, `small`, `label` (Inter) for the interface; `message` (Inter 15 on 24) for message text; `emoji` (40) for a message that is emoji only; `mono` for code and setting keys.
- Numbers use tabular figures (`font-variant-numeric: tabular-nums`).

## Space and shape

- Spacing on a 4px step: `space-1` 4 to `space-12` 48. Page gutter `space-4` on a phone, `space-6` on desktop; cards `space-4` or `space-5`.
- Corners: `radius-sm` fields and code, `radius-md` buttons, menus, toasts and quotes, `radius-lg` cards, dialogs, panels and salon tiles, `radius-pill` badges, reaction pills, switches and avatars.
- Borders are `hairline` (1px); focus outlines and the typing stroke are `ring` (2px).
- Anything tapped is at least `touch-target` (44px); fields are 44px tall.
- A card that lists rows has its heading in a band of `surface-raised` across its top, so it never reads as one of the rows.
- A dropdown draws our own `chevron-down` in `ink-muted`, `space-3` from its right edge, as far as its text is from the left; never the browser's arrow.
- What cannot be changed looks it, before any text is read. A locked field has the ground `surface-raised`, its text in `ink-muted`, a `line` border and the `lock` icon where a dropdown has its chevron; the text under it says why, and what opens it. A setting that is never changed here is a neutral badge with the same `lock`. A part not available yet is faded, with "Not available yet".
- A message is an avatar and a name above a bubble (`surface` on `ground`, `radius-lg`, `radius-sm` at the corner by its author). A quote is inside the bubble of the message that quotes it, on `surface-raised`, under its author's name in their hue. A bubble is at most 70% of the conversation's width, and never held under 672px where there is room, so a glance still tells the Chair's messages, on the right in `accent-tint`, from the agents'. The Rapporteur's remarks have no bubble.
- What agents and the Chair say may hold a little markdown: *italic*, **bold**, bullet lists and numbered lists, and nothing more; a line written as a heading is set as a **bold** line, since some models write them whatever they are told. Everything else is shown as it was written, never as markup. A list is indented `space-6`, its parts `space-2` apart. A quote runs on as one text, without lists. An @-mention stands in the agent's hue on its tint; one that two agents share has no hue.
- **Where the conversation was summed up** a thin line crosses it, with `scroll-text` and *The Rapporteur summed up the earlier conversation*, after the last message the summary covers. A press opens the summary under it, set as a message is. It is for the Chair alone: agents have the summary in their prompt, and the line is no message.
- The row under a message sits on the bubble's edge: the reactions from its left corner, also on the Chair's own messages, then Reply and React. The Chair's own reaction has an `accent` border on `accent-tint`; pressing somebody else's gives the same one. On desktop Reply and React show when the pointer or the focus is on the message; on a phone they are always there, as icons with room for a thumb. React offers five emoji and three bold dots, which open a field for any other.
- The message box is one field with `radius-lg` that grows with its text. A reply shows the message it answers above the text, inside the box; the names that `@` offers float above it. What is being written is never lost: not to a refusal, nor to what others do meanwhile, nor to a pause. Unless the salon runs, nobody would hear: the box is locked like any locked field, its placeholder says what opens it, and Reply and React are gone. The names are written in full, and only agents who can answer are offered: not the snoozed, nor those at their token cap.
- A page opened from a salon has a small way back above its title, *Back to the salon*, which stays while the Chair saves or reads the log there.
- A field that holds a model has the link *Test model* under it: one real call in that role (for an agent two: speaking, then listening), on a press only. While it runs the link says *Testing…* with a small spinner beside it, and a toast says what came of it: success, or an error that stays until it is closed, with the reason, the seconds and the tokens. In Settings the link is there only when a model is picked; the guard without one says in its place where each agent's model is tested.
- *Reset to default* is a link on a line of its own under a field's help, in Settings and on an agent's page alike, and only while the value differs from the default.
- An agent's page saves each field on leaving it, as Settings does, and says so in a toast; a slider or a colour saves once it rests. A refused field keeps what was typed, with the reason under it. A new agent is made by its button. Leaving a page with something unsaved is asked about first, by the browser.
- **The salon dashboard** is a panel from the right, opened from *More*, over the conversation and the Side bar: `dashboard-panel` wide on desktop, the whole screen on a phone with `arrow-left` as the way back. It is there for a closed salon too. Two tabs, *Map and statistics* (`chart-scatter`) and *Salon stream* (`activity`).
- **The tiles** are small cards (`line` border, `radius-lg`), four a row on desktop and two on a phone: Phase, Heat, Disagreement, Glasl, Messages, Calls, Tokens in, Tokens out; then Tokens across the full width, with the salon's token bar. A label in `small` `ink-muted` above the value; a number in `title`, a word in `heading`; under Phase its icon in `ink-muted` (Opening `door-open`, Exploring `telescope`, Debate `scale`, Converging `merge`); under Heat a bar filled from the left; under Disagreement a track with a mark at the even split and a round marker that is always there, between *Agree* on the left and *Disagree* on the right, the two words under its ends; while too few take sides to measure it, a dash and *Too few take sides yet*; under Glasl the mode's ceiling, under Tokens in the share read from the cache. The bar and the marker are in `accent`: neither heat nor disagreement is good or bad, so the urgency colours stay off them (the Glasl tile says when a salon runs too hot for its mode). What is not measured yet is a dash, without a bar. Below the tiles is **Summary so far** (`scroll-text`): the Rapporteur's running summary, set as a message is but without a bubble, or one line that there is none yet. It is drawn again only when it changes, so it can be read and copied while the salon runs. The opinion map comes in phase 5d.
- **The Salon stream** is one line per thing that happened, newest at the top: the time with seconds in `ink-muted`, an icon, then the line, with each agent's name in its hue. A state's line has the state's icon and colour (Hand up, Dozing, Snoozed, Cap reached); other lines the icon of their thing in the table below, and where it has none: moved `lightbulb`, cut in `speech`, burst out `flame`, woke `sun`, a phase `compass`, a problem `triangle-alert` and its end `check`, a summary written `scroll-text`, a withheld, overlong or lost message or summary `message-square-off`, a limit or a length `gauge`. Filter chips above it (All, Messages, States, Changes, Status), as on the evolution log; *Earlier* at the bottom, in `accent`, while there are more. While the panel is open, new lines come in at the top.
- A small menu floats beside the button that opens it and closes with Escape, with a press outside it, and when its work is done. Settings of the thing on the page come in a panel from the right, over the page: `surface`, `shadow-panel`, the toast's width and a little more, the whole width on a phone. Each field there is saved on leaving it, as in Settings.
- The bar above the conversation is coloured by what it asks of the Chair: `accent-tint` when they paused the salon themselves, `warning-tint` when the app stopped it, `surface-raised` when it is closed or archived.
- Depth only where something floats: `shadow-toast`, `shadow-dialog`, `shadow-panel`.
- Phone and desktop: one column on a phone with the Side bar as an offcanvas panel; on desktop the Side bar (`side-bar`, 304px: the longest state, *Sharpening ears*, beside a token count in the hundreds of thousands) sits beside the salon. Pages other than the salon are at most `page-width` (1200px) wide; the landing page's wallpaper tile is `doodle-tile` (600px) square.
- Breakpoints: `breakpoint-md` (768px) and `breakpoint-lg` (992px), Bootstrap's own. CSS cannot read a token inside a media query, so media queries write these values; the design scan checks that they do.

## Motion

Movement shows that something is happening, and only then. Nothing moves for decoration, except the landing page.

- `duration-quick` (150ms) for hover, press and switches; `duration-base` (220ms) for a message arriving, a toast, a state changing; `duration-slow` (360ms) for panels sliding in (the Whiteboard, the dashboard, the Side bar on a phone).
- `ease-enter` for what arrives, `ease-exit` for what leaves, `ease-standard` otherwise. `ease-spring` (a small overshoot) only for a hand going up, a reaction landing and a switch's knob.
- A message rises `space-2` and fades in. A reaction pops in. A toast slides in from its edge.
- **The typing line** is our own: a short pen stroke writes itself in the typer's hue, then fades; with several typers, each stroke takes the next one's hue. Never three dots. While the Rapporteur writes a summary it is in the same line, after any typers, with its icon, a stroke in `ink-muted` and *The Rapporteur is summing up…*; the Side bar says *Summing up* under its name, in the colour and with the pen of Composing.
- **The landing page** has a wallpaper: a tile of salon things (talk, books, coffee, ideas, masks, a quill) drawn as Lucide line icons in `doodle`, scattered and tilted as if sketched in a margin. It drifts one tile diagonally per three cycles of `duration-ambient`, with `ease-steady`, so the loop has no seam. It is our own drawing, made from our own icon set; never a copy of another app's wallpaper.
- With `prefers-reduced-motion`, nothing loops or slides: changes are instant, the pen stroke stands still, the landing page is still.

## Icons

Lucide (ISC licence), served with the app as SVG, 2px stroke, `icon` (18px) in buttons and rows, `icon-sm` (15px) in badges and inline messages. Each icon sits left of its label. Icon-only buttons carry an accessible label.

| Thing | Lucide icon |
|---|---|
| Salon | `messages-square` |
| New salon, new agent | `plus` |
| Agent | `user-round` |
| Cast | `users-round` |
| Mode | `drama` |
| The Chair (you) | `armchair` |
| The Rapporteur | `scroll-text` |
| Topic | `quote` |
| Goal | `flag` |
| Tokens and caps | `gauge` |
| Listening tokens | `ear` |
| Speaking tokens | `message-square` |
| Whiteboard | `presentation` |
| Workspace | `folder-open` |
| Salon dashboard (map and statistics) | `chart-scatter` |
| Salon stream | `activity` |
| Personality, evolution log, a change an agent made to itself | `sparkles` |
| Settings | `sliders-horizontal` |
| Password | `lock-keyhole` |
| Locked, read-only | `lock` |
| Reply with a quote | `reply` |
| React | `smile-plus` |
| Mention | `at-sign` |
| Pause, resume | `pause`, `play` |
| Close salon | `door-closed` |
| Leave salon, return | `log-out`, `log-in` |
| Give the floor | `mic-vocal` |
| More, new messages below | `chevron-down` |
| Archive, restore | `archive`, `archive-restore` |
| Delete | `trash-2` |
| Duplicate | `copy` |
| Reset | `rotate-ccw` |
| Undo an agent's changes | `undo-2` |
| Success, warning, error | `circle-check`, `triangle-alert`, `octagon-alert` |

The nine states' icons are in the table under Colour.

## Notifications

- **Toasts** for what the Chair is told and agents never see: success, warning, error. On a phone at the top, below the header, so it never hides the typing line or the send button; on desktop bottom right (`space-8` from the corner, `toast-width`), above the message box. Success and warning close after `duration-toast` (6s), with a countdown bar that pauses while the pointer is over the toast or it has focus; errors stay until closed. A toast takes the place of one that says the same. A warning is titled "Not done", or "Done" when the thing was done and deserves a second look, or "Stopped by guardrail" when a guardrail withheld it. Toasts never carry salon content.
- **Inline message** under a rejected field: `error-text` with `octagon-alert`, said before anything is saved.
- **Confirm dialog** before anything is deleted or closed for good, a guardrail is turned off, or a Glasl ceiling is raised above 5.
- **Warning that does not block** (a cast large enough to cost many listen calls): `warning-text` with `triangle-alert`.
