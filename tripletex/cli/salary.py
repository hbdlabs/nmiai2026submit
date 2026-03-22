"""Tripletex CLI — salary/payroll commands."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="salary", help="Salary and payroll.", no_args_is_help=True)


@app.command("types")
def list_salary_types(
    number: Optional[str] = typer.Option(None, help="Filter by type number (e.g. 2000)"),
    name: Optional[str] = typer.Option(None, help="Filter by name (e.g. Bonus)"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(200, help="Max results"),
) -> None:
    """List salary types. Filter by --number or --name. Fastlønn=2000, Bonus, Overtid, etc."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if number:
        params["number"] = number
    if name:
        params["name"] = name
    make_request("GET", state["base_url"], "/salary/type", state["token"], params=params)


@app.command("create")
def create_salary_transaction(
    date: str = typer.Option(..., help="Voucher/payment date YYYY-MM-DD [REQUIRED]"),
    month: int = typer.Option(..., help="Salary month (1-12) [REQUIRED]"),
    year: int = typer.Option(..., help="Salary year [REQUIRED]"),
    payslips_json: str = typer.Option(
        ...,
        help='JSON array of payslips [REQUIRED]. Each: {"employee_id":N, "specs":[{"salary_type_id":N, "amount":N, "count":1, "rate":N}]}',
    ),
) -> None:
    """Create a salary transaction (payroll run). Each payslip has an employee and salary specifications."""
    payslips_data = json.loads(payslips_json)
    payslips = []
    for ps in payslips_data:
        specs = []
        for s in ps.get("specs", []):
            spec: dict = {
                "salaryType": {"id": s["salary_type_id"]},
                "amount": s["amount"],
                "count": s.get("count", 1),
                "rate": s.get("rate", s["amount"]),
                "month": month,
                "year": year,
            }
            specs.append(spec)
        payslip = {
            "employee": {"id": ps["employee_id"]},
            "date": date,
            "month": month,
            "year": year,
            "specifications": specs,
        }
        payslips.append(payslip)
    body = {
        "date": date,
        "month": month,
        "year": year,
        "payslips": payslips,
    }
    make_request("POST", state["base_url"], "/salary/transaction", state["token"], json_body=body)


@app.command("list")
def list_salary_transactions(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List salary transactions."""
    make_request("GET", state["base_url"], "/salary/transaction", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("delete")
def delete_salary_transaction(
    id: int = typer.Option(..., help="Salary transaction ID [REQUIRED]"),
) -> None:
    """Delete a salary transaction."""
    make_request("DELETE", state["base_url"], f"/salary/transaction/{id}", state["token"])


@app.command("payslips")
def list_payslips(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List payslips."""
    make_request("GET", state["base_url"], "/salary/payslip", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


@app.command("payslip-get")
def get_payslip(
    id: int = typer.Option(..., help="Payslip ID [REQUIRED]"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
) -> None:
    """Get a single payslip with specifications."""
    make_request("GET", state["base_url"], f"/salary/payslip/{id}", state["token"],
                 params={"fields": fields})
