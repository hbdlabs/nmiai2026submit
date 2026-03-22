"""Tripletex CLI — contact commands."""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="contact", help="Manage contacts.", no_args_is_help=True)


@app.command("list")
def list_contacts(
    customer_id: Optional[int] = typer.Option(None, help="Filter by customer ID"),
    email: Optional[str] = typer.Option(None, help="Filter by email"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List contacts."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if customer_id:
        params["customerId"] = customer_id
    if email:
        params["email"] = email
    make_request("GET", state["base_url"], "/contact", state["token"], params=params)


@app.command("create")
def create_contact(
    first_name: Optional[str] = typer.Option(None, help="First name"),
    last_name: Optional[str] = typer.Option(None, help="Last name"),
    email: Optional[str] = typer.Option(None, help="Email"),
    customer_id: Optional[int] = typer.Option(None, help="Customer ID to link to"),
    phone_mobile: Optional[str] = typer.Option(None, help="Mobile phone"),
    phone_work: Optional[str] = typer.Option(None, help="Work phone"),

) -> None:
    """Create a contact. At least one of first-name, last-name, or email is required."""
    if not (first_name or last_name or email):
        import json
        print(json.dumps({"error": "At least one of --first-name, --last-name, or --email is required"}))
        raise typer.Exit(1)
    body: dict = {}
    if first_name:
        body["firstName"] = first_name
    if last_name:
        body["lastName"] = last_name
    if email:
        body["email"] = email
    if customer_id:
        body["customer"] = {"id": customer_id}
    if phone_mobile:
        body["phoneNumberMobile"] = phone_mobile
    if phone_work:
        body["phoneNumberWork"] = phone_work
    make_request("POST", state["base_url"], "/contact", state["token"], json_body=body)


@app.command("update")
def update_contact(
    id: int = typer.Option(..., help="Contact ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    customer_id: int = typer.Option(..., help="Customer ID [REQUIRED on update]"),
    first_name: Optional[str] = typer.Option(None, help="First name"),
    last_name: Optional[str] = typer.Option(None, help="Last name"),
    email: Optional[str] = typer.Option(None, help="Email"),
    phone_mobile: Optional[str] = typer.Option(None, help="Mobile phone"),
    phone_work: Optional[str] = typer.Option(None, help="Work phone"),
) -> None:
    """Update a contact. Must include customer-id."""
    body: dict = {"id": id, "version": version, "customer": {"id": customer_id}}
    if first_name:
        body["firstName"] = first_name
    if last_name:
        body["lastName"] = last_name
    if email:
        body["email"] = email
    if phone_mobile:
        body["phoneNumberMobile"] = phone_mobile
    if phone_work:
        body["phoneNumberWork"] = phone_work
    make_request("PUT", state["base_url"], f"/contact/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_contact(
    id: int = typer.Option(..., help="Contact ID [REQUIRED]"),
) -> None:
    """Delete a contact."""
    make_request("DELETE", state["base_url"], f"/contact/{id}", state["token"])
