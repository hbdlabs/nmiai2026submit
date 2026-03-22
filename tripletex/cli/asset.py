"""Tripletex CLI — asset commands for fixed assets and depreciation."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="asset", help="Manage fixed assets.", no_args_is_help=True)


@app.command("list")
def list_assets(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List all fixed assets."""
    make_request("GET", state["base_url"], "/asset", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("create")
def create_asset(
    name: str = typer.Option(..., help="Asset name [REQUIRED]"),
    acquisition_date: str = typer.Option(..., help="Date of acquisition YYYY-MM-DD [REQUIRED]"),
    acquisition_cost: float = typer.Option(..., help="Acquisition cost [REQUIRED]"),
    account_id: int = typer.Option(..., help="Asset account ID (e.g. account 1250) [REQUIRED]"),
    depreciation_account_id: int = typer.Option(..., help="Accumulated depreciation account ID [REQUIRED]"),
    lifetime: int = typer.Option(..., help="Lifetime in years [REQUIRED]"),
    description: Optional[str] = typer.Option(None, help="Description"),
    department_id: Optional[int] = typer.Option(None, help="Department ID"),
    project_id: Optional[int] = typer.Option(None, help="Project ID"),
) -> None:
    """Create a fixed asset with depreciation settings."""
    body: dict = {
        "name": name,
        "dateOfAcquisition": acquisition_date,
        "acquisitionCost": acquisition_cost,
        "account": {"id": account_id},
        "depreciationAccount": {"id": depreciation_account_id},
        "lifetime": lifetime,
    }
    if description:
        body["description"] = description
    if department_id:
        body["department"] = {"id": department_id}
    if project_id:
        body["project"] = {"id": project_id}
    make_request("POST", state["base_url"], "/asset", state["token"], json_body=body)


@app.command("get")
def get_asset(
    id: int = typer.Option(..., help="Asset ID [REQUIRED]"),
) -> None:
    """Get a single asset with full details."""
    make_request("GET", state["base_url"], f"/asset/{id}", state["token"])
