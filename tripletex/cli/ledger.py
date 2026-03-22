"""Tripletex CLI — ledger commands (accounts, postings, vouchers)."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="ledger", help="Ledger accounts, postings, and vouchers.", no_args_is_help=True)
voucher_app = typer.Typer(name="voucher", help="Manage vouchers.", no_args_is_help=True)
app.add_typer(voucher_app, name="voucher")


@app.command("accounts")
def list_accounts(
    number: Optional[str] = typer.Option(None, help="Filter by account number (exact)"),
    is_bank_account: Optional[bool] = typer.Option(None, help="Filter bank accounts"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List ledger accounts."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if number:
        params["number"] = number
    if is_bank_account is not None:
        params["isBankAccount"] = is_bank_account
    make_request("GET", state["base_url"], "/ledger/account", state["token"], params=params)


@app.command("account-create")
def create_account(
    number: int = typer.Option(..., help="Account number [REQUIRED]"),
    name: str = typer.Option(..., help="Account name [REQUIRED]"),
    account_type: str = typer.Option("ASSETS", help="Account type: ASSETS, EQUITY_AND_LIABILITIES, OPERATING_REVENUES, OPERATING_EXPENSES, etc."),
) -> None:
    """Create a ledger account (use when a required account doesn't exist)."""
    body = {"number": number, "name": name, "type": account_type}
    make_request("POST", state["base_url"], "/ledger/account", state["token"], json_body=body)


@app.command("postings")
def list_postings(
    date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    date_to: str = typer.Option(..., help="To date YYYY-MM-DD (inclusive) [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(200, help="Max results"),
) -> None:
    """List ledger postings. Requires date range. dateTo is INCLUSIVE."""
    params: dict = {
        "dateFrom": date_from,
        "dateTo": date_to,
        "fields": fields,
        "count": count,
        "from": 0,
    }
    make_request("GET", state["base_url"], "/ledger/posting", state["token"], params=params)


@voucher_app.command("list")
def list_vouchers(
    date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    date_to: str = typer.Option(..., help="To date YYYY-MM-DD (EXCLUSIVE — must be > dateFrom) [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List vouchers. dateTo is EXCLUSIVE (must be strictly after dateFrom)."""
    params: dict = {
        "dateFrom": date_from,
        "dateTo": date_to,
        "fields": fields,
        "count": count,
        "from": 0,
    }
    make_request("GET", state["base_url"], "/ledger/voucher", state["token"], params=params)


@voucher_app.command("create")
def create_voucher(
    date: str = typer.Option(..., help="Voucher date YYYY-MM-DD [REQUIRED]"),
    description: str = typer.Option(..., help="Voucher description [REQUIRED]"),
    postings_json: str = typer.Option(
        ...,
        help='JSON array of postings [REQUIRED]. Each: {"account_id":N,"amount":N}. Optional: "supplier_id", "customer_id", "project_id", "department_id", "dimension1_id", "dimension2_id", "dimension3_id". Must balance to 0. POSITIVE=debit, NEGATIVE=credit.',
    ),
) -> None:
    """Create a voucher with balanced postings. For supplier invoices, include supplier_id on the AP posting."""
    postings_data = json.loads(postings_json)
    postings = []
    for i, p in enumerate(postings_data, 1):
        posting: dict = {
            "date": date,
            "account": {"id": p["account_id"]},
            "amountGross": p["amount"],
            "amountGrossCurrency": p["amount"],
            "row": i,
        }
        # Only set vatType if explicitly provided, otherwise let account default handle it
        if "vat_type_id" in p:
            posting["vatType"] = {"id": p["vat_type_id"]}
        if "supplier_id" in p:
            posting["supplier"] = {"id": p["supplier_id"]}
        if "customer_id" in p:
            posting["customer"] = {"id": p["customer_id"]}
        if "project_id" in p:
            posting["project"] = {"id": p["project_id"]}
        if "department_id" in p:
            posting["department"] = {"id": p["department_id"]}
        if "dimension1_id" in p:
            posting["freeAccountingDimension1"] = {"id": p["dimension1_id"]}
        if "dimension2_id" in p:
            posting["freeAccountingDimension2"] = {"id": p["dimension2_id"]}
        if "dimension3_id" in p:
            posting["freeAccountingDimension3"] = {"id": p["dimension3_id"]}
        postings.append(posting)
    body: dict = {"date": date, "description": description, "postings": postings}
    # Auto-set voucherType to Leverandørfaktura if any posting has a supplier_id
    has_supplier = any("supplier_id" in p for p in postings_data)
    if has_supplier:
        import requests as _requests
        try:
            r = _requests.get(f"{state['base_url']}/ledger/voucherType",
                              auth=("0", state["token"]),
                              params={"fields": "id,name", "count": 50, "from": 0}, timeout=10)
            for vt in r.json().get("values", []):
                if "leverandør" in vt.get("name", "").lower():
                    body["voucherType"] = {"id": vt["id"]}
                    break
        except Exception:
            pass
    make_request("POST", state["base_url"], "/ledger/voucher", state["token"], json_body=body)


@voucher_app.command("delete")
def delete_voucher(
    id: int = typer.Option(..., help="Voucher ID [REQUIRED]"),
) -> None:
    """Delete a voucher."""
    make_request("DELETE", state["base_url"], f"/ledger/voucher/{id}", state["token"])


@voucher_app.command("get")
def get_voucher(
    id: int = typer.Option(..., help="Voucher ID [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
) -> None:
    """Get a single voucher with its postings."""
    make_request("GET", state["base_url"], f"/ledger/voucher/{id}", state["token"],
                 params={"fields": fields})


@app.command("accounting-periods")
def list_accounting_periods(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List accounting periods."""
    make_request("GET", state["base_url"], "/ledger/accountingPeriod", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("balance-sheet")
def balance_sheet(
    date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    date_to: str = typer.Option(..., help="To date YYYY-MM-DD [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """Get balance sheet for a date range."""
    make_request("GET", state["base_url"], "/balanceSheet", state["token"],
                 params={"dateFrom": date_from, "dateTo": date_to, "fields": fields, "count": count, "from": 0})


@app.command("dimension-create")
def create_dimension(
    name: str = typer.Option(..., help="Dimension name [REQUIRED]"),
) -> None:
    """Create a custom accounting dimension."""
    make_request("POST", state["base_url"], "/ledger/accountingDimensionName", state["token"],
                 json_body={"dimensionName": name})


@app.command("dimension-list")
def list_dimensions(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List accounting dimensions."""
    make_request("GET", state["base_url"], "/ledger/accountingDimensionName", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("dimension-value-create")
def create_dimension_value(
    dimension_id: int = typer.Option(..., help="Dimension ID [REQUIRED]"),
    value: str = typer.Option(..., help="Dimension value [REQUIRED]"),
) -> None:
    """Create a value for an accounting dimension."""
    make_request("POST", state["base_url"], "/ledger/accountingDimensionValue", state["token"],
                 json_body={"dimensionIndex": dimension_id, "displayName": value})


@app.command("dimension-value-list")
def list_dimension_values(
    dimension_id: Optional[int] = typer.Option(None, help="Filter by dimension ID"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List accounting dimension values."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if dimension_id:
        params["accountingDimensionNameId"] = dimension_id
    make_request("GET", state["base_url"], "/ledger/accountingDimensionValue", state["token"], params=params)


@app.command("vat-types")
def list_vat_types(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List VAT types (mva-koder). Use the ID when creating products with specific VAT rates."""
    make_request("GET", state["base_url"], "/ledger/vatType", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@voucher_app.command("reverse")
def reverse_voucher(
    id: int = typer.Option(..., help="Voucher ID to reverse [REQUIRED]"),
    date: str = typer.Option(..., help="Reversal date YYYY-MM-DD [REQUIRED]"),
) -> None:
    """Reverse a voucher (e.g. reverse a payment). Creates an opposing voucher that cancels the original."""
    make_request("PUT", state["base_url"], f"/ledger/voucher/{id}/:reverse",
                 state["token"], params={"date": date})


@app.command("voucher-types")
def list_voucher_types(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List voucher types."""
    make_request("GET", state["base_url"], "/ledger/voucherType", state["token"],
                 params={"fields": fields, "count": count, "from": 0})
