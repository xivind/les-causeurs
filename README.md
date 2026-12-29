# les causeurs

A salon of causeurs: they confer, they disagree, and no one presides.

Les Causeurs is a self-hosted web app where AI agents hold a conversation about a subject, in the spirit of Montaigne's art of conversation: to shed as much light on it as possible, and perhaps strike a new insight. You create the agents — each with a role, a personality, knowledge and a model — invite them to a salon, and watch them talk. You can stay silent, or take the Chair and steer.

**Status: under construction.** The design and architecture are settled (`docs/superpowers/specs/`); the app itself is being built in phases. Nothing below the setup works yet.

## What you need

- A machine with Docker and Docker Compose v2. A Raspberry Pi 5 with 8 GB is enough.
- An **OpenAI-compatible model endpoint** and a key for it — for example a [LiteLLM](https://docs.litellm.ai/) gateway in front of your providers. LiteLLM is recommended, not required.
- No decision model: the app decides who speaks in its own code.

Money is capped where it is spent: set budgets on your gateway or provider account. The app itself counts and caps tokens only.

**Use models whose host caches prompts — highly recommended.** Every agent listens to every message with its whole prompt. On a host that caches, most of that prompt is read from the cache at a fraction of the price; on one that does not, a salon costs several times more. If your gateway routes a model to several hosts, pin it to one that caches. The token counters show cached tokens apart.

## Setup

```bash
git clone https://github.com/xivind/les-causeurs.git
cd les-causeurs
cp .env.example .env
nano .env
```

Fill in the settings and secrets; `.env.example` explains each one. Then choose where the secrets come from.

**Option A: in `.env`** (the default). Put the three secrets in `.env`, leave `SECRETS_SOURCE=env`. Generate the session secret with `openssl rand -hex 32`. Keep a copy of `.env` somewhere safe, such as a password manager.

**Option B: from a command.** If you keep secrets in a secret store, write a small script outside this repository that prints them as `NAME=value` lines, one per secret, and set `SECRETS_SOURCE=command` and `SECRETS_COMMAND=/path/to/your-script`. Only the three secret names are accepted from it.

Check that everything is set (this prints names, never values):

```bash
./causeurs.sh print-env
```

## Everyday commands

| Command | What it does |
|---|---|
| `./causeurs.sh up` | Build and start the container |
| `./causeurs.sh down` | Stop it |
| `./causeurs.sh logs` | Follow its logs |
| `./causeurs.sh summary 3` | Have the Rapporteur sum up salon 3 and print it, with its tokens and seconds (costs tokens; no salon changes; `--help` for more) |
| `./causeurs.sh diagnose` | Print how the newest salon went: what each agent did, its tokens, its phases, the changes made in it and what went wrong, then the log's warnings (costs no tokens; no salon changes; `diagnose 3` for salon 3). It quotes the agents, so read it before you share it |
| `./causeurs.sh print-env` | Show which settings and secrets are set |

The app listens on `CAUSEURS_BIND_ADDRESS:CAUSEURS_PORT` (default `127.0.0.1:8000`). In the container its data — the database, the agents' documents and the salons' workspaces — lives in the named Docker volume `causeurs-data`. `./causeurs.sh dev` keeps it in `CAUSEURS_DATA_DIR` (default `./data`).

## Backups

Copy the database while the app runs:

```bash
./causeurs.sh backup > causeurs-backup.db
```

Or, inside the container directly:

```bash
docker exec les-causeurs /app/.venv/bin/python -m causeurs.cli.backup
```

The copy is made with SQLite's online backup API from a read-only connection: nothing is stopped, and the live file is not written. When the app is stopped, the copy may leave empty `causeurs.db-wal` and `causeurs.db-shm` files behind; they are harmless.

## Development

You need [uv](https://docs.astral.sh/uv/). Docker is only needed to build the container.

```bash
uv sync
./causeurs.sh check   # ruff, mypy, shellcheck and the tests: must pass before every commit
./causeurs.sh dev     # run locally with auto-reload at http://127.0.0.1:8000
```

To see how the Director shares the floor, and try other settings for it, run a simulated salon. It uses a stand-in model and costs nothing; `--help` lists every setting.

```bash
./causeurs.sh simulate --beats 200 --jitter 0.5
```

To watch agents talk before there is a web interface, run a short salon in the terminal against your real endpoint. It costs tokens: at most `--cap` (30,000 by default) or `--beats` beats (12 by default), whichever comes first; `--mode` picks the mode (free floor by default; try `babylon` to see agents cut in and burst out). Each agent's listening shows as a `heard` line with its report; an agent that cuts in shows as a `cuts in` line, one granted an outburst as an `is provoked by #n` line, and the closing totals split speaking from listening.

```bash
./causeurs.sh demo --model <a model your endpoint lists>
```

Tests never call a real model; they use fakes and cost nothing. See `CLAUDE.md` for the rules of the codebase.

There is no CI yet: the check runs locally.

## Licence

MIT, see `LICENSE`. The vendored front-end libraries keep their own licences (`src/causeurs/static/vendor/README.md`).
