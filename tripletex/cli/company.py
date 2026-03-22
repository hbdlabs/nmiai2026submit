"""Tripletex CLI — company commands."""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="company", help="Company info and modules.", no_args_is_help=True)


@app.command("whoami")
def whoami() -> None:
    """Get current session info including company ID."""
    make_request("GET", state["base_url"], "/token/session/>whoAmI", state["token"],
                 params={"fields": "*"})


@app.command("modules")
def modules() -> None:
    """List company sales modules."""
    make_request("GET", state["base_url"], "/company/salesmodules", state["token"],
                 params={"fields": "*"})


@app.command("currencies")
def list_currencies(
    code: Optional[str] = typer.Option(None, help="Filter by currency code (e.g. EUR, USD)"),
) -> None:
    """List available currencies. Use --code to find a specific currency ID."""
    params: dict = {"fields": "*", "count": 200, "from": 0}
    if code:
        params["code"] = code
    make_request("GET", state["base_url"], "/currency", state["token"], params=params)
