import asyncio
import logging
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .browse import ActivityScraper, BrowseError, DomainNotFoundError
from .config import Settings
from .dates import format_time_remaining
from .registration import RegistrationBot
from .status import ActivityStatus, RegistrationStatus
from .verify import VerificationBot, VerificationStatus

if TYPE_CHECKING:
    from .browse import Activity

app = typer.Typer(
    name="longueuil-aweille",
    help="Auto-register for Longueuil municipal activities",
)
console = Console()


def version_callback(value: bool) -> None:
    if value:
        console.print(f"longueuil-aweille version {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-v",
        callback=version_callback,
        is_eager=True,
        help="Show version and exit",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-V",
        help="Enable verbose logging output",
    ),
) -> None:
    _ = version
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if ctx.invoked_subcommand is None:
        console.print(ctx.get_help())


@app.command()
def register(
    config: Path = typer.Option(
        Path("config.toml"),
        "--config",
        "-c",
        help="Path to configuration file",
        exists=True,
    ),
    headless: bool = typer.Option(
        None,
        "--headless",
        "--no-headless",
        help="Run browser in headless mode",
    ),
    timeout: int = typer.Option(
        None,
        "--timeout",
        "-t",
        help="Timeout in seconds",
    ),
    verify_credentials: bool = typer.Option(
        True,
        "--verify/--no-verify",
        help="Verify credentials before registration",
    ),
    wait: bool = typer.Option(
        None,
        "--wait/--no-wait",
        help="Wait/standby until registration opens if not open yet",
    ),
    waitlist: bool | None = typer.Option(
        None,
        "--waitlist/--no-waitlist",
        help="Register on waiting list if activity is full (overrides config)",
    ),
    dry_run: bool | None = typer.Option(
        None,
        "--dry-run/--no-dry-run",
        help="Search, select and fill credentials without submitting",
    ),
) -> None:
    """Run the registration bot."""
    console.print()
    console.print(f"[dim]Loading config from {config}[/dim]")
    try:
        settings = Settings.from_toml(config)
    except tomllib.TOMLDecodeError as e:
        console.print(f"[bold red]Invalid TOML in {config}:[/bold red] {e}")
        raise typer.Exit(1) from None
    except ValidationError as e:
        console.print(f"[bold red]Invalid configuration in {config}:[/bold red]")
        for error in e.errors():
            location = ".".join(str(part) for part in error["loc"]) or "config"
            console.print(f"  [yellow]{location}[/yellow]: {error['msg']}")
        raise typer.Exit(1) from None
    except (OSError, TypeError, ValueError) as e:
        console.print(f"[bold red]Could not load configuration from {config}:[/bold red] {e}")
        raise typer.Exit(1) from None

    if headless is not None:
        settings.headless = headless
    if timeout is not None:
        settings.timeout = timeout
    if wait is not None:
        settings.wait_until_open = wait
    if waitlist is not None:
        settings.waitlist = waitlist
    if dry_run is not None:
        settings.dry_run = dry_run

    if not settings.participants:
        console.print("[red]Error: No participants configured[/red]")
        raise typer.Exit(1)

    if verify_credentials:
        console.print("[dim]Verifying credentials...[/dim]")
        for participant in settings.participants:
            bot = VerificationBot(
                carte_acces=participant.carte_acces,
                telephone=participant.telephone,
                headless=True,
            )
            status = asyncio.run(bot.run())
            if status == VerificationStatus.INVALID:
                console.print(f"[red]Invalid credentials for {participant.name}[/red]")
                raise typer.Exit(1)
            elif status == VerificationStatus.ERROR:
                console.print(
                    f"[yellow]Could not verify {participant.name}, continuing anyway[/yellow]"
                )
            else:
                console.print(f"[green]Verified {participant.name}[/green]")
        console.print()

    info_table = Table(show_header=False, box=None, padding=(0, 2))
    info_table.add_row("[bold]Domain:[/]", settings.domain)
    info_table.add_row("[bold]Activity:[/]", settings.activity_name)
    if settings.schedule:
        info_table.add_row("[bold]Schedule:[/]", settings.schedule)
    info_table.add_row("[bold]Participants:[/]", str(len(settings.participants)))

    console.print(
        Panel(
            info_table,
            title="[bold]Target Activity[/]",
            border_style="cyan",
        )
    )

    for participant in settings.participants:
        console.print(f"  {participant.name}")

    console.print()

    reg_bot = RegistrationBot(settings, console=console)
    try:
        reg_status = asyncio.run(reg_bot.run())
    except KeyboardInterrupt:
        console.print("\n[yellow]Registration cancelled by user.[/yellow]")
        raise typer.Exit(0) from None

    console.print()

    match reg_status:
        case RegistrationStatus.SUCCESS:
            console.print(Panel("[green bold]Registration completed[/]", border_style="green"))
        case RegistrationStatus.UNREGISTERED:
            console.print(
                Panel("[yellow]Registration cancelled and spot released[/]", border_style="yellow")
            )
        case RegistrationStatus.DRY_RUN:
            console.print(
                Panel(
                    "[cyan]Dry run complete - activity selected and credentials filled (not submitted)[/]",
                    border_style="cyan",
                )
            )
        case RegistrationStatus.ALREADY_ENROLLED:
            console.print(
                Panel("[yellow]Already enrolled in this activity[/]", border_style="yellow")
            )
        case RegistrationStatus.INVALID_CREDENTIALS:
            console.print(
                Panel(
                    "[bold red]Invalid credentials - check carte acces and telephone[/]",
                    border_style="red",
                )
            )
            raise typer.Exit(1)
        case RegistrationStatus.AGE_CRITERIA_NOT_MET:
            console.print(
                Panel(
                    "[bold red]Age criteria not met for this activity[/]",
                    border_style="red",
                )
            )
            raise typer.Exit(1)
        case RegistrationStatus.ACTIVITY_FULL:
            console.print(
                Panel(
                    "[bold red]Activity is full - no spots available[/]\n[dim]Tip: use --waitlist to register on the waiting list[/dim]",
                    border_style="red",
                )
            )
            raise typer.Exit(1)
        case RegistrationStatus.ACTIVITY_CANCELLED:
            console.print(
                Panel(
                    "[bold red]Activity is cancelled[/]",
                    border_style="red",
                )
            )
            raise typer.Exit(1)
        case RegistrationStatus.REGISTRATION_NEVER_AVAILABLE:
            console.print(
                Panel(
                    "[bold red]Online registration not available for this activity[/]",
                    border_style="red",
                )
            )
            raise typer.Exit(1)
        case RegistrationStatus.NOT_YET_OPEN:
            window_info = ""
            if reg_bot.registration_window and reg_bot.registration_window.raw_resident_start:
                time_rem = ""
                if reg_bot.registration_window.resident_start:
                    time_rem = f" [dim](in {format_time_remaining(reg_bot.registration_window.resident_start)})[/dim]"
                window_info = f"\n[bold]Opens:[/] [cyan]{reg_bot.registration_window.raw_resident_start}[/cyan]{time_rem}"
            console.print(
                Panel(
                    f"[bold yellow]Registration is not open yet[/]{window_info}\n[dim]Please run the command closer to the registration time.[/dim]",
                    border_style="yellow",
                    title="[bold]Registration Window[/]",
                )
            )
            raise typer.Exit(1)
        case RegistrationStatus.TIMEOUT:
            console.print(Panel("[bold red]Registration timed out[/]", border_style="red"))
            raise typer.Exit(1)
        case _:
            console.print(Panel("[bold red]Registration failed[/]", border_style="red"))


