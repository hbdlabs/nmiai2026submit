"""Tripletex CLI — top-level app with global auth options."""

from __future__ import annotations

from typing import Optional

import typer

from cli.state import state

app = typer.Typer(
    name="tripletex",
    help="CLI for Tripletex API operations. Use --base-url and --token for auth.",
    no_args_is_help=True,
)


@app.callback()
def main(
    base_url: str = typer.Option(
        ...,
        envvar="TRIPLETEX_BASE_URL",
        help="Tripletex API base URL (e.g. https://host/v2)",
    ),
    token: str = typer.Option(
        ...,
        envvar="TRIPLETEX_SESSION_TOKEN",
        help="Session token for authentication",
    ),
) -> None:
    """Tripletex CLI — authenticate with --base-url and --token."""
    state["base_url"] = base_url
    state["token"] = token


# Register all subcommand groups — imports are safe now since
# submodules import state from cli.state, not from cli.main
from cli.employee import app as employee_app
from cli.customer import app as customer_app
from cli.contact import app as contact_app
from cli.product import app as product_app
from cli.order import app as order_app
from cli.invoice import app as invoice_app
from cli.project import app as project_app
from cli.department import app as department_app
from cli.company import app as company_app
from cli.travel_expense import app as travel_expense_app
from cli.ledger import app as ledger_app
from cli.bank import app as bank_app
from cli.timesheet import app as timesheet_app
from cli.supplier import app as supplier_app
from cli.vision import app as vision_app
from cli.apidocs import app as apidocs_app
from cli.salary import app as salary_app
from cli.division import app as division_app
from cli.supplier_invoice import app as supplier_invoice_app
from cli.analysis import app as analysis_app
from cli.asset import app as asset_app

app.add_typer(employee_app, name="employee")
app.add_typer(customer_app, name="customer")
app.add_typer(contact_app, name="contact")
app.add_typer(product_app, name="product")
app.add_typer(order_app, name="order")
app.add_typer(invoice_app, name="invoice")
app.add_typer(project_app, name="project")
app.add_typer(department_app, name="department")
app.add_typer(company_app, name="company")
app.add_typer(travel_expense_app, name="travelexpense")
app.add_typer(ledger_app, name="ledger")
app.add_typer(bank_app, name="bank")
app.add_typer(vision_app, name="vision")
app.add_typer(timesheet_app, name="timesheet")
app.add_typer(supplier_app, name="supplier")
app.add_typer(apidocs_app, name="apidocs")
app.add_typer(salary_app, name="salary")
app.add_typer(division_app, name="division")
app.add_typer(supplier_invoice_app, name="supplier-invoice")
app.add_typer(analysis_app, name="analysis")
app.add_typer(asset_app, name="asset")


if __name__ == "__main__":
    app()
