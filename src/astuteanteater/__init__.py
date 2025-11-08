import argparse
import dataclasses
import datetime
import json
import logging
import pathlib
import re
import sqlite3
import sys

import rich.console
import rich.table


logger = logging.getLogger(__name__)


@dataclasses.dataclass
class UsageStats:
    entries: int
    words: int
    quota: int = 2000

    @property
    def remaining(self) -> int:
        return self.quota - self.words

    @property
    def percent(self) -> int:
        if self.words == 0:
            return 0
        return (self.words * 100) // self.quota

    @property
    def is_over_quota(self) -> bool:
        return self.words > self.quota

    def to_dict(self) -> dict:
        return {
            "entries": self.entries,
            "words": self.words,
            "quota": self.quota,
            "remaining": self.remaining,
            "percent": self.percent,
            "is_over_quota": self.is_over_quota,
        }


@dataclasses.dataclass
class DailyStats:
    date: str
    entries: int
    words: int

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "entries": self.entries,
            "words": self.words,
        }


@dataclasses.dataclass
class AppStats:
    app: str
    entries: int
    words: int

    def to_dict(self) -> dict:
        return {
            "app": self.app,
            "entries": self.entries,
            "words": self.words,
        }


def parse_duration(duration_str: str) -> int:
    """Parse duration string like '7d', '1w', '2m', '1y' into days.

    Args:
        duration_str: Duration string (e.g., '7d', '1w', '2m', '1y')

    Returns:
        Number of days

    Raises:
        ValueError: If duration format is invalid
    """
    match = re.match(r"^(\d+)([dwmy])$", duration_str.lower())
    if not match:
        raise ValueError(
            f"Invalid duration format: {duration_str}. "
            "Expected format: <number><unit> where unit is d(days), w(weeks), m(months), or y(years). "
            "Examples: 7d, 2w, 1m, 1y"
        )

    value, unit = match.groups()
    value = int(value)

    if unit == "d":
        days = value
    elif unit == "w":
        days = value * 7
    elif unit == "m":
        days = value * 30
    elif unit == "y":
        days = value * 365
    else:
        raise ValueError(f"Invalid duration unit: {unit}")

    logger.debug(f"Parsed duration '{duration_str}' to {days} days")
    return days


