# How we work

How Les Causeurs is built by three parties, and what phases 1 to 2g taught us. Written down so the method survives a new session, a new model or a new project. The rules themselves are in `CLAUDE.md`; this file says why they are there and how the pieces fit.

## The three roles

- **The owner** decides. Settles open questions, approves plans, runs what needs the real host (real models, real tokens, the container), merges and pushes. Does not need to read every plan line: the method is built so that trust is checked, not assumed.
- **The reviewer** is a strong model. With the owner it writes the design, the architecture and the roadmap; alone it writes each phase's plan and reviews the result. It also builds the presentation layer directly, since that needs a browser and judgement more than volume.
- **The builder** is a cheaper model in a coding agent (opencode). It builds everything below the presentation layer, task by task, from the plan. It writes most of the code.

The split puts the expensive model where mistakes are expensive (deciding, specifying, checking) and the cheap one where the work is long but well defined.

## Before any code

1. **A design** (what and why), **an architecture** (how, as numbered decisions that bind every plan), and **principles**, all decided in conversation with the owner, never by one side alone.
2. **A roadmap** of small phases. Each phase ends with the app working and the check green. A phase that grows is split (phase 2 became 2a to 2g); a split is cheap, a half-built phase is not.
3. **`CLAUDE.md`**: hard rules (never broken, stop and ask instead), working rules (think first, keep it simple, change only what you must, work towards a check), and the builder's workflow.
4. **One command that checks everything** (`./causeurs.sh check`: lint, format, strict types, shellcheck, tests). "Done" means this command exits 0.

## A phase, step by step

1. **Settle the open questions with the owner first.** Write the answers into the plan under *Settled with the owner*, and the reviewer's own judgement calls under a separate heading the owner may veto.
2. **Spike before planning.** The reviewer tries the hard parts in a throwaway branch: the algorithm, the figures a golden test will expect, whether each planned test fails without its code. Plans then carry proven numbers and proven tests, not guesses.
3. **Write the plan** (`docs/superpowers/plans/`). It says *what* and *how to check it*; the builder writes *how*. Each task gives exact names, signatures and types at the interfaces, exact texts character for character, and each test with what it asserts. Code only where an assertion is subtle. It names every existing test a task changes; any other change is a stop. It says which tasks may move the golden test, and that anything else moving is a stop.
4. **A Review Focus list**: the few behaviours that matter most, each with its tests and the exact code it guards.
5. **A fresh-agent check of the plan.** A new session reads the plan as the builder would and reports gaps, contradictions and unclear steps. It finds real problems almost every time.
6. **Hand over** with a short start prompt for the builder and, written at the same time, the review prompt for a fresh reviewer session (on a shared note board).
7. **The builder builds**: its own branch, one task at a time, test first (see it fail for the right reason), one commit per task, the check's exit code in each progress-log entry. It proves each Review Focus test by breaking the code it guards and logging the failure. On any gap it writes it in the log and stops. It never merges.
8. **The review**, in a fresh session:
   - Run the check with every cache cleared (a stale lint cache once hid an error).
   - Compare exact texts, figures and the golden test against the plan, by script where possible.
   - Break the Review Focus code again yourself. Then break guards the plan did not name: that is where surviving mutations hide.
   - Read by hand the paths the plan left without a behaviour test.
   - Send all fixes in one note; review the builder's reply the same way.
   - Say plainly of each minor remark whether it is a real problem. A wrong docstring or comment is one; the reviewer fixes such text directly instead of a builder round.
9. **The owner's demo** on the host with real models, looking at what the plan named. Its numbers and surprises become notes in the roadmap, and often the next phase.
10. **Merge.** The owner runs git from the reviewer's commands (short lines, one at a time). The reviewer updates the roadmap's *Now* and posts the next hand-off.

## What we learned

- **A test that passes without its code tests nothing.** Proving each important test by breaking its code caught this in phase 2b and has paid off in every phase since.
- **Mutate what nobody named.** In 2f the plan's own list was clean, but two unnamed guards survived mutation.
- **A command is tested as it is run.** A command passed every test through its function and did nothing when run (no `__main__` block).
- **HTML tests do not prove a screen.** Anything the browser shows gets a look by a person.
- **Many review findings are flaws in the plan, not the build.** The reviewer owns them, fixes the plan's method, and does not blame the builder.
- **Real runs find what simulations cannot.** The 2f demo found a numbering bug from 2a; the 2e demo showed the blunt contrarian dominating, which became 2g.
- **Exact texts and golden figures make review fast.** Anything exact can be checked by script; anything vague costs a discussion.
- **Explain costs with the app's own numbers** (tokens from a real call), never in the abstract.
- **State lives in files, not in a session.** The roadmap's *Now*, the plan's progress log and the reviewer's memory let any fresh session pick up where the last one stopped.
