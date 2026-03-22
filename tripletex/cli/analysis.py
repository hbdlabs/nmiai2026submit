"""Tripletex CLI — analysis commands for comparing periods."""

from __future__ import annotations

import json
from typing import Optional

import typer
import requests

from cli.state import state

app = typer.Typer(name="analysis", help="Analyze ledger data.", no_args_is_help=True)


@app.command("expense-changes")
def expense_changes(
    period1_from: str = typer.Option(..., help="Period 1 start YYYY-MM-DD [REQUIRED]"),
    period1_to: str = typer.Option(..., help="Period 1 end YYYY-MM-DD [REQUIRED]"),
    period2_from: str = typer.Option(..., help="Period 2 start YYYY-MM-DD [REQUIRED]"),
    period2_to: str = typer.Option(..., help="Period 2 end YYYY-MM-DD [REQUIRED]"),
    top: int = typer.Option(5, help="Number of top accounts to show"),
) -> None:
    """Compare expense accounts between two periods. Shows top accounts with largest increase."""
    auth = ("0", state["token"])
    base = state["base_url"]

    def get_postings(date_from: str, date_to: str) -> list:
        resp = requests.get(
            f"{base}/ledger/posting",
            auth=auth,
            params={"dateFrom": date_from, "dateTo": date_to, "fields": "account(id,number,name,type),amount", "count": 10000, "from": 0},
            timeout=25,
        )
        return resp.json().get("values", [])

    p1 = get_postings(period1_from, period1_to)
    p2 = get_postings(period2_from, period2_to)

    def sum_by_account(postings: list) -> dict:
        totals: dict = {}
        for p in postings:
            acct = p.get("account", {})
            num = acct.get("number", 0)
            acct_type = acct.get("type", "")
            # Expense accounts: OPERATING_EXPENSES type, or fallback to 4000-8999 range
            if acct_type == "OPERATING_EXPENSES" or (not acct_type and 4000 <= num <= 8999):
                key = num
                if key not in totals:
                    totals[key] = {"number": num, "name": acct.get("name", ""), "amount": 0}
                totals[key]["amount"] += p.get("amount", 0)
        return totals

    totals1 = sum_by_account(p1)
    totals2 = sum_by_account(p2)

    # Calculate increases
    all_accounts = set(list(totals1.keys()) + list(totals2.keys()))
    changes = []
    for acct_num in all_accounts:
        amt1 = totals1.get(acct_num, {}).get("amount", 0)
        amt2 = totals2.get(acct_num, {}).get("amount", 0)
        increase = amt2 - amt1
        name = totals2.get(acct_num, totals1.get(acct_num, {})).get("name", "")
        display_name = f"{acct_num} {name}"
        changes.append({"number": acct_num, "name": name, "displayName": display_name, "period1": amt1, "period2": amt2, "increase": increase})

    # Sort by largest increase
    changes.sort(key=lambda x: x["increase"], reverse=True)

    result = {"top_increases": changes[:top], "total_accounts_analyzed": len(changes)}
    print(json.dumps(result, indent=2, ensure_ascii=False))


@app.command("profit-loss")
def profit_loss(
    date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    date_to: str = typer.Option(..., help="To date YYYY-MM-DD [REQUIRED]"),
) -> None:
    """Calculate profit/loss from ledger postings. Returns revenue, expenses, profit, and 22% tax."""
    auth = ("0", state["token"])
    base = state["base_url"]

    resp = requests.get(
        f"{base}/ledger/posting",
        auth=auth,
        params={"dateFrom": date_from, "dateTo": date_to, "fields": "account(id,number,name,type),amount", "count": 10000, "from": 0},
        timeout=25,
    )
    postings = resp.json().get("values", [])

    revenue = 0.0
    expenses = 0.0
    for p in postings:
        acct = p.get("account", {})
        num = acct.get("number", 0)
        amount = p.get("amount", 0)
        if 3000 <= num <= 3999:
            revenue += amount  # Revenue postings are negative (credit)
        elif 4000 <= num <= 8599:
            expenses += amount  # Expense postings are positive (debit)

    abs_revenue = abs(revenue)
    profit = abs_revenue - expenses
    tax_22 = round(profit * 0.22, 2) if profit > 0 else 0

    result = {
        "revenue_sum": round(abs_revenue, 2),
        "expense_sum": round(expenses, 2),
        "profit": round(profit, 2),
        "tax_22_percent": tax_22,
        "total_postings": len(postings),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
