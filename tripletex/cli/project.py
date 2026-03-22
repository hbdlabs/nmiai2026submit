"""Tripletex CLI — project commands."""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="project", help="Manage projects.", no_args_is_help=True)


@app.command("list")
def list_projects(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List projects."""
    make_request("GET", state["base_url"], "/project", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("create")
def create_project(
    name: str = typer.Option(..., help="Project name [REQUIRED]"),
    project_manager_id: int = typer.Option(..., help="Project manager employee ID [REQUIRED]"),
    start_date: str = typer.Option(..., help="Start date YYYY-MM-DD [REQUIRED]"),
    end_date: Optional[str] = typer.Option(None, help="End date YYYY-MM-DD"),
    customer_id: Optional[int] = typer.Option(None, help="Customer ID to link"),
    department_id: Optional[int] = typer.Option(None, help="Department ID"),
    description: Optional[str] = typer.Option(None, help="Project description"),
    is_internal: Optional[bool] = typer.Option(None, help="Internal project"),
    reference: Optional[str] = typer.Option(None, help="Reference"),
    number: Optional[str] = typer.Option(None, help="Project number (auto-generated if not set)"),
    is_fixed_price: Optional[bool] = typer.Option(None, help="Is fixed price project"),
    fixed_price: Optional[float] = typer.Option(None, help="Fixed price amount in NOK"),
) -> None:
    """Create a project. Requires name, project-manager-id, start-date."""
    body: dict = {
        "name": name,
        "projectManager": {"id": project_manager_id},
        "startDate": start_date,
    }
    if end_date:
        body["endDate"] = end_date
    if is_fixed_price is not None:
        body["isFixedPrice"] = is_fixed_price
    if fixed_price is not None:
        body["fixedprice"] = fixed_price
    if customer_id:
        body["customer"] = {"id": customer_id}
    if department_id:
        body["department"] = {"id": department_id}
    if description:
        body["description"] = description
    if is_internal is not None:
        body["isInternal"] = is_internal
    if reference:
        body["reference"] = reference
    if number:
        body["number"] = number
    make_request("POST", state["base_url"], "/project", state["token"], json_body=body)


@app.command("update")
def update_project(
    id: int = typer.Option(..., help="Project ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    name: str = typer.Option(..., help="Project name [REQUIRED]"),
    project_manager_id: int = typer.Option(..., help="Project manager ID [REQUIRED]"),
    start_date: str = typer.Option(..., help="Start date [REQUIRED]"),
    end_date: Optional[str] = typer.Option(None, help="End date"),
    customer_id: Optional[int] = typer.Option(None, help="Customer ID"),
    description: Optional[str] = typer.Option(None, help="Description"),
    is_fixed_price: Optional[bool] = typer.Option(None, help="Is fixed price project"),
    fixed_price: Optional[float] = typer.Option(None, help="Fixed price amount in NOK"),
) -> None:
    """Update a project."""
    body: dict = {
        "id": id, "version": version, "name": name,
        "projectManager": {"id": project_manager_id}, "startDate": start_date,
    }
    if end_date:
        body["endDate"] = end_date
    if customer_id:
        body["customer"] = {"id": customer_id}
    if description:
        body["description"] = description
    if is_fixed_price is not None:
        body["isFixedPrice"] = is_fixed_price
    if fixed_price is not None:
        body["fixedprice"] = fixed_price
    make_request("PUT", state["base_url"], f"/project/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_project(
    id: int = typer.Option(..., help="Project ID [REQUIRED]"),
) -> None:
    """Delete a project."""
    make_request("DELETE", state["base_url"], f"/project/{id}", state["token"])
