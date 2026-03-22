"""Tripletex CLI — invoice commands."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="invoice", help="Manage invoices.", no_args_is_help=True)


@app.command("list")
def list_invoices(
    invoice_date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    invoice_date_to: str = typer.Option(..., help="To date YYYY-MM-DD [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List invoices. Requires date range."""
    params: dict = {
        "invoiceDateFrom": invoice_date_from,
        "invoiceDateTo": invoice_date_to,
        "fields": fields,
        "count": count,
        "from": 0,
    }
    make_request("GET", state["base_url"], "/invoice", state["token"], params=params)


@app.command("create")
def create_invoice(
    invoice_date: str = typer.Option(..., help="Invoice date YYYY-MM-DD [REQUIRED]"),
    invoice_due_date: str = typer.Option(..., help="Due date YYYY-MM-DD [REQUIRED]"),
    order_ids: str = typer.Option(..., help="Comma-separated order IDs [REQUIRED]"),
    comment: Optional[str] = typer.Option(None, help="Invoice comment"),
) -> None:
    """Create an invoice from orders. Prerequisites: company bank account set, valid VAT types, orders not already invoiced."""
    orders = [{"id": int(oid.strip())} for oid in order_ids.split(",")]
    body: dict = {
        "invoiceDate": invoice_date,
        "invoiceDueDate": invoice_due_date,
        "orders": orders,
    }
    if comment:
        body["comment"] = comment
    make_request("POST", state["base_url"], "/invoice", state["token"], json_body=body)


@app.command("get")
def get_invoice(
    id: int = typer.Option(..., help="Invoice ID [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
) -> None:
    """Get a single invoice with full details including amount."""
    make_request("GET", state["base_url"], f"/invoice/{id}", state["token"], params={"fields": fields})


@app.command("send")
def send_invoice(
    id: int = typer.Option(..., help="Invoice ID [REQUIRED]"),
    send_type: str = typer.Option("EMAIL", help="Send type: EMAIL, EHF, EFAKTURA"),
) -> None:
    """Send an invoice to the customer."""
    make_request("PUT", state["base_url"], f"/invoice/{id}/:send", state["token"],
                 params={"sendType": send_type})


@app.command("setup-bank-account")
def setup_bank_account(
    bank_account_number: str = typer.Option(..., help="Norwegian 11-digit bank account number [REQUIRED]"),
) -> None:
    """Set bank account on ledger account 1920 (required before creating invoices)."""
    params = {"number": "1920", "fields": "id,number,name,version,bankAccountNumber"}
    data = make_request("GET", state["base_url"], "/ledger/account", state["token"], params=params, silent=True)
    if not data.get("values"):
        print(json.dumps({"error": "Account 1920 not found"}))
        raise typer.Exit(1)
    account = data["values"][0]
    body = {
        "id": account["id"],
        "version": account["version"],
        "number": account["number"],
        "name": account["name"],
        "bankAccountNumber": bank_account_number,
    }
    make_request("PUT", state["base_url"], f"/ledger/account/{account['id']}", state["token"], json_body=body)


@app.command("payment")
def register_payment(
    invoice_id: int = typer.Option(..., help="Invoice ID [REQUIRED]"),
    payment_date: str = typer.Option(..., help="Payment date YYYY-MM-DD [REQUIRED]"),
    payment_type_id: int = typer.Option(..., help="Payment type ID [REQUIRED] — use 'invoice payment-types' to list"),
    paid_amount: float = typer.Option(..., help="Amount paid in NOK [REQUIRED]"),
    paid_amount_currency: Optional[float] = typer.Option(None, help="Amount paid in invoice currency (for foreign currency invoices)"),
) -> None:
    """Register a payment on an invoice. For foreign currency: use --paid-amount for NOK received, --paid-amount-currency for original currency amount. Tripletex auto-calculates agio/disagio."""
    params: dict = {
        "paymentDate": payment_date,
        "paymentTypeId": payment_type_id,
        "paidAmount": paid_amount,
    }
    if paid_amount_currency is not None:
        params["paidAmountCurrency"] = paid_amount_currency
    make_request("PUT", state["base_url"], f"/invoice/{invoice_id}/:payment", state["token"], params=params)


@app.command("credit-note")
def create_credit_note(
    invoice_id: int = typer.Option(..., help="Invoice ID to credit [REQUIRED]"),
    date: str = typer.Option(..., help="Credit note date YYYY-MM-DD [REQUIRED]"),
    comment: Optional[str] = typer.Option(None, help="Comment on credit note"),
) -> None:
    """Create a credit note for an invoice. Returns the new credit note invoice."""
    params: dict = {"date": date}
    if comment:
        params["comment"] = comment
    make_request("PUT", state["base_url"], f"/invoice/{invoice_id}/:createCreditNote", state["token"], params=params)


@app.command("payment-types")
def list_payment_types() -> None:
    """List available invoice payment types."""
    make_request("GET", state["base_url"], "/invoice/paymentType", state["token"],
                 params={"fields": "*", "count": 100, "from": 0})
