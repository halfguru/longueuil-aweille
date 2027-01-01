# AGENTS.md — Coding Agent Guide

## Project

**longueuil-aweille** is a Python CLI that automates municipal activity registration
on the City of Longueuil recreation website using Playwright. It is built for Quebec
parents competing for limited municipal spots and serves as a public portfolio piece
for recruiters: clean architecture, async browser automation, strict typing, and a
well-tested codebase.

### Core Value

A polished, well-tested, well-documented CLI that a recruiter can clone, understand,
and run in minutes — while being genuinely useful for real registration days.

### Constraints

- **Python 3.15+ required** (see `pyproject.toml`); use modern Python 3.15 idioms.
- **Target site**: ASP.NET WebForms with auto-generated IDs and Cloudflare bot
  verification — selectors and browser setup are inherently fragile.
- **No external services**: standalone local CLI, no databases, servers, or hosted APIs.
- **Existing stack**: Pydantic + pydantic-settings, Typer, Rich, Playwright async.
  Do not rewrite or replace the stack.
- **CI must stay green** — ruff, mypy strict, pytest with coverage.

## Commands

### Setup

```bash
uv sync --all-extras
uv run playwright install chromium
uv run pre-commit install
```

### Run

```bash
uv run aweille register
uv run aweille register --dry-run --no-verify
uv run aweille verify --carte 01234567890123 --tel 5145551234
uv run aweille browse --domain "Activités aquatiques" --name "Natation"
uv run aweille --verbose browse
```

### Quality

```bash
uv run ruff format .
uv run ruff check .
uv run mypy src
uv run pytest -q --cov
```

Coverage threshold is 60% (`pyproject.toml`), currently around 75%.
Do not lower the threshold; add tests for new behavior.

## Architecture

```
src/longueuil_aweille/
├── __main__.py      # Typer CLI, Rich output, config error panels, browse table
├── config.py        # Settings (BaseSettings) + Participant (BaseModel), TOML loader
├── dates.py         # French date parsing, RegistrationWindow, countdown_sleep, sleep prevention
├── lifecycle.py     # Pure wait-plan decisions: standby_sleep_seconds, plan_wait_action
├── navigation.py    # launch_browser, retry_goto, navigate_to_search, domain/Cloudflare errors
├── registration.py  # RegistrationBot: polling, selection, cart, credentials, submit, unregister
├── verify.py        # VerificationBot for the credential validation site
├── browse.py        # ActivityScraper: parse rows, filter activities
├── selectors.py     # Centralized CSS/XPath dataclasses and selector constants
└── status.py        # ActivityStatus, RegistrationStatus, classify_submit_result, pagination
```

### Key Design Rules

- **Bots own their Playwright lifecycle** via `async with async_playwright()` and
  `launch_browser(pw, headless=...)`; callers use `await bot.run()` and receive a status enum.
- **All selectors live in `selectors.py`** (dataclasses with defaults plus constants such as
  `RESULTS_TABLE_SELECTOR = "table.tabDonnees"`). Do not scatter new selector literals in
  bot modules.
- **Pure logic belongs outside Playwright**: date parsing, `classify_submit_result()`,
  `get_status_from_image_src()`, and `lifecycle.py` wait planning are directly unit-testable.
- **CLI is thin**: Typer options override `Settings`, Rich renders results, and
  `match/case` maps `RegistrationStatus` values to panels.
- **No persistent state**: each run is self-contained; `config.toml` is gitignored and
  contains credentials.

### Cloudflare Behavior

The portal uses Cloudflare bot verification.

- `navigation.launch_browser()` launches headed Chromium with
  `--disable-blink-features=AutomationControlled`.
- **Headed mode is the default and required for live runs**; headless sessions are
  blocked by Cloudflare on form submissions. `browse` and `verify` CLI defaults are
  headed; `config.example.toml` sets `headless = false`.
- `CloudflareChallengeError` is raised when "Just a moment..." is detected; the CLI
  reports a clear message suggesting omitting `--headless`.
- Do not add CAPTCHA-solving, stealth plugins, proxies, or other bot-evasion measures.
- Tests must not hit the live network; use route-mocked HTML or fake pages.

## Conventions

### Python & Typing

- Target Python 3.15: annotations are lazily evaluated (PEP 649), so do not quote
  annotations unnecessarily.
- Use PEP 695 generic syntax where appropriate (e.g. `async def iterate_pagination[T](...)`,
  `type PageCallback[T] = ...`).
- `mypy` runs in strict mode. Avoid `Any`; use dataclasses or typed models.
- Annotation-only imports (`Path`, `Page`, `Locator`, `Console`, `Settings`, etc.) belong
  under `if TYPE_CHECKING:` to satisfy ruff's type-checking rules.