class WisprFlowDB:
    def __init__(self, db_path: pathlib.Path | None = None):
        if db_path is None:
            home = pathlib.Path.home()
            db_path = home / "Library/Application Support/Wispr Flow/flow.sqlite"

        self.db_path = db_path
        logger.debug(f"Database path: {self.db_path}")

        if not self.db_path.exists():
            raise FileNotFoundError(f"Database not found at: {self.db_path}")

    def _execute_query(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        """Execute a query and log it in debug mode."""
        if logger.isEnabledFor(logging.DEBUG):
            formatted_query = query.strip()
            if params:
                logger.debug(f"SQL Query:\n{formatted_query}")
                logger.debug(f"Parameters: {params}")
            else:
                logger.debug(f"SQL Query:\n{formatted_query}")

        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute(query, params)
        return cursor

    def get_usage(self, days: int = 7) -> UsageStats:
        """Get word usage for the specified number of days."""
        query = """
            SELECT COUNT(*) as entries, COALESCE(SUM(numWords), 0) as words
            FROM History
            WHERE timestamp >= datetime('now', '-' || ? || ' days')
        """

        logger.debug(f"Querying usage for last {days} days")
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(query, (days,))
            if logger.isEnabledFor(logging.DEBUG):
                formatted_query = query.strip()
                logger.debug(f"SQL Query:\n{formatted_query}")
                logger.debug(f"Parameters: ({days},)")

            row = cursor.fetchone()
            entries, words = row if row else (0, 0)
            logger.debug(f"Found {entries} entries, {words} words")
            return UsageStats(entries=entries, words=words)

    def get_daily_breakdown(self, days: int = 7) -> list[DailyStats]:
        """Get daily breakdown for the specified number of days."""
        query = """
            SELECT date(timestamp) as day,
                   COUNT(*) as entries,
                   COALESCE(SUM(numWords), 0) as words
            FROM History
            WHERE timestamp >= datetime('now', '-' || ? || ' days')
            GROUP BY date(timestamp)
            ORDER BY day DESC
        """

        logger.debug(f"Querying daily breakdown for last {days} days")
        with sqlite3.connect(self.db_path) as conn:
            if logger.isEnabledFor(logging.DEBUG):
                formatted_query = query.strip()
                logger.debug(f"SQL Query:\n{formatted_query}")
                logger.debug(f"Parameters: ({days},)")

            cursor = conn.execute(query, (days,))
            results = []
            for row in cursor:
                day, entries, words = row
                results.append(DailyStats(date=day, entries=entries, words=words))
            logger.debug(f"Found {len(results)} days with usage")
            return results

    def get_top_apps(self, days: int = 7, limit: int = 10) -> list[AppStats]:
        """Get top apps by word count for the specified number of days."""
        query = """
            SELECT app,
                   COUNT(*) as entries,
                   COALESCE(SUM(numWords), 0) as words
            FROM History
            WHERE timestamp >= datetime('now', '-' || ? || ' days')
              AND app IS NOT NULL
            GROUP BY app
            ORDER BY words DESC
            LIMIT ?
        """

        logger.debug(f"Querying top {limit} apps for last {days} days")
        with sqlite3.connect(self.db_path) as conn:
            if logger.isEnabledFor(logging.DEBUG):
                formatted_query = query.strip()
                logger.debug(f"SQL Query:\n{formatted_query}")
                logger.debug(f"Parameters: ({days}, {limit})")

            cursor = conn.execute(query, (days, limit))
            results = []
            for row in cursor:
                app, entries, words = row
                results.append(AppStats(app=app, entries=entries, words=words))
            logger.debug(f"Found {len(results)} apps")
            return results


def display_usage(stats: UsageStats, console: rich.console.Console) -> None:
    """Display the main usage statistics."""
    console.print("[bold]Wispr Flow Weekly Usage[/bold]")
    console.print("─" * 35)

    # Usage stats
    console.print(
        f"Used:      [cyan]{stats.words:4d}[/cyan] / {stats.quota} words ([cyan]{stats.percent}%[/cyan])"
    )

    if stats.remaining >= 0:
        console.print(f"Remaining: [green]{stats.remaining:4d}[/green] words")
    else:
        console.print(f"Over by:   [red]{abs(stats.remaining):4d}[/red] words")

    console.print(f"Entries:   [cyan]{stats.entries:4d}[/cyan] dictations")
    console.print()

    # Progress bar
    if stats.words > 0:
        filled = min(20, (stats.percent * 20) // 100)
        empty = 20 - filled
        bar = "█" * filled + "░" * empty

        if stats.percent > 100:
            color = "red"
        elif stats.percent > 90:
            color = "yellow"
        else:
            color = "green"

        console.print(f"[{color}][{bar}] {stats.percent}%[/{color}]")
        console.print()

    # Warnings
    if stats.is_over_quota:
        console.print("[red]You've exceeded your free tier quota.[/red]")
        console.print("Consider upgrading to Flow Pro for unlimited usage.")
    elif stats.percent >= 90:
        console.print("[yellow]Warning: You're at 90%+ of your quota.[/yellow]")
        console.print(f"{stats.remaining} words remaining this week.")
    elif stats.percent >= 75:
        console.print("[yellow]Tip: You're at 75%+ of your weekly quota.[/yellow]")


def display_daily_breakdown(
    daily_stats: list[DailyStats], console: rich.console.Console
) -> None:
    """Display daily breakdown table."""
    if not daily_stats:
        console.print("[dim]No usage data found.[/dim]")
        return

    console.print()
    console.print("[bold]Daily Breakdown[/bold]")
    console.print("─" * 35)

    table = rich.table.Table(show_header=True, header_style="bold cyan")
    table.add_column("Date", style="dim")
    table.add_column("Entries", justify="right")
    table.add_column("Words", justify="right")

    for day in daily_stats:
        # Parse date to show day of week
        try:
            date_obj = datetime.datetime.strptime(day.date, "%Y-%m-%d")
            date_str = date_obj.strftime("%Y-%m-%d (%a)")
        except ValueError:
            date_str = day.date

        table.add_row(date_str, str(day.entries), str(day.words))

    console.print(table)


def display_top_apps(app_stats: list[AppStats], console: rich.console.Console) -> None:
    """Display top apps table."""
    if not app_stats:
        console.print("[dim]No app usage data found.[/dim]")
        return

    console.print()
    console.print("[bold]Top Apps[/bold]")
    console.print("─" * 35)

    table = rich.table.Table(show_header=True, header_style="bold cyan")
    table.add_column("App", style="dim")
    table.add_column("Entries", justify="right")
    table.add_column("Words", justify="right")

    for app in app_stats:
        # Shorten app name if it's a bundle identifier
        app_name = app.app
        if "." in app_name and len(app_name) > 30:
            parts = app_name.split(".")
            app_name = parts[-1] if parts else app_name

        table.add_row(app_name, str(app.entries), str(app.words))

    console.print(table)


def output_json(
    stats: UsageStats,
    daily_stats: list[DailyStats] | None = None,
    app_stats: list[AppStats] | None = None,
) -> None:
    """Output results in JSON format."""
    result = {
        "usage": stats.to_dict(),
    }

    if daily_stats is not None:
        result["daily"] = [day.to_dict() for day in daily_stats]

    if app_stats is not None:
        result["apps"] = [app.to_dict() for app in app_stats]

    print(json.dumps(result, indent=2))


def setup_logging(verbosity: int) -> None:
    """Setup logging based on verbosity level."""
    if verbosity == 0:
        level = logging.WARNING
    elif verbosity == 1:
        level = logging.INFO
    else:
        level = logging.DEBUG

    logging.basicConfig(
        level=level,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
    )

    logger.debug(f"Logging level set to {logging.getLevelName(level)}")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Check Wispr Flow quota usage",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Duration format examples:
  7d   - 7 days
  2w   - 2 weeks (14 days)
  1m   - 1 month (30 days)
  1y   - 1 year (365 days)

Usage examples:
  astuteanteater                           # Show usage for last 7 days
  astuteanteater --period 20d              # Show usage for last 20 days
  astuteanteater --daily                   # Show daily breakdown for last 7 days
  astuteanteater --period 20d --daily      # Show daily breakdown for last 20 days
  astuteanteater --daily 10d --period 20d  # Show usage for 20d, daily breakdown for 10d
  astuteanteater --out json                # Output as JSON

Output format examples:
  astuteanteater --out json | jq '.usage.words'
  astuteanteater --daily --out json | jq '.daily[0].words'
        """,
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase verbosity (can be used multiple times: -v, -vv, -vvv)",
    )

    parser.add_argument(
        "-d",
        "--daily",
        nargs="?",
        const="",
        metavar="DURATION",
        help="Show daily breakdown. If no duration specified, uses --period value. Examples: 7d, 2w, 1m, 1y",
    )

    parser.add_argument(
        "-a",
        "--apps",
        action="store_true",
        help="Show top apps by usage",
    )

    parser.add_argument(
        "--period",
        default="7d",
        metavar="DURATION",
        help="Time period for usage stats (default: 7d). Examples: 7d, 2w, 1m, 1y",
    )

    parser.add_argument(
        "--db",
        type=pathlib.Path,
        help="Path to Wispr Flow database (default: ~/Library/Application Support/Wispr Flow/flow.sqlite)",
    )

    parser.add_argument(
        "--out",
        "--output",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    setup_logging(args.verbose)

    try:
        # Parse period duration
        period_days = parse_duration(args.period)

        # Parse daily duration - if not specified, use period_days
        daily_days = None
        if args.daily is not None:
            if args.daily == "":
                # --daily flag used without argument, inherit from period
                daily_days = period_days
                logger.debug(f"Daily breakdown using period value: {daily_days} days")
            else:
                # --daily flag used with explicit argument
                daily_days = parse_duration(args.daily)

        db = WisprFlowDB(args.db)
        stats = db.get_usage(period_days)

        # Get additional data if requested
        daily_stats = None
        if daily_days is not None:
            daily_stats = db.get_daily_breakdown(daily_days)

        app_stats = None
        if args.apps:
            app_stats = db.get_top_apps(period_days)

        # Output results
        if args.out == "json":
            output_json(stats, daily_stats, app_stats)
        else:
            console = rich.console.Console()
            display_usage(stats, console)

            if daily_stats:
                display_daily_breakdown(daily_stats, console)

            if app_stats:
                display_top_apps(app_stats, console)

        # Exit code: 0 if under quota, 1 if over quota
        sys.exit(1 if stats.is_over_quota else 0)

    except ValueError as e:
        logger.error(str(e))
        sys.exit(2)
    except FileNotFoundError as e:
        logger.error(str(e))
        sys.exit(2)
    except sqlite3.Error as e:
        logger.error(f"Database error: {e}")
        sys.exit(2)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        if args.verbose >= 2:
            logger.exception("Full traceback:")
        sys.exit(2)
