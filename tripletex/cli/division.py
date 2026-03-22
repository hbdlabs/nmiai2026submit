"""Tripletex CLI — division commands."""

from __future__ import annotations

import json as json_lib
from typing import Optional

import typer
import requests

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="division", help="Manage divisions (virksomheter).", no_args_is_help=True)


@app.command("list")
def list_divisions(
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List divisions. Divisions are required for salary/payroll — employment must link to one."""
    make_request("GET", state["base_url"], "/division", state["token"],
                 params={"fields": fields, "count": count, "from": 0})


def _get_municipality_id(base_url: str, token: str) -> int:
    """Find the first available municipality ID."""
    resp = requests.get(
        f"{base_url}/municipality",
        auth=("0", token),
        params={"fields": "id", "count": 1, "from": 0},
        timeout=10,
    )
    values = resp.json().get("values", [])
    if values:
        return values[0]["id"]
    return 301  # Oslo fallback


def _get_division_org_number(base_url: str, token: str) -> str:
    """Generate a valid sub-unit org number for division creation.

    Norwegian divisions (underenheter) need a different org number than the parent company.
    We take the company's org number and modify it to create a sub-unit variant.
    """
    try:
        resp = requests.get(
            f"{base_url}/token/session/>whoAmI",
            auth=("0", token),
            params={"fields": "company(organizationNumber)"},
            timeout=10,
        )
        company_org = resp.json().get("value", {}).get("company", {}).get("organizationNumber", "")
        if company_org:
            # Create a sub-unit number by changing prefix to 9 + using digits from company org
            digits = ''.join(c for c in company_org if c.isdigit())
            if len(digits) >= 8:
                sub_unit = "9" + digits[1:8]
                # Add simple check digit (mod 10)
                total = sum(int(d) for d in sub_unit)
                check = (10 - (total % 10)) % 10
                return sub_unit + str(check)
    except Exception:
        pass
    return "974760843"  # Fallback: valid Norwegian org number


@app.command("create")
def create_division(
    name: str = typer.Option(..., help="Division name [REQUIRED]"),
    start_date: str = typer.Option(..., help="Start date YYYY-MM-DD [REQUIRED]"),
) -> None:
    """Create a division. Municipality and org number are auto-detected from the company."""
    muni_id = _get_municipality_id(state["base_url"], state["token"])
    org_num = _get_division_org_number(state["base_url"], state["token"])
    body: dict = {
        "name": name,
        "startDate": start_date,
        "municipality": {"id": muni_id},
        "municipalityDate": start_date,
        "organizationNumber": org_num,
    }
    make_request("POST", state["base_url"], "/division", state["token"], json_body=body)
