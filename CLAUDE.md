# CLAUDE.md

Guidance for AI coding agents (Claude Code, opencode or any other) working in this repository. Read it fully before changing anything.

Two roles appear below. **The builder** is the agent that implements a plan, task by task. **The reviewer** is a stronger model that writes the plans and reviews each finished phase with the owner. If you were given a plan to implement, you are the builder.

## Project

Les Causeurs is a salon of AI agents: they confer about a subject to shed as much light on it as possible, while a human Chair watches or steers. Single user, password only, one Docker container, runs on a Raspberry Pi 5.

Stack: Python 3.11, FastAPI, Jinja2, htmx with server-sent events, Bootstrap 5, SQLite through Peewee. No Node, no npm, no JavaScript build step.

## Read first

1. This file.
2. `docs/superpowers/specs/2026-12-04-les-causeurs-design.md`: what the product does and why.
3. `docs/superpowers/specs/2026-12-05-les-causeurs-architecture.md`: how it is built. Every decision there is binding.
4. `docs/roadmap.md`: the phases, and where the work stands.
5. `docs/style-guide.md`, when your work shows anything in the browser: how the app looks, moves and speaks, in the tokens' names.
6. The plan you are implementing (`docs/superpowers/plans/`) and its progress log.

## Where things live

| Path | Contents |
|---|---|
| `src/causeurs/` | The application package, in layers (architecture decision 15): `web/` and `cli/`; `services/`, `engine/`, `actions/`; `facts/`, `rules/`, `modes/`, `texts/`, `prompts/`; `store/`, `llm/`. `wiring.py` builds the parts; `web/app.py` holds `create_app()`. |
| `src/causeurs/static/css/` | The design tokens: `tokens.json` is the source; `tokens.css` is written from it by `python -m causeurs.cli.tokens css`. Never edit `tokens.css` by hand. |
| `src/causeurs/static/vendor/` | Vendored front-end libraries. Never edit them; see its `README.md`. |
| `tests/` | All tests. |
| `config/` | Runtime configuration shipped with the app (the log config). |
| `scripts/lib.sh` | Shared shell functions for `causeurs.sh`. |
| `docs/roadmap.md` | The build phases and where the work stands. |
| `docs/style-guide.md` | The design profile: colour, type, space, motion, icons, writing. |
| `docs/working-method.md` | How the owner, the reviewer and the builder work together, and what we learned. |
| `docs/superpowers/specs/` | The design and the architecture. |
| `docs/superpowers/plans/` | Implementation plans, one per phase, each with a progress log. |

## Commands

- Install: `uv sync`. Add a package with `uv add <name>` (`uv add --dev <name>` for tools). Never edit `uv.lock` by hand.
- **The check:** `./causeurs.sh check` runs ruff (lint and format), mypy (strict), shellcheck and pytest. It needs no secrets.
- Format: `uv run ruff format .`
- One test: `uv run pytest tests/test_health.py -v`
- Run locally: `cp .env.example .env` once and fill it in, then `./causeurs.sh dev`, and open http://127.0.0.1:8000.
- Container: `./causeurs.sh up`, `./causeurs.sh down`, `./causeurs.sh logs`. Docker may not exist on the development machine; the owner verifies container changes on the host.

## Hard rules

These are not negotiable. If a task seems to require breaking one, stop and ask.

1. **The check passes before every commit.** Never commit with a failing check. Never delete, skip, weaken or mark a test as expected to fail to make the check pass. Never add `# type: ignore` or `# noqa` without a comment on the same line saying why.
2. **No real model calls in tests.** Tests use the fake model client and the fake decision client. Tests marked `live` call real endpoints and cost tokens: only the owner runs them.
3. **Exactly one Uvicorn worker.** The engine lives in the web process; a second worker would run a second engine on the same salon.
4. **Time and randomness are injected.** Code never calls `time.time()`, `datetime.now()`, `asyncio.sleep()` or `asyncio.wait_for()` on real time, or `random` directly, except in `wiring.py`, `clock.py` and the commands (`cli/`); it uses the clock and random source it is given, so tests can control them. Datetimes are timezone-aware UTC.
5. **Write first, then publish.** A message, state change or counter is stored in the database before any event about it is published to browsers.
6. **Salon events and admin feedback stay apart.** What agents see (salon events, the transcript) never contains admin feedback (toasts, errors, settings changes), and toasts never carry salon content.
7. **The prompt order is load-bearing.** Prompts are assembled in the order fixed in architecture decision 6, so the provider's cache stays valid. A test pins that order; do not change it without the reviewer.
8. **Model output is untrusted.** Never render HTML or SVG written by a model. Text is escaped (Jinja autoescape stays on). Drawings and avatars are rendered from our own drawing vocabulary.
9. **Tokens only.** Counters and caps are in tokens. No prices or money anywhere in the app.
10. **Public repository.** Never commit secrets, tokens, personal paths, hostnames, or names of the owner's other projects. Secrets live in `.env` (git-ignored); `.env.example` holds names only.
11. **Only the planned dependencies.** Add a package only when the plan names it. Anything else: stop and ask.
12. **No Node, no npm, no build step.** Front-end libraries are vendored files.