@app.command()
def verify(
    carte_acces: str = typer.Option(..., "--carte", "-c", help="Numéro de carte d'accès"),
    telephone: str = typer.Option(..., "--tel", "-t", help="Numéro de téléphone"),
    headless: bool = typer.Option(
        False,
        "--headless/--no-headless",
        help="Run browser in headless mode (may be blocked by Cloudflare)",
    ),
) -> None:
    """Verify account credentials are valid."""
    console.print()
    masked = f"****{carte_acces[-4:]}" if len(carte_acces) >= 4 else "****"
    console.print(f"[dim]Verifying credentials for carte: {masked}[/dim]")

    bot = VerificationBot(carte_acces=carte_acces, telephone=telephone, headless=headless)
    status = asyncio.run(bot.run())

    console.print()

    match status:
        case VerificationStatus.VALID:
            console.print(Panel("[green bold]Credentials valid[/]", border_style="green"))
        case VerificationStatus.INVALID:
            console.print(Panel("[bold red]Credentials invalid[/]", border_style="red"))
            raise typer.Exit(1)
        case VerificationStatus.ERROR:
            console.print(Panel("[bold red]Verification failed[/]", border_style="red"))
            raise typer.Exit(1)


@app.command()
def browse(
    domain: str = typer.Option(
        "",
        "--domain",
        "-d",
        help="Domain to filter (e.g., 'Activités aquatiques')",
    ),
    available_only: bool = typer.Option(
        False,
        "--available",
        "-a",
        help="Show only activities with available spots",
    ),
    name_contains: str = typer.Option(
        "",
        "--name",
        "-n",
        help="Filter by activity name",
    ),
    location_contains: str = typer.Option(
        "",
        "--location",
        "-l",
        help="Filter by location",
    ),
    day: str = typer.Option(
        "",
        "--day",
        help="Filter by day of week (e.g., 'mon', 'tue', 'samedi')",
    ),
    age: int = typer.Option(
        0,
        "--age",
        help="Filter by age (e.g., 5, 8, 12)",
    ),
    headless: bool = typer.Option(
        False,
        "--headless/--no-headless",
        help="Run browser in headless mode (may be blocked by Cloudflare)",
    ),
) -> None:
    """Browse available activities."""
    console.print()

    filters = []
    if domain:
        filters.append(f"domain: {domain}")
    if available_only:
        filters.append("available only")
    if name_contains:
        filters.append(f"name: {name_contains}")
    if location_contains:
        filters.append(f"location: {location_contains}")
    if day:
        filters.append(f"day: {day}")
    if age:
        filters.append(f"age: {age}")

    if filters:
        console.print(f"[dim]Browsing activities ({', '.join(filters)})[/dim]")
    else:
        console.print("[dim]Browsing all activities[/dim]")

    scraper = ActivityScraper(
        domain=domain,
        available_only=available_only,
        headless=headless,
        keyword=name_contains,
    )

    try:
        activities = asyncio.run(scraper.run())
    except DomainNotFoundError as e:
        console.print(f"[bold red]Error: Domain '{e.domain}' not found[/bold red]")
        if e.available_domains:
            console.print("\n[yellow]Available domains:[/yellow]")
            for d in e.available_domains:
                console.print(f"  • {d}")
        raise typer.Exit(1) from None
    except BrowseError as e:
        console.print(f"[bold red]{e}[/bold red]")
        raise typer.Exit(1) from None

    if name_contains or location_contains or day or age:
        activities = scraper.filter_activities(
            name_contains=name_contains,
            location_contains=location_contains,
            day=day,
            age=age,
        )

    if not activities:
        console.print("[yellow]No activities found matching criteria[/yellow]")
        return

    _print_activities(activities, console)


