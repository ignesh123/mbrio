# Mbrio

A privacy-first, local AI assistant in pure Python — built to run happily on a Raspberry Pi. It remembers facts and todos in a local JSON file, answers common requests with offline rules, and only talks to the OpenAI API if *you* set a key.

No dependencies. No account. No cloud memory.

## Features

- **Local memory** — `remember my city is Chennai`, then `what is my city?` Facts persist in `~/.mbrio/memory.json` on your own device.
- **Todos** — `add todo buy milk`, `todo list`, `clear todos`.
- **Offline rule-based replies** — greetings, time/date, remember/recall/forget, todos, help. Works with zero internet.
- **Personality config** — name, tone, greeting, and rules in a JSON file (`personality.json` / `config.example.json`).
- **Optional OpenAI fallback** — if `OPENAI_API_KEY` is set in the environment, questions with no local rule are sent to the OpenAI API (via `urllib`, still no dependencies). No key = fully local. Any API error falls back to a local reply instead of crashing.
- **One-shot or interactive** — pass a message as arguments, or chat in a REPL.

## Tech

- Python 3.10+ (standard library only)
- JSON for memory and personality config
- Optional: OpenAI API, Raspberry Pi

## Setup

```bash
git clone https://github.com/ignesh123/mbrio.git
cd mbrio

# Interactive mode (either command works)
python3 -m mbrio
python3 mbrio.py

# One-shot
python3 -m mbrio "remember my city is Chennai"
python3 -m mbrio "what is my city?"

# Options
python3 -m mbrio --data-dir ./data --personality ./personality.json
python3 -m mbrio --no-api        # never call the API, even if a key is set
```

There is nothing to install: `requirements.txt` is intentionally empty of packages.

### Optional OpenAI replies

```bash
export OPENAI_API_KEY="your-key-here"   # never commit this
export OPENAI_MODEL="gpt-4o-mini"       # optional
python3 -m mbrio
```

### Personality

Copy `config.example.json` to `~/.mbrio/personality.json` (or pass `--personality <path>`) and edit the name, tone, greeting, and rules. Invalid or missing config safely falls back to defaults.

### Where data lives

Memory is stored at `~/.mbrio/memory.json` by default. Override with `--data-dir` or the `MBRIO_DATA_DIR` environment variable. The folder is created automatically.

## Demo

<!-- TODO: add a screenshot / GIF of Mbrio running on the Raspberry Pi -->

```text
$ python3 -m mbrio
Mbrio — privacy-first local assistant. Running fully locally (no API key needed).
Type 'help' for commands, 'exit' to quit.
you> hello
Mbrio> Hey! I'm Mbrio. Ask me to remember something, or type 'help'.
you> remember my city is Chennai
Mbrio> Got it — I'll remember my city is Chennai.
you> what is my city?
Mbrio> my city is Chennai.
you> add todo finish the README
Mbrio> Added to your todos: finish the README
you> todo list
Mbrio> Your todos:
1. finish the README
you> exit
Mbrio> Bye! Your memory stays saved locally.
```

## Raspberry Pi notes

- Any Pi with Python 3.10+ works (Raspberry Pi OS ships Python 3). Clone the repo and run `python3 -m mbrio` — no `pip install` step, so it works on a fresh image.
- Memory is a small JSON file, so SD-card wear is negligible; point `--data-dir` at a USB drive if you prefer.
- To start on boot, add a simple systemd service or a `@reboot` cron entry that runs the one-shot/REPL command in a terminal session (e.g. inside `tmux`).
- Offline-first design means it keeps working when Wi-Fi drops; the optional API is only a fallback.

## Privacy notes

- Everything is local by default: memory, todos, and personality never leave the device.
- The OpenAI API is contacted **only** when `OPENAI_API_KEY` is set, only for messages with no local rule, and local memory is never included in those requests.
- Never commit your `memory.json` or API key — `.gitignore` already covers memory/data files and `.env`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Covers memory save/recall persistence, rule-based replies, todos, and personality loading/fallbacks.

## Project structure

```text
mbrio/
├── mbrio.py              # direct entry point: python3 mbrio.py
├── mbrio/
│   ├── __main__.py       # CLI: python3 -m mbrio
│   ├── __init__.py
│   └── core.py           # memory, personality, rules, optional OpenAI
├── tests/test_mbrio.py
├── personality.json
├── config.example.json
└── requirements.txt      # stdlib only
```

## License

MIT — see [LICENSE](LICENSE).

Built by [Ignesh Sri Vacchav](https://github.com/ignesh123).
