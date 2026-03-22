"""Tripletex CLI — bank reconciliation commands (Tier 3)."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="bank", help="Bank statements and reconciliation.", no_args_is_help=True)
reconciliation_app = typer.Typer(name="reconciliation", help="Bank reconciliation.", no_args_is_help=True)
app.add_typer(reconciliation_app, name="reconciliation")


@app.command("list")
def list_banks(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List available banks."""
    make_request("GET", state["base_url"], "/bank", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("statements")
def list_statements(
    account_id: Optional[int] = typer.Option(None, help="Filter by account ID"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List bank statements."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if account_id:
        params["accountId"] = account_id
    make_request("GET", state["base_url"], "/bank/statement", state["token"], params=params)


@app.command("statement-transactions")
def list_statement_transactions(
    bank_statement_id: int = typer.Option(..., help="Bank statement ID [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List transactions in a bank statement."""
    make_request("GET", state["base_url"], "/bank/statement/transaction", state["token"],
                 params={"bankStatementId": bank_statement_id, "fields": fields, "count": count, "from": 0})


@reconciliation_app.command("list")
def list_reconciliations(
    account_id: Optional[int] = typer.Option(None, help="Filter by account ID"),
    accounting_period_id: Optional[int] = typer.Option(None, help="Filter by accounting period ID"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List bank reconciliations."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if account_id:
        params["accountId"] = account_id
    if accounting_period_id:
        params["accountingPeriodId"] = accounting_period_id
    make_request("GET", state["base_url"], "/bank/reconciliation", state["token"], params=params)


@reconciliation_app.command("create")
def create_reconciliation(
    account_id: int = typer.Option(..., help="Ledger account ID (e.g. 1920 bank account) [REQUIRED]"),
    accounting_period_id: int = typer.Option(..., help="Accounting period ID [REQUIRED]"),
    reconciliation_type: str = typer.Option("MANUAL", help="Type: MANUAL or AUTO_PAY"),
) -> None:
    """Create a bank reconciliation for an account and period."""
    body: dict = {
        "account": {"id": account_id},
        "accountingPeriod": {"id": accounting_period_id},
        "type": reconciliation_type,
    }
    make_request("POST", state["base_url"], "/bank/reconciliation", state["token"], json_body=body)


@reconciliation_app.command("close")
def close_reconciliation(
    id: int = typer.Option(..., help="Reconciliation ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    closing_balance: float = typer.Option(..., help="Bank closing balance [REQUIRED]"),
    account_id: int = typer.Option(..., help="Account ID [REQUIRED]"),
    accounting_period_id: int = typer.Option(..., help="Accounting period ID [REQUIRED]"),
) -> None:
    """Close a bank reconciliation with a closing balance."""
    body: dict = {
        "id": id,
        "version": version,
        "account": {"id": account_id},
        "accountingPeriod": {"id": accounting_period_id},
        "isClosed": True,
        "bankAccountClosingBalanceCurrency": closing_balance,
    }
    make_request("PUT", state["base_url"], f"/bank/reconciliation/{id}", state["token"], json_body=body)


@reconciliation_app.command("match")
def create_match(
    reconciliation_id: int = typer.Option(..., help="Bank reconciliation ID [REQUIRED]"),
    transaction_ids_json: str = typer.Option("[]", help="JSON array of transaction IDs"),
    posting_ids_json: str = typer.Option("[]", help="JSON array of posting IDs"),
) -> None:
    """Match bank transactions to ledger postings in a reconciliation."""
    transactions = [{"id": tid} for tid in json.loads(transaction_ids_json)]
    postings = [{"id": pid} for pid in json.loads(posting_ids_json)]
    body: dict = {
        "bankReconciliation": {"id": reconciliation_id},
        "transactions": transactions,
        "postings": postings,
        "type": "MANUAL",
    }
    make_request("POST", state["base_url"], "/bank/reconciliation/match", state["token"], json_body=body)


@reconciliation_app.command("payment-types")
def list_payment_types() -> None:
    """List bank reconciliation payment types."""
    make_request("GET", state["base_url"], "/bank/reconciliation/paymentType", state["token"],
                 params={"fields": "*", "count": 100, "from": 0})
