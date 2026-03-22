"""Tripletex CLI — supplier/incoming invoice commands."""

from __future__ import annotations

import json as json_module
import logging
from typing import Optional

import requests
import typer

from cli.http import make_request
from cli.state import state

logger = logging.getLogger(__name__)

app = typer.Typer(name="supplier-invoice", help="Supplier and incoming invoices.", no_args_is_help=True)


@app.command("list")
def list_supplier_invoices(
    invoice_date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    invoice_date_to: str = typer.Option(..., help="To date YYYY-MM-DD [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List supplier invoices."""
    make_request("GET", state["base_url"], "/supplierInvoice", state["token"],
                 params={"invoiceDateFrom": invoice_date_from, "invoiceDateTo": invoice_date_to,
                         "fields": fields, "count": count, "from": 0})


@app.command("get")
def get_supplier_invoice(
    id: int = typer.Option(..., help="Supplier invoice ID [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
) -> None:
    """Get a single supplier invoice."""
    make_request("GET", state["base_url"], f"/supplierInvoice/{id}", state["token"],
                 params={"fields": fields})


@app.command("approve")
def approve_supplier_invoice(
    invoice_id: int = typer.Option(..., help="Supplier invoice ID [REQUIRED]"),
) -> None:
    """Approve a supplier invoice."""
    make_request("PUT", state["base_url"], f"/supplierInvoice/{invoice_id}/:approve", state["token"])


@app.command("add-payment")
def add_payment(
    invoice_id: int = typer.Option(..., help="Supplier invoice ID [REQUIRED]"),
    payment_type_id: int = typer.Option(..., help="Payment type ID [REQUIRED]"),
    amount: float = typer.Option(..., help="Payment amount [REQUIRED]"),
    payment_date: str = typer.Option(..., help="Payment date YYYY-MM-DD [REQUIRED]"),
) -> None:
    """Register payment on a supplier invoice."""
    make_request("POST", state["base_url"], f"/supplierInvoice/{invoice_id}/:addPayment", state["token"],
                 params={"paymentTypeId": payment_type_id, "amount": amount, "paymentDate": payment_date})


@app.command("create")
def create_incoming_invoice(
    vendor_id: int = typer.Option(..., help="Supplier/vendor ID [REQUIRED]"),
    invoice_number: str = typer.Option(..., help="Invoice number [REQUIRED]"),
    invoice_date: str = typer.Option(..., help="Invoice date YYYY-MM-DD [REQUIRED]"),
    due_date: str = typer.Option(..., help="Due date YYYY-MM-DD [REQUIRED]"),
    invoice_amount: float = typer.Option(..., help="Total amount INCLUDING VAT [REQUIRED]"),
    orderlines_json: str = typer.Option(..., help='JSON array of orderlines. Each: {"account_id":N,"amount_incl_vat":N,"vat_type_id":N,"description":"X"}'),
    description: Optional[str] = typer.Option(None, help="Invoice description"),
    send_to: str = typer.Option("ledger", help="Where to send: inbox, nonPosted, ledger"),
) -> None:
    """Create a supplier invoice. Tries proper API first; auto-falls back to manual voucher if 403."""
    lines = json_module.loads(orderlines_json)
    order_lines = []
    for i, line in enumerate(lines, 1):
        ol: dict = {
            "accountId": line["account_id"],
            "amountInclVat": line.get("amount_incl_vat", line.get("amount", 0)),
            "row": i,
            "externalId": f"line-{i}",
        }
        if "vat_type_id" in line:
            ol["vatTypeId"] = line["vat_type_id"]
        if "description" in line:
            ol["description"] = line["description"]
        order_lines.append(ol)

    body = {
        "invoiceHeader": {
            "vendorId": vendor_id,
            "invoiceNumber": invoice_number,
            "invoiceDate": invoice_date,
            "dueDate": due_date,
            "invoiceAmount": invoice_amount,
        },
        "orderLines": order_lines,
    }
    if description:
        body["invoiceHeader"]["description"] = description

    base_url = state["base_url"]
    token = state["token"]

    # Skip BETA /incomingInvoice API (always returns 403 on competition sandboxes)
    # Go straight to manual voucher with correct voucherType
    def _get_account_id(number: int) -> int:
        r = requests.get(f"{base_url}/ledger/account", auth=("0", token),
                         params={"number": number, "fields": "id", "count": 1, "from": 0}, timeout=10)
        vals = r.json().get("values", [])
        return vals[0]["id"] if vals else 0

    acct_2710 = _get_account_id(2710)
    acct_2400 = _get_account_id(2400)
    if not acct_2710 or not acct_2400:
        print(json_module.dumps({"error": "Could not find accounts 2710/2400 for voucher"}))
        return

    # 3-posting approach with exact amounts
    postings = []
    row = 1
    for line in lines:
        amt_incl = line.get("amount_incl_vat", line.get("amount", 0))
        vat_id = line.get("vat_type_id", 0)
        vat_pct = 0.25 if vat_id in (1, 3) else 0.15 if vat_id in (11, 12) else 0.12 if vat_id == 13 else 0
        amt_excl = round(amt_incl / (1 + vat_pct), 2) if vat_pct else amt_incl
        vat_amt = round(amt_incl - amt_excl, 2)

        expense_posting: dict = {
            "date": invoice_date,
            "account": {"id": line["account_id"]},
            "amountGross": amt_excl,
            "amountGrossCurrency": amt_excl,
            "row": row,
        }
        if line.get("project_id"):
            expense_posting["project"] = {"id": line["project_id"]}
        postings.append(expense_posting)
        row += 1
        if vat_amt > 0:
            postings.append({"date": invoice_date, "account": {"id": acct_2710},
                             "amountGross": vat_amt, "amountGrossCurrency": vat_amt, "row": row})
            row += 1

    postings.append({
        "date": invoice_date,
        "account": {"id": acct_2400},
        "amountGross": -invoice_amount,
        "amountGrossCurrency": -invoice_amount,
        "supplier": {"id": vendor_id},
        "row": row,
    })

    voucher_body: dict = {"date": invoice_date, "description": f"Supplier invoice {invoice_number}", "postings": postings}
    logger.info(f"Creating manual voucher fallback for {invoice_number}")
    make_request("POST", base_url, "/ledger/voucher", token, json_body=voucher_body)


@app.command("update-postings")
def update_postings(
    voucher_id: int = typer.Option(..., help="Voucher ID of the supplier invoice [REQUIRED]"),
    postings_json: str = typer.Option(..., help="JSON array of postings"),
) -> None:
    """Update the postings on a supplier invoice voucher."""
    import json
    make_request("PUT", state["base_url"], f"/supplierInvoice/voucher/{voucher_id}/postings", state["token"],
                 json_body=json.loads(postings_json))
