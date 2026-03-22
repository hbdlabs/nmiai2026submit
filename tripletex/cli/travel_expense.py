"""Tripletex CLI — travel expense commands.

CRITICAL: Travel expenses have two types:
- type:0 (reiseregning) — created WITH travelDetails. Supports mileage, per diem, accommodation.
- type:1 (ansattutlegg) — created WITHOUT travelDetails. Only supports costs.
The type field is read-only and determined by presence of travelDetails on creation.
"""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="travelexpense", help="Manage travel expenses.", no_args_is_help=True)
cost_app = typer.Typer(name="cost", help="Manage travel expense costs.", no_args_is_help=True)
mileage_app = typer.Typer(name="mileage", help="Manage mileage allowances (type:0 only).", no_args_is_help=True)
perdiem_app = typer.Typer(name="perdiem", help="Manage per diem compensations (type:0 only).", no_args_is_help=True)
accommodation_app = typer.Typer(name="accommodation", help="Manage accommodation allowances (type:0 only).", no_args_is_help=True)
app.add_typer(cost_app, name="cost")
app.add_typer(mileage_app, name="mileage")
app.add_typer(perdiem_app, name="perdiem")
app.add_typer(accommodation_app, name="accommodation")


@app.command("list")
def list_travel_expenses(
    employee_id: Optional[int] = typer.Option(None, help="Filter by employee ID"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List travel expenses."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if employee_id:
        params["employeeId"] = employee_id
    make_request("GET", state["base_url"], "/travelExpense", state["token"], params=params)


@app.command("create")
def create_travel_expense(
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    title: str = typer.Option(..., help="Title [REQUIRED]"),
    date: str = typer.Option(..., help="Date YYYY-MM-DD [REQUIRED]"),
    departure_date: Optional[str] = typer.Option(None, help="Departure date (set to make type:0 reiseregning)"),
    return_date: Optional[str] = typer.Option(None, help="Return date"),
    departure_from: Optional[str] = typer.Option(None, help="Departure location"),
    destination: Optional[str] = typer.Option(None, help="Destination"),
    is_day_trip: bool = typer.Option(False, help="Is a day trip"),
    is_foreign_travel: bool = typer.Option(False, help="Is foreign travel"),
    project_id: Optional[int] = typer.Option(None, help="Project ID"),
    department_id: Optional[int] = typer.Option(None, help="Department ID"),
) -> None:
    """Create a travel expense. Include departure-date to make it type:0 (reiseregning) which supports mileage/per-diem/accommodation. Without it, creates type:1 (ansattutlegg) which only supports costs."""
    body: dict = {
        "employee": {"id": employee_id},
        "title": title,
        "date": date,
    }
    if departure_date:
        body["travelDetails"] = {
            "departureDate": departure_date,
            "returnDate": return_date or departure_date,
            "departureFrom": departure_from or "",
            "destination": destination or "",
            "purpose": title,
            "isDayTrip": is_day_trip,
            "isForeignTravel": is_foreign_travel,
        }
    if project_id:
        body["project"] = {"id": project_id}
    if department_id:
        body["department"] = {"id": department_id}
    make_request("POST", state["base_url"], "/travelExpense", state["token"], json_body=body)


@app.command("update")
def update_travel_expense(
    id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    title: str = typer.Option(..., help="Title [REQUIRED]"),
    date: str = typer.Option(..., help="Date [REQUIRED]"),
) -> None:
    """Update a travel expense. Version changes when sub-resources are added."""
    body: dict = {
        "id": id, "version": version,
        "employee": {"id": employee_id}, "title": title, "date": date,
    }
    make_request("PUT", state["base_url"], f"/travelExpense/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_travel_expense(
    id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
) -> None:
    """Delete a travel expense."""
    make_request("DELETE", state["base_url"], f"/travelExpense/{id}", state["token"])


@cost_app.command("list")
def list_costs(
    travel_expense_id: Optional[int] = typer.Option(None, help="Filter by travel expense ID"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List travel expense costs."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if travel_expense_id:
        params["travelExpenseId"] = travel_expense_id
    make_request("GET", state["base_url"], "/travelExpense/cost", state["token"], params=params)


@cost_app.command("create")
def create_cost(
    travel_expense_id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
    cost_category_id: int = typer.Option(..., help="Cost category ID [REQUIRED]"),
    payment_type_id: int = typer.Option(..., help="Payment type ID [REQUIRED]"),
    amount_currency_inc_vat: float = typer.Option(..., help="Amount including VAT [REQUIRED]"),
    date: Optional[str] = typer.Option(None, help="Cost date YYYY-MM-DD"),
) -> None:
    """Add a cost to a travel expense. Works with both type:0 and type:1."""
    body: dict = {
        "travelExpense": {"id": travel_expense_id},
        "costCategory": {"id": cost_category_id},
        "paymentType": {"id": payment_type_id},
        "amountCurrencyIncVat": amount_currency_inc_vat,
    }
    if date:
        body["date"] = date
    make_request("POST", state["base_url"], "/travelExpense/cost", state["token"], json_body=body)


@cost_app.command("categories")
def list_cost_categories() -> None:
    """List available cost categories."""
    make_request("GET", state["base_url"], "/travelExpense/costCategory", state["token"],
                 params={"fields": "*", "count": 100, "from": 0})


@cost_app.command("payment-types")
def list_payment_types() -> None:
    """List available payment types."""
    make_request("GET", state["base_url"], "/travelExpense/paymentType", state["token"],
                 params={"fields": "*", "count": 100, "from": 0})


@cost_app.command("update")
def update_cost(
    id: int = typer.Option(..., help="Cost ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    travel_expense_id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
    cost_category_id: int = typer.Option(..., help="Cost category ID [REQUIRED]"),
    payment_type_id: int = typer.Option(..., help="Payment type ID [REQUIRED]"),
    amount_currency_inc_vat: float = typer.Option(..., help="Amount including VAT [REQUIRED]"),
) -> None:
    """Update a travel expense cost."""
    body: dict = {
        "id": id, "version": version,
        "travelExpense": {"id": travel_expense_id},
        "costCategory": {"id": cost_category_id},
        "paymentType": {"id": payment_type_id},
        "amountCurrencyIncVat": amount_currency_inc_vat,
    }
    make_request("PUT", state["base_url"], f"/travelExpense/cost/{id}", state["token"], json_body=body)


@cost_app.command("delete")
def delete_cost(
    id: int = typer.Option(..., help="Cost ID [REQUIRED]"),
) -> None:
    """Delete a travel expense cost."""
    make_request("DELETE", state["base_url"], f"/travelExpense/cost/{id}", state["token"])


@mileage_app.command("create")
def create_mileage(
    travel_expense_id: int = typer.Option(..., help="Travel expense ID (must be type:0) [REQUIRED]"),
    date: str = typer.Option(..., help="Date YYYY-MM-DD [REQUIRED]"),
    departure_location: str = typer.Option(..., help="Departure location [REQUIRED]"),
    destination: str = typer.Option(..., help="Destination [REQUIRED]"),
    km: float = typer.Option(..., help="Kilometers [REQUIRED]"),
) -> None:
    """Add mileage allowance. ONLY works with type:0 (reiseregning)."""
    body: dict = {
        "travelExpense": {"id": travel_expense_id},
        "date": date,
        "departureLocation": departure_location,
        "destination": destination,
        "km": km,
    }
    make_request("POST", state["base_url"], "/travelExpense/mileageAllowance", state["token"], json_body=body)


@mileage_app.command("delete")
def delete_mileage(
    id: int = typer.Option(..., help="Mileage allowance ID [REQUIRED]"),
) -> None:
    """Delete a mileage allowance."""
    make_request("DELETE", state["base_url"], f"/travelExpense/mileageAllowance/{id}", state["token"])


@perdiem_app.command("create")
def create_perdiem(
    travel_expense_id: int = typer.Option(..., help="Travel expense ID (must be type:0) [REQUIRED]"),
    location: str = typer.Option(..., help="Location [REQUIRED]"),
    count_value: Optional[int] = typer.Option(None, "--count", help="Number of days"),
    rate: Optional[float] = typer.Option(None, help="Daily rate in NOK"),
    overnight_accommodation: Optional[str] = typer.Option(None, help="HOTEL, NONE, or other accommodation type"),
) -> None:
    """Add per diem compensation. ONLY works with type:0 (reiseregning)."""
    import requests as _requests

    body: dict = {
        "travelExpense": {"id": travel_expense_id},
        "location": location,
        "overnightAccommodation": overnight_accommodation or "HOTEL",
    }
    if count_value is not None:
        body["count"] = count_value
    if rate is not None:
        body["rate"] = rate
    make_request("POST", state["base_url"], "/travelExpense/perDiemCompensation", state["token"], json_body=body)


@perdiem_app.command("delete")
def delete_perdiem(
    id: int = typer.Option(..., help="Per diem ID [REQUIRED]"),
) -> None:
    """Delete a per diem compensation."""
    make_request("DELETE", state["base_url"], f"/travelExpense/perDiemCompensation/{id}", state["token"])


@accommodation_app.command("create")
def create_accommodation(
    travel_expense_id: int = typer.Option(..., help="Travel expense ID (must be type:0) [REQUIRED]"),
    location: str = typer.Option(..., help="Location [REQUIRED]"),
    count_value: Optional[int] = typer.Option(None, "--count", help="Number of nights"),
) -> None:
    """Add accommodation allowance. ONLY works with type:0 (reiseregning)."""
    body: dict = {
        "travelExpense": {"id": travel_expense_id},
        "location": location,
    }
    if count_value is not None:
        body["count"] = count_value
    make_request("POST", state["base_url"], "/travelExpense/accommodationAllowance", state["token"], json_body=body)


@accommodation_app.command("delete")
def delete_accommodation(
    id: int = typer.Option(..., help="Accommodation allowance ID [REQUIRED]"),
) -> None:
    """Delete an accommodation allowance."""
    make_request("DELETE", state["base_url"], f"/travelExpense/accommodationAllowance/{id}", state["token"])


@app.command("deliver")
def deliver_travel_expense(
    id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
) -> None:
    """Submit/deliver a travel expense for approval."""
    make_request("PUT", state["base_url"], f"/travelExpense/:deliver", state["token"], params={"id": id})


@app.command("approve")
def approve_travel_expense(
    id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
) -> None:
    """Approve a travel expense."""
    make_request("PUT", state["base_url"], f"/travelExpense/:approve", state["token"], params={"id": id})


@app.command("create-vouchers")
def create_vouchers(
    id: int = typer.Option(..., help="Travel expense ID [REQUIRED]"),
    date: str = typer.Option(..., help="Voucher date YYYY-MM-DD [REQUIRED]"),
) -> None:
    """Create ledger vouchers from a travel expense. Posts the expense to the ledger."""
    make_request("PUT", state["base_url"], f"/travelExpense/:createVouchers", state["token"],
                 params={"id": id, "date": date})
