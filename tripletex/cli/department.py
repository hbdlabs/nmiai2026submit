"""Tripletex CLI — department commands."""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="department", help="Manage departments.", no_args_is_help=True)


@app.command("list")
def list_departments(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List departments."""
    make_request("GET", state["base_url"], "/department", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("create")
def create_department(
    name: str = typer.Option(..., help="Department name [REQUIRED]"),
    department_number: Optional[str] = typer.Option(None, help="Department number"),
    department_manager_id: Optional[int] = typer.Option(None, help="Manager employee ID"),
) -> None:
    """Create a department. Only name is required."""
    body: dict = {"name": name}
    if department_number:
        body["departmentNumber"] = department_number
    if department_manager_id:
        body["departmentManager"] = {"id": department_manager_id}
    make_request("POST", state["base_url"], "/department", state["token"], json_body=body)


@app.command("update")
def update_department(
    id: int = typer.Option(..., help="Department ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    name: str = typer.Option(..., help="Department name [REQUIRED]"),
    department_number: Optional[str] = typer.Option(None, help="Department number"),
    department_manager_id: Optional[int] = typer.Option(None, help="Manager employee ID"),
) -> None:
    """Update a department."""
    body: dict = {"id": id, "version": version, "name": name}
    if department_number:
        body["departmentNumber"] = department_number
    if department_manager_id:
        body["departmentManager"] = {"id": department_manager_id}
    make_request("PUT", state["base_url"], f"/department/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_department(
    id: int = typer.Option(..., help="Department ID [REQUIRED]"),
) -> None:
    """Delete a department."""
    make_request("DELETE", state["base_url"], f"/department/{id}", state["token"])