## Working rules

Adapted from the guidelines at https://github.com/multica-ai/andrej-karpathy-skills/blob/main/CLAUDE.md, written in our own words.

1. **Think before you code.** Say what you assume. If a requirement can be read in more than one way, or something is unclear, stop and ask instead of guessing. If you see a simpler way, say so.
2. **Keep it simple.** Write the least code that does what was asked. No extra features, no abstractions for code used once, no options nobody asked for, no handling of cases that cannot happen.
3. **Change only what you must.** Do not tidy, reformat or refactor code next to your change. Match the existing style. Remove only what your own change made unused; mention other dead code instead of deleting it.
4. **Work towards a check you can run.** Turn each task into something verifiable, usually a test that fails first and passes after. Run the check, and do not call a task done until it passes.

## Who builds what

- **The reviewer designs and plans, the builder builds, the reviewer reviews.**
- **A plan says *what* and *how to check it*; the builder writes *how*.** Each task gives exact names, signatures and types at the interfaces, exact texts, and the tests: what each asserts, with code only where the assertion is subtle. The implementation is the builder's, except a subtle algorithm, which the plan describes in prose and gives as code only when a spike has proven it.
- **A task that can only be explained by writing its code is too big, or its interface unclear.** The reviewer splits it rather than writes it.
- **The front end is the reviewer's, built directly:** the presentation layer (templates, CSS, JavaScript, the htmx wiring, and the routes that render them). The builder builds everything below it and tests it without a browser, and the commands (`cli/`), which print text and need no browser. The contract between the two is the services' functions (names, parameters, the facts they return, their errors and messages) and the hub's events; the plan fixes it exactly. Within a phase, the builder builds and tests the services first, the reviewer reviews them, then builds the screens on top. A gap in the contract found while building a screen is logged as a gap in the plan.
- **Where each one's commits go** (owner, 2026-12-20). The reviewer commits plans, roadmap notes and other documents directly on `main`; there is no planning branch. The builder starts its phase's branch from `main` as pushed, without an upstream (`git fetch origin`, then `git switch --no-track -c <phase-branch> origin/main`), and never commits to `main`. The owner sets the upstream when pushing the builder's branch, and merges.

## How the builder works

- **Follow the plan, task by task, in order.** Each task is test-first: write the test, run it and see it fail for the right reason, write the code, run it and see it pass, run `./causeurs.sh check`, commit.
- **One commit per task**, on the phase's branch (named in the plan). Never commit to `main`, never push, never merge: the owner does that after review.
- **Exact texts are exact.** When the plan gives a name, message, label or value, use it character for character.
- **Gaps and contradictions: stop.** If the plan is unclear, contradicts itself, contradicts this file or the architecture, or a step fails in a way the plan does not cover, write it in the progress log and stop. Do not work around it.
- **The progress log is honest.** After each task, at most 15 lines: what was done, the commit, the check result, any deviation from the plan and why, anything left undone, open questions. A planned test that was not written is a deviation.
- **A command is tested as it is run.** Every module in `cli/` has at least one test that runs it in a subprocess with `python -m causeurs.cli.<name>`, not only through its `main()` function. (In phase 2b the backup command passed every test and did nothing when run: it had no `if __name__ == "__main__":` block.)
- **UI is not proven by HTML tests.** For a task that changes what the browser shows, write in the log "Needs a browser check:" and what to look at. The task is not finished until the reviewer or the owner has looked.

## Conventions

- Everything in English: code, comments, commit messages, documentation, UI text.
- Type hints everywhere; mypy runs in strict mode.
- A docstring for every module and for any function whose purpose is not obvious from its name. No inline comments unless the logic is truly not obvious.
- Logs: `2026-12-05 01:37:19 - INFO - Salon paused: Ogden and Richards` (`config/uvicorn_log_config.ini`). No emojis in logs. Never log secrets or whole prompts.
- Commit messages: a short summary line in the imperative ("Add the name generator"), a blank line, then why, if it is not obvious.

## Communication

- Be concise. Short sentences, no filler, no restating what is written here.
- Progress updates are one or two sentences.
