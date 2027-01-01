# longueuil-aweille

[![CI](https://github.com/halfguru/longueuil-aweille/actions/workflows/ci.yml/badge.svg)](https://github.com/halfguru/longueuil-aweille/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/badge/coverage-75%25-green)](https://github.com/halfguru/longueuil-aweille)
[![Python](https://img.shields.io/badge/Python-3.15%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-1.66%2B-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/python/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

Automate municipal activity registration for the City of Longueuil recreation website. Avoid manual page refreshing and never miss a spot again.

> **Aweille!** — "Hurry up!" in Quebec French. Because spots vanish in seconds.

![Demo](demo.gif)

## Features

- Auto-register for any municipal activity (swimming, art, sports, etc.)
- Registration opening detection with live terminal countdown and two-stage standby
  - closes the browser when registration is more than 5 minutes away to save RAM
  - wakes up at T-5 minutes and polls at full speed from T-15 seconds
- Cross-platform sleep prevention while waiting (Windows, macOS, Linux)
- Credential verification before registration and as a standalone command
- Multiple participant support with per-participant access card and phone number
- Time-slot / schedule filtering and waitlist registration when regular spots are full
- `browse` command to search, filter, and inspect available activities
- `--dry-run` mode to validate the full flow without submitting a registration
- Friendly config validation errors and `--verbose` logging
- Typed (mypy strict), linted (ruff), tested (pytest + real Chromium fixtures), and CI-checked

## Requirements

- **Python 3.15+**
- [uv](https://docs.astral.sh/uv/)
- Playwright Chromium (`uv run playwright install chromium`)
- A desktop session for headed browsing — the City portal uses Cloudflare verification that blocks headless browsers

## Quick Start

```bash
# Install dependencies and Chromium
uv sync
uv run playwright install chromium

# Create your config (macOS / Linux)
cp config.example.toml config.toml

# Create your config (Windows PowerShell)
Copy-Item config.example.toml config.toml

# Verify your credentials work
uv run aweille verify --carte 01234567890123 --tel 5145551234

# Browse available activities
uv run aweille browse

# Run registration
uv run aweille register
```

`config.toml` is gitignored because it contains participant credentials. See
[`config.example.toml`](config.example.toml) for all options.

## Configuration

| Option | Default | Description |
|---|---|---|
| `registration_url` | Longueuil portal URL | URL of the registration search page |
| `headless` | `false` | Headless mode; keep `false` because Cloudflare blocks headless sessions |
| `timeout` | `600` | Polling timeout in seconds |
| `refresh_interval` | `5.0` | Seconds between refreshes while polling |
| `domain` | `Activités aquatiques (Vieux-Longueuil)` | Category filter |
| `activity_name` | required | Activity name to search for (must not be empty) |
| `schedule` | `""` | Optional time/day filter (e.g. `10:25`, `Sam`) |
| `wait_until_open` | `true` | Stand by until registration opens if it is not open yet |
| `waitlist` | `false` | Allow waitlist registration when regular spots are full |
| `dry_run` | `false` | Select activity and fill credentials without submitting |
| `[[participants]]` | — | `name`, `age`, `carte_acces` (14 digits), `telephone` (10 digits) |

Environment variables are supported with the `LONGUEUIL_` prefix (e.g.
`LONGUEUIL_HEADLESS=true`). Explicit CLI flags take precedence over config values.

### Finding Your Domain and Activity

1. Visit the [Longueuil registration site](https://loisir.longueuil.quebec/inscription/)
2. Click "Domaines" to see available categories
3. Use `uv run aweille browse` or `uv run aweille browse --domain "Activités aquatiques"` to explore
4. Copy the exact activity name into `activity_name`

## Usage

```bash
# Run registration (verifies credentials by default and stands by with a countdown)
uv run aweille register

# Check status and exit immediately without waiting
uv run aweille register --no-wait

# Skip credential verification
uv run aweille register --no-verify

# Dry run: search, select the activity, and fill credentials without submitting
uv run aweille register --dry-run

# Waitlist control (default: false, overrides config)
uv run aweille register --waitlist
uv run aweille register --no-waitlist

# Custom timeout and config
uv run aweille register --timeout 300 --config my-config.toml

# Verbose debug logging for any command
uv run aweille --verbose register

# Run headless (may be blocked by Cloudflare on the live site)
uv run aweille register --headless

# Verify credentials separately
uv run aweille verify --carte 01234567890123 --tel 5145551234

# Browse activities with filters
uv run aweille browse --domain "Activités aquatiques" --available --age 5
uv run aweille browse --day samedi --location "Vieux-Longueuil"
```

## How It Works

1. Opens the Longueuil recreation site in a headed Chromium session configured to
   pass Cloudflare browser verification, then selects the domain and searches for the activity.
2. Inspects the activity row and, when registration is not open yet, reads the
   resident registration window from the "dates d'inscription" popup.
3. If registration opens in more than 5 minutes, closes the browser, enters standby
   with a live countdown, and prevents the system from sleeping.
4. Wakes at T-5 minutes, relaunches the browser, and sleeps on-page until T-15 seconds
   before switching to active polling.
5. Selects the activity, fills participant credentials, and submits (unless `--dry-run`).
6. Handles full/cancelled/not-yet-open states, waitlist registration, validation errors,
   friendly invalid-credential/age-criteria messages, and optional post-registration unregister.

The Cloudflare launch mitigation lives in `navigation.launch_browser()`:
headed mode plus `--disable-blink-features=AutomationControlled`. If Cloudflare still
shows its challenge page, the CLI reports a clear error asking you to omit `--headless`.

## Development

```bash
# Install dev dependencies
uv sync --all-extras

# Lint / format / type-check
uv run ruff check .
uv run ruff format .
uv run mypy src

# Run tests with coverage
uv run pytest -v --cov

# Run a single test file
uv run pytest tests/test_bot.py

# Install git hooks (pre-commit)
uv run pre-commit install
```

CI runs ruff, mypy, and the test suite on Ubuntu with Python 3.15. Tests use
pytest-asyncio (`asyncio_mode = "auto"`), real Chromium for route-mocked portal HTML,
and fake page/locator objects for lifecycle/bot unit tests.

## Architecture

```
src/longueuil_aweille/
├── __main__.py      # Typer CLI, Rich output, config error handling
├── config.py        # Pydantic settings & participant validation
├── dates.py         # French date parsing, countdowns & sleep prevention
├── lifecycle.py     # Pure standby / polling wait-plan decisions
├── navigation.py    # Browser launch, navigation, retry & Cloudflare detection
├── registration.py  # RegistrationBot — search, select, cart, credentials, submit
├── verify.py        # VerificationBot — credential checking
├── browse.py        # ActivityScraper — activity discovery & filtering
├── selectors.py     # Centralized CSS/XPath selectors and constants
└── status.py        # Status enums, result classification & pagination
```

## Troubleshooting

- **Cloudflare verification / page never loads**: the City portal uses Cloudflare bot
  verification that blocks headless browsers. Run in headed mode (the default for
  `register`, `verify`, and `browse`). If "Just a moment..." appears, the tool reports a
  Cloudflare error and suggests omitting `--headless`.
- **Invalid config**: `register` prints field-level validation errors and exits 1
  instead of showing a traceback.
- **Selectors**: the portal is an ASP.NET WebForms site with generated IDs, so selectors
  are inherently fragile. Run `uv run aweille --verbose browse` or `--dry-run` after
  site changes to diagnose.

## Disclaimer

This tool is for personal use to automate a tedious manual process. Use responsibly and
in accordance with the website's terms of service.

## License

MIT