def _print_activities(activities: list[Activity], console: Console) -> None:
    """Render activities in a compact table that stays readable on 80-column terminals."""
    table = Table(title=f"Activities ({len(activities)} found)", expand=False)
    table.add_column("Activity / Location", style="cyan", overflow="fold", max_width=26)
    table.add_column("Age", style="white", no_wrap=True)
    table.add_column("Schedule / Reg. Opens", style="white", overflow="fold", max_width=28)
    table.add_column("Spots", style="white", justify="right", no_wrap=True)
    table.add_column("Status", style="white", no_wrap=True)

    status_styles = {
        ActivityStatus.AVAILABLE: "[green]Available[/]",
        ActivityStatus.FULL: "[red]Full[/]",
        ActivityStatus.CANCELLED: "[red]Cancelled[/]",
        ActivityStatus.NEVER_AVAILABLE: "[dim]Never[/]",
        ActivityStatus.NOT_YET: "[yellow]Not yet[/]",
    }

    for activity in activities:
        status_str = status_styles.get(activity.status, activity.status.value)
        age_str = (
            f"{activity.age_min}-{activity.age_max}"
            if activity.age_max < 150
            else f"{activity.age_min}+"
        )
        location = activity.location or "-"
        activity_cell = f"{activity.name}\n[dim]{location}[/dim]"

        schedule = f"{activity.days} {activity.times}".strip() or "-"
        schedule_cell = schedule
        if activity.registration_dates and activity.registration_dates.resident_start:
            schedule_cell += f"\n[dim]Opens: {activity.registration_dates.resident_start}[/dim]"

        table.add_row(
            activity_cell,
            age_str,
            schedule_cell,
            str(activity.spots),
            status_str,
        )

    console.print()
    console.print(table)


if __name__ == "__main__":
    app()
