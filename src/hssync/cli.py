import click
from .worker import sync_companies_to_hubspot


@click.group()
def cli():
    pass


@cli.command()
@click.option("--object", "object_name", required=True)
@click.option("--since", default="24h")
def sync(object_name: str, since: str):
    if object_name == "companies":
        click.echo(sync_companies_to_hubspot())
    else:
        raise click.UsageError(f"unknown object {object_name}")


if __name__ == "__main__":
    cli()
