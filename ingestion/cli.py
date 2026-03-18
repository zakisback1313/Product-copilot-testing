"""
Ingestion CLI — manual trigger and status commands.
Usage:
  python -m ingestion.cli run-all
  python -m ingestion.cli run-connector --source JIRA
  python -m ingestion.cli status
"""
import os
import sys

import click
from dotenv import load_dotenv

load_dotenv()


@click.group()
def cli():
    """Product Copilot — Ingestion CLI"""


@cli.command("run-all")
def run_all():
    """Trigger a full ingestion pipeline run for all sources."""
    _init()
    from db.base import get_engine
    from ingestion.models import RunType
    from ingestion.orchestration_service import IngestionOrchestrationService

    svc = IngestionOrchestrationService(get_engine())
    click.echo("Starting full ingestion run...")
    results = svc.run_all(run_type=RunType.MANUAL)
    for r in results:
        status_icon = "✓" if r.status == "SUCCESS" else ("~" if r.status == "PARTIAL" else "✗")
        click.echo(
            f"  {status_icon} {r.source_name}: {r.status} "
            f"(fetched={r.records_fetched}, upserted={r.records_upserted})"
        )
    click.echo("Done.")


@cli.command("run-connector")
@click.option("--source", required=True, help="Source name (e.g. JIRA, SALESFORCE, KLAS)")
def run_connector(source: str):
    """Manually trigger a single connector by source name."""
    _init()
    from db.base import get_engine
    from ingestion.orchestration_service import IngestionOrchestrationService, RateLimitError

    svc = IngestionOrchestrationService(get_engine())
    try:
        result = svc.run_source(source.upper())
        status_icon = "✓" if result.status == "SUCCESS" else ("~" if result.status == "PARTIAL" else "✗")
        click.echo(
            f"{status_icon} {result.source_name}: {result.status} "
            f"(fetched={result.records_fetched}, upserted={result.records_upserted})"
        )
        if result.error_message:
            click.echo(f"  Error: {result.error_message}")
    except RateLimitError as exc:
        click.echo(f"Rate limited: {exc}", err=True)
        sys.exit(1)
    except ValueError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@cli.command("status")
def status():
    """Display current freshness status for all data sources."""
    _init()
    from db.base import get_engine
    from ingestion.orchestration_service import IngestionOrchestrationService

    svc = IngestionOrchestrationService(get_engine())
    statuses = svc.get_source_statuses()

    if not statuses:
        click.echo("No source freshness records found. Run ingestion first.")
        return

    click.echo(f"\n{'SOURCE':<20} {'STATUS':<12} {'STALE':<8} {'LAST RUN':<26} {'LAST SUCCESS'}")
    click.echo("-" * 90)
    for s in statuses:
        stale_flag = "YES" if s["is_stale"] else "no"
        click.echo(
            f"{s['source']:<20} {s['status']:<12} {stale_flag:<8} "
            f"{s['last_run']:<26} {s['last_success']}"
        )
    click.echo()


def _init():
    """Initialise logging and database before any command runs."""
    from ingestion.logging_config import configure_logging
    from db.base import init_db

    configure_logging(os.environ.get("LOG_LEVEL", "INFO"))
    init_db()


if __name__ == "__main__":
    cli()