- Use `X | None` rather than `Optional[X]`, and built-in generics (`list[str]`, `dict[str, str]`).

### Naming & Style

- Modules/functions/variables: `snake_case`; classes/dataclasses/enums: `PascalCase`;
  constants: `UPPER_SNAKE_CASE`; private helpers: leading `_`.
- Tests: `tests/test_<module>.py`, functions `test_*`; async tests rely on
  `asyncio_mode = "auto"`.
- Ruff line length: 100; double quotes; rule set includes E/W/F/I/B/C4/UP/ARG/SIM/TCH/PTH/ERA/RUF.
- Avoid f-strings in `logger.*` calls when simple `%s` formatting is cleaner, but
  consistency with the surrounding module wins.
- Prefer `match/case` for status enum output in the CLI.

### Pydantic & Config

- `Settings(BaseSettings)` uses `env_prefix="LONGUEUIL_"` and `Field(..., description=...)`;
  `Participant` is a plain `BaseModel`.
- `Settings.from_toml(path)` parses TOML with stdlib `tomllib`; CLI catches
  `TOMLDecodeError`/`ValidationError` and prints field-level errors.
- CLI boolean options that override config should default to `None` so config values are
  respected unless the flag is passed (`--waitlist/--no-waitlist`, `--dry-run/--no-dry-run`).

### Async & Playwright

- All browser operations are async; CLI bridges via `asyncio.run()`.
- Use `page.locator(...)`, check `.count()` before clicking optional elements, and wait
  for explicit state (`networkidle`, `table.tabDonnees`, etc.).
- Result waits target `table.tabDonnees`, never the generic `table` selector — the page
  contains hidden cookie-preference tables (`table.tb-c`) first.
- Polling loop must tolerate transient discovery/refresh exceptions (warn and retry)
  rather than aborting the session.
- On exception in `RegistrationBot`, a screenshot `error-YYYYmmdd-HHMMSS.png` is saved
  (gitignored).

### Errors & Status

- `BrowseError` → `DomainNotFoundError` / `ScrapeError` / `CloudflareChallengeError` in
  `navigation.py` (re-exported from `browse.py`).
- `typer.Exit(1)` for expected failures; `raise typer.Exit(1) from None` to suppress traces.
- Status enums: `ActivityStatus`, `RegistrationStatus` (includes `DRY_RUN`), `VerificationStatus`.
- `classify_submit_result(page_content)` checks failure states before success to avoid
  misclassifying error pages mentioning "confirmation".

### Logging

- Default logging level is `WARNING`; global `--verbose` enables `DEBUG`.
- `logger.info` for flow milestones, `logger.warning` for retryable/ambiguous states,
  `logger.error` for user-visible failures, `logger.debug` for parse noise.
- User-facing output goes through Rich `Console`, not logging.

## Testing Guidelines

- `pytest` config: `asyncio_mode = "auto"`, `testpaths = ["tests"]`,
  `addopts = "-v --tb=short --cov-fail-under=60"`.
- Integration tests launch real Chromium and fulfill a URL with `page.route(...)` +
  inline HTML fixtures. Keep fixtures aligned with the live DOM shape (e.g. 14-cell
  activity rows, select button in cell 0, status icons/info button in cell 1,
  `table.tabDonnees`, `table.DatesInscriptions`).
- Bot unit tests use `_FakePage`/`_FakeLocator` from `tests/test_bot.py` or AsyncMock
  for lifecycle/polling paths.
- When changing classification, lifecycle decisions, selectors, or CLI options, add or
  update tests in the corresponding file and verify coverage does not regress.
- Never include real credentials or hit live registration/verify endpoints in tests.

## Workflow

1. **Plan first** for non-trivial changes (3+ steps or architectural decisions);
   write/update `tasks/todo.md` when useful and keep changes minimal.
2. **Verify before done**: run `ruff format --check`, `ruff check`, `mypy src`, and
   `pytest --cov`; for live/browser changes, smoke-test safely (headed mode, dummy
   credentials, dry-run) without submitting real registrations.
3. **Root-cause fixes**: no temporary hacks, no silent exception swallowing unless
   explicitly best-effort (sleep prevention, screenshot capture).
4. **Challenge assumptions**: when live behavior differs from fixtures, inspect the real
   DOM and update selectors/tests together.
5. **Keep docs in sync**: update `README.md`, `config.example.toml`, and this guide when
   behavior, requirements, or commands change.
6. **Record lessons** in `tasks/lessons.md` after user corrections when applicable.
