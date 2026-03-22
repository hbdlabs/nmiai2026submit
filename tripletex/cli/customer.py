"""Tripletex CLI — customer commands."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_list_request, make_request
from cli.state import state

app = typer.Typer(name="customer", help="Manage customers.", no_args_is_help=True)


@app.command("list")
def list_customers(
    name: Optional[str] = typer.Option(None, help="Filter by name (substring match)"),
    email: Optional[str] = typer.Option(None, help="Filter by email"),
    organization_number: Optional[str] = typer.Option(None, help="Filter by org number (exact match)"),
    is_inactive: Optional[bool] = typer.Option(None, help="Filter by inactive status"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List customers."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if name:
        params["name"] = name
    if email:
        params["email"] = email
    if organization_number:
        params["organizationNumber"] = organization_number
    if is_inactive is not None:
        params["isInactive"] = is_inactive
    make_request("GET", state["base_url"], "/customer", state["token"], params=params)


@app.command("create")
def create_customer(
    name: str = typer.Option(..., help="Customer name [REQUIRED]"),
    email: Optional[str] = typer.Option(None, help="Email"),
    phone_number: Optional[str] = typer.Option(None, help="Phone number"),
    phone_number_mobile: Optional[str] = typer.Option(None, help="Mobile phone number"),
    invoice_email: Optional[str] = typer.Option(None, help="Invoice email"),
    organization_number: Optional[str] = typer.Option(None, help="Organization number"),
    is_private_individual: bool = typer.Option(False, help="Is private individual"),
    is_supplier: bool = typer.Option(False, help="Also a supplier"),
    language: Optional[str] = typer.Option(None, help="Language code (NO, EN, etc.)"),
    description: Optional[str] = typer.Option(None, help="Description"),
    website: Optional[str] = typer.Option(None, help="Website URL"),
    invoices_due_in: Optional[int] = typer.Option(None, help="Payment terms (number of days)"),
    department_id: Optional[int] = typer.Option(None, help="Department ID"),
    address_line1: Optional[str] = typer.Option(None, help="Street address"),
    postal_code: Optional[str] = typer.Option(None, help="Postal/zip code"),
    city: Optional[str] = typer.Option(None, help="City"),
) -> None:
    """Create a customer. Only name is required. Defaults: isCustomer=true, language=NO, invoicesDueIn=14."""
    body: dict = {"name": name, "isCustomer": True}
    if email:
        body["email"] = email
    if phone_number:
        body["phoneNumber"] = phone_number
    if phone_number_mobile:
        body["phoneNumberMobile"] = phone_number_mobile
    if invoice_email:
        body["invoiceEmail"] = invoice_email
    if organization_number:
        body["organizationNumber"] = organization_number
    if is_private_individual:
        body["isPrivateIndividual"] = is_private_individual
    if is_supplier:
        body["isSupplier"] = is_supplier
    if language:
        body["language"] = language
    if description:
        body["description"] = description
    if website:
        body["website"] = website
    if invoices_due_in is not None:
        body["invoicesDueIn"] = invoices_due_in
    if department_id:
        body["department"] = {"id": department_id}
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
    make_request("POST", state["base_url"], "/customer", state["token"], json_body=body)


@app.command("create-batch")
def create_customers_batch(
    json_data: str = typer.Option(..., "--json", help='JSON array of customer objects'),
) -> None:
    """Create multiple customers in one API call."""
    make_list_request("POST", state["base_url"], "/customer/list", state["token"], json_body=json.loads(json_data))


@app.command("update")
def update_customer(
    id: int = typer.Option(..., help="Customer ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    name: Optional[str] = typer.Option(None, help="Customer name"),
    email: Optional[str] = typer.Option(None, help="Email"),
    phone_number: Optional[str] = typer.Option(None, help="Phone number"),
    phone_number_mobile: Optional[str] = typer.Option(None, help="Mobile phone"),
    invoice_email: Optional[str] = typer.Option(None, help="Invoice email"),
    description: Optional[str] = typer.Option(None, help="Description"),
    website: Optional[str] = typer.Option(None, help="Website"),

) -> None:
    """Update a customer. Partial update — omitted fields keep existing values."""
    body: dict = {"id": id, "version": version}
    if name:
        body["name"] = name
    if email:
        body["email"] = email
    if phone_number:
        body["phoneNumber"] = phone_number
    if phone_number_mobile:
        body["phoneNumberMobile"] = phone_number_mobile
    if invoice_email:
        body["invoiceEmail"] = invoice_email
    if description:
        body["description"] = description
    if website:
        body["website"] = website
    make_request("PUT", state["base_url"], f"/customer/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_customer(
    id: int = typer.Option(..., help="Customer ID [REQUIRED]"),
) -> None:
    """Delete a customer."""
    make_request("DELETE", state["base_url"], f"/customer/{id}", state["token"])
