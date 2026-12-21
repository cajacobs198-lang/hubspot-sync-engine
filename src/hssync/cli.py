import re
from datetime import datetime, timedelta, timezone

import click
from .worker import sync_companies_to_hubspot


@click.group()
def cli():
    pass


@cli.command()
@click.option("--object", "object_name", required=True)
@click.option("--since", default="24h", show_default=True, help="UTC lookback, e.g. 30m, 1h or 7d.")
def sync(object_name: str, since: str):
    if object_name == "companies":
        match = re.fullmatch(r"([1-9][0-9]{0,8})([mhd])", since)
        if not match:
            raise click.BadParameter("expected a positive duration like 30m, 1h or 7d", param_hint="--since")
        amount, unit = match.groups()
        units = {"m": "minutes", "h": "hours", "d": "days"}
        try:
            # SourceCompany.updated_at stores naive UTC.
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            cutoff = now - timedelta(**{units[unit]: int(amount)})
        except OverflowError as exc:
            raise click.BadParameter("duration out of range", param_hint="--since") from exc
        click.echo(sync_companies_to_hubspot(since=cutoff))
    else:
        raise click.UsageError(f"unknown object {object_name}")


if __name__ == "__main__":
    cli()
