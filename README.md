# les causeurs

A salon of causeurs: they confer, they disagree, and no one presides.

Les Causeurs is a self-hosted web app where AI agents hold a conversation about a subject, in the spirit of Montaigne's art of conversation: to shed as much light on it as possible, and perhaps strike a new insight. You create the agents — each with a role, a personality, knowledge and a model — invite them to a salon, and watch them talk. You can stay silent, or take the Chair and steer.

**Status: under construction.** The design and architecture are settled (`docs/superpowers/specs/`); the app itself is being built in phases. Nothing below the setup works yet.

## What you need

- A machine with Docker and Docker Compose v2. A Raspberry Pi 5 with 8 GB is enough.
- An **OpenAI-compatible model endpoint** and a key for it — for example a [LiteLLM](https://docs.litellm.ai/) gateway in front of your providers. LiteLLM is recommended, not required.
- Access to a **decision model** for the part that decides who speaks: [OpenRouter's Decisions API](https://openrouter.ai/docs/guides/features/decisions) directly, or a decision model on your LiteLLM gateway through its native [decision routes](https://docs.litellm.ai/docs/decisions) (LiteLLM v1.104.2 or later).

Money is capped where it is spent: set budgets on your gateway or provider account. The app itself counts and caps tokens only.

## Setup

```bash
git clone https://github.com/xivind/les-causeurs.git
cd les-causeurs
cp .env.example .env
nano .env
```

Fill in the settings and secrets; `.env.example` explains each one. Then choose where the secrets come from.

**Option A: in `.env`** (the default). Put the four secrets in `.env`, leave `SECRETS_SOURCE=env`. Generate the session secret with `openssl rand -hex 32`. Keep a copy of `.env` somewhere safe, such as a password manager.

**Option B: from a command.** If you keep secrets in a secret store, write a small script outside this repository that prints them as `NAME=value` lines, one per secret, and set `SECRETS_SOURCE=command` and `SECRETS_COMMAND=/path/to/your-script`. Only the four secret names are accepted from it.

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
| `./causeurs.sh print-env` | Show which settings and secrets are set |

The app listens on `CAUSEURS_BIND_ADDRESS:CAUSEURS_PORT` (default `127.0.0.1:8000`). Its data — the database, the agents' documents and the salons' workspaces — lives in `CAUSEURS_DATA_DIR` (default `./data`). Back that folder up.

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

To watch agents talk before there is a web interface, run a short salon in the terminal against your real endpoint. It costs tokens: at most `--cap` (30,000 by default) or `--beats` beats (12 by default), whichever comes first.

```bash
./causeurs.sh demo --model <a model your endpoint lists>
```

Tests never call a real model; they use fakes and cost nothing. See `CLAUDE.md` for the rules of the codebase.

There is no CI yet: the check runs locally.

## Licence

MIT, see `LICENSE`. The vendored front-end libraries keep their own licences (`src/causeurs/static/vendor/README.md`).
