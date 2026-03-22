"""Tripletex CLI — supplier commands."""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="supplier", help="Manage suppliers.", no_args_is_help=True)


@app.command("list")
def list_suppliers(
    name: Optional[str] = typer.Option(None, help="Filter by name"),
    organization_number: Optional[str] = typer.Option(None, help="Filter by organization number"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List suppliers."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if name:
        params["name"] = name
    if organization_number:
        params["organizationNumber"] = organization_number
    make_request("GET", state["base_url"], "/supplier", state["token"], params=params)


@app.command("create")
def create_supplier(
    name: str = typer.Option(..., help="Supplier name [REQUIRED]"),
    email: Optional[str] = typer.Option(None, help="Email"),
    phone_number: Optional[str] = typer.Option(None, help="Phone number"),
    organization_number: Optional[str] = typer.Option(None, help="Organization number"),
    address_line1: Optional[str] = typer.Option(None, help="Street address"),
    postal_code: Optional[str] = typer.Option(None, help="Postal/zip code"),
    city: Optional[str] = typer.Option(None, help="City"),
) -> None:
    """Create a supplier."""
    body: dict = {"name": name, "isSupplier": True}
    if email:
        body["email"] = email
    if phone_number:
        body["phoneNumber"] = phone_number
    if organization_number:
        body["organizationNumber"] = organization_number
    if address_line1 or postal_code or city:
        address = {}
        if address_line1:
            address["addressLine1"] = address_line1
        if postal_code:
            address["postalCode"] = postal_code
        if city:
            address["city"] = city
        body["physicalAddress"] = address
        body["postalAddress"] = address
    make_request("POST", state["base_url"], "/supplier", state["token"], json_body=body)


@app.command("update")
def update_supplier(
    id: int = typer.Option(..., help="Supplier ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    name: Optional[str] = typer.Option(None, help="Supplier name"),
    email: Optional[str] = typer.Option(None, help="Email"),
    phone_number: Optional[str] = typer.Option(None, help="Phone number"),
) -> None:
    """Update a supplier."""
    body: dict = {"id": id, "version": version}
    if name:
        body["name"] = name
    if email:
        body["email"] = email
    if phone_number:
        body["phoneNumber"] = phone_number
    make_request("PUT", state["base_url"], f"/supplier/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_supplier(
    id: int = typer.Option(..., help="Supplier ID [REQUIRED]"),
) -> None:
    """Delete a supplier."""
    make_request("DELETE", state["base_url"], f"/supplier/{id}", state["token"])
