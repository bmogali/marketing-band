"""Command-line interface for the marketing-band pipeline."""

from __future__ import annotations

import asyncio

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .agents.registry import AGENT_SPECS
from .band.types import Event
from .config import HumanMode, get_settings
from .logging_setup import setup_logging
from .models import Brief, Channel
from .orchestrator import CampaignOrchestrator

app = typer.Typer(add_completion=False, help="Multi-agent marketing pipeline on band.ai")
console = Console()


def _parse_channels(value: str) -> list[Channel]:
    out: list[Channel] = []
    for token in value.split(","):
        token = token.strip().lower()
        if not token:
            continue
        try:
            out.append(Channel(token))
        except ValueError:
            raise typer.BadParameter(
                f"Unknown channel {token!r}. Valid: "
                f"{', '.join(c.value for c in Channel)}")
    return out or [Channel.EMAIL]


@app.command()
def agents() -> None:
    """List the expert agents in the mesh."""
    table = Table(title="Expert agent mesh")
    table.add_column("Handle", style="cyan")
    table.add_column("Role")
    table.add_column("Framework (band adapter)", style="magenta")
    table.add_column("Responsibility")
    for spec in AGENT_SPECS:
        table.add_row(f"@{spec['key']}", spec["role"], spec["framework"],
                      spec["description"])
    console.print(table)


@app.command()
def run(
    brief: str = typer.Option(..., "--brief", "-b", help="The idea/intent/brief."),
    product: str = typer.Option(None, "--product", "-p"),
    audience: str = typer.Option(None, "--audience", "-a"),
    channels: str = typer.Option("email,twitter,linkedin", "--channels", "-c"),
    goals: str = typer.Option("", "--goals", "-g", help="Comma-separated goals."),
    industry: str = typer.Option("general", "--industry"),
    interactive: bool = typer.Option(False, "--interactive", "-i",
                                     help="Prompt for human gate decisions."),
    trace: bool = typer.Option(False, "--trace",
                               help="Export traces to Arize Phoenix."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run a full campaign through the agent mesh."""
    import logging

    from .config import Tracing

    setup_logging(logging.DEBUG if verbose else logging.INFO)
    settings = get_settings()
    if interactive:
        settings.human_mode = HumanMode.INTERACTIVE
    if trace:
        settings.tracing = Tracing.PHOENIX

    brief_obj = Brief(
        intent=brief,
        product=product,
        audience=audience,
        goals=[g.strip() for g in goals.split(",") if g.strip()],
        channels=_parse_channels(channels),
        industry=industry,
    )

    console.print(Panel.fit(
        f"[bold]{brief_obj.product or brief_obj.intent}[/bold]\n"
        f"channels: {', '.join(c.value for c in brief_obj.channels)} | "
        f"mode: {settings.band_mode.value} | "
        f"llm: {settings.llm_label} | "
        f"tracing: {settings.tracing.value}",
        title="🚀 Launching campaign"))

    asyncio.run(_run(brief_obj, settings))


async def _run(brief_obj: Brief, settings) -> None:
    orch = CampaignOrchestrator(settings=settings)

    def on_event(event: Event) -> None:
        if event.type == "message":
            console.print(f"  [dim]{event.data.get('feed', '')}[/dim]")
        elif event.type == "stage":
            stage = event.data.get("stage") or event.data.get("event")
            if stage:
                console.print(f"[bold blue]▶ {stage}[/bold blue]")
        elif event.type == "decision":
            console.print(f"[yellow]👤 {event.data['gate']}: "
                          f"{event.data['decision']}[/yellow]")

    orch.runtime.subscribe(on_event)
    state = await orch.run_campaign(brief_obj)
    await orch.close()

    _print_result(state, settings)


def _print_result(state, settings) -> None:
    color = {"published": "green", "rejected": "red", "failed": "red"}.get(
        state.status, "yellow")
    console.print(Panel.fit(
        f"status: [bold {color}]{state.status}[/bold {color}]\n"
        f"rework cycles: {len(state.revisions)} | reviews: {len(state.reviews)} | "
        f"human decisions: {len(state.human_decisions)}\n"
        f"artifacts: {settings.output_dir}/{state.id}/",
        title="📊 Result"))

    if state.deliverable:
        for c in state.deliverable.channels:
            flag = "" if c.within_limit else " [red](OVER LIMIT)[/red]"
            console.print(Panel(
                (f"[bold]{c.headline}[/bold]\n" if c.headline else "")
                + c.body
                + (f"\n\n[italic]CTA: {c.call_to_action}[/italic]" if c.call_to_action else "")
                + (f"\n{' '.join(c.hashtags)}" if c.hashtags else "")
                + (f"\n\n[dim]Disclosures: {' '.join(c.disclosures)}[/dim]"
                   if c.disclosures else ""),
                title=f"📣 {c.channel.value} ({c.character_count} chars){flag}"))


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000,
          trace: bool = typer.Option(False, "--trace",
                                     help="Export traces to Arize Phoenix.")) -> None:
    """Launch the web dashboard + HTTP API."""
    import os

    import uvicorn

    if trace:
        # Set before the app imports settings so campaigns pick it up.
        os.environ["MB_TRACING"] = "phoenix"

    setup_logging()
    tracing = os.environ.get("MB_TRACING", "none")
    console.print(f"[green]Dashboard:[/green] http://{host}:{port}  "
                  f"[dim](tracing: {tracing})[/dim]")
    uvicorn.run("marketing_band.api:app", host=host, port=port, factory=False)


if __name__ == "__main__":
    app()
