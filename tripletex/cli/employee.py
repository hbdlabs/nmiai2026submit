"""Tripletex CLI — employee commands."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_list_request, make_request
from cli.state import state

app = typer.Typer(name="employee", help="Manage employees.", no_args_is_help=True)
employment_app = typer.Typer(name="employment", help="Manage employments.", no_args_is_help=True)
app.add_typer(employment_app, name="employment")


@app.command("list")
def list_employees(
    first_name: Optional[str] = typer.Option(None, help="Filter by first name"),
    last_name: Optional[str] = typer.Option(None, help="Filter by last name"),
    email: Optional[str] = typer.Option(None, help="Filter by email"),
    fields: str = typer.Option("*", help="Comma-separated fields to return"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List employees."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if first_name:
        params["firstName"] = first_name
    if last_name:
        params["lastName"] = last_name
    if email:
        params["email"] = email
    make_request("GET", state["base_url"], "/employee", state["token"], params=params)


@app.command("create")
def create_employee(
    first_name: str = typer.Option(..., help="First name [REQUIRED]"),
    last_name: str = typer.Option(..., help="Last name [REQUIRED]"),
    user_type: str = typer.Option(..., help="STANDARD, EXTENDED, or NO_ACCESS [REQUIRED]"),
    department_id: int = typer.Option(..., help="Department ID [REQUIRED]"),
    email: Optional[str] = typer.Option(None, help="Email (required for STANDARD/EXTENDED)"),
    phone_mobile: Optional[str] = typer.Option(None, help="Mobile phone number"),
    phone_home: Optional[str] = typer.Option(None, help="Home phone number"),
    date_of_birth: Optional[str] = typer.Option(None, help="Date of birth YYYY-MM-DD"),
    employee_number: Optional[str] = typer.Option(None, help="Employee number/code"),
    national_identity_number: Optional[str] = typer.Option(None, help="National identity number (fodselsnummer)"),
    bank_account_number: Optional[str] = typer.Option(None, help="Bank account number for salary"),
    is_contact: Optional[bool] = typer.Option(None, help="Is external contact"),
    address_line1: Optional[str] = typer.Option(None, help="Street address"),
    postal_code: Optional[str] = typer.Option(None, help="Postal/zip code"),
    city: Optional[str] = typer.Option(None, help="City"),
    phone_work: Optional[str] = typer.Option(None, help="Work phone number"),
    comments: Optional[str] = typer.Option(None, help="Comments"),
) -> None:
    """Create a new employee. userType: STANDARD (needs email), EXTENDED (needs email), NO_ACCESS (no login)."""
    body: dict = {
        "firstName": first_name,
        "lastName": last_name,
        "userType": user_type,
        "department": {"id": department_id},
    }
    if email:
        body["email"] = email
    if phone_mobile:
        body["phoneNumberMobile"] = phone_mobile
    if phone_home:
        body["phoneNumberHome"] = phone_home
    if phone_work:
        body["phoneNumberWork"] = phone_work
    if date_of_birth:
        body["dateOfBirth"] = date_of_birth
    if employee_number:
        body["employeeNumber"] = employee_number
    if national_identity_number:
        body["nationalIdentityNumber"] = national_identity_number
    if bank_account_number:
        body["bankAccountNumber"] = bank_account_number
    if is_contact is not None:
        body["isContact"] = is_contact
    if comments:
        body["comments"] = comments
    if address_line1 or postal_code or city:
        address = {}
        if address_line1:
            address["addressLine1"] = address_line1
        if postal_code:
            address["postalCode"] = postal_code
        if city:
            address["city"] = city
        body["address"] = address
    make_request("POST", state["base_url"], "/employee", state["token"], json_body=body)


@app.command("create-batch")
def create_employees_batch(
    json_data: str = typer.Option(..., "--json", help='JSON array of employee objects'),
) -> None:
    """Create multiple employees in one API call."""
    make_list_request("POST", state["base_url"], "/employee/list", state["token"], json_body=json.loads(json_data))


@app.command("update")
def update_employee(
    id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    first_name: str = typer.Option(..., help="First name [REQUIRED]"),
    last_name: str = typer.Option(..., help="Last name [REQUIRED]"),
    date_of_birth: str = typer.Option(..., help="Date of birth YYYY-MM-DD [REQUIRED on update]"),
    department_id: int = typer.Option(..., help="Department ID [REQUIRED]"),
    phone_mobile: Optional[str] = typer.Option(None, help="Mobile phone number"),
    phone_work: Optional[str] = typer.Option(None, help="Work phone number"),
    phone_home: Optional[str] = typer.Option(None, help="Home phone number"),
    employee_number: Optional[str] = typer.Option(None, help="Employee number"),
    comments: Optional[str] = typer.Option(None, help="Comments"),

) -> None:
    """Update an employee. Note: email is IMMUTABLE. dateOfBirth is REQUIRED on update."""
    body: dict = {
        "id": id, "version": version, "firstName": first_name, "lastName": last_name,
        "dateOfBirth": date_of_birth, "department": {"id": department_id},
    }
    if phone_mobile is not None:
        body["phoneNumberMobile"] = phone_mobile
    if phone_work is not None:
        body["phoneNumberWork"] = phone_work
    if phone_home is not None:
        body["phoneNumberHome"] = phone_home
    if employee_number is not None:
        body["employeeNumber"] = employee_number
    if comments is not None:
        body["comments"] = comments
    make_request("PUT", state["base_url"], f"/employee/{id}", state["token"], json_body=body)


@app.command("standard-time")
def create_standard_time(
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    from_date: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    hours_per_day: float = typer.Option(..., help="Standard hours per day [REQUIRED]"),
) -> None:
    """Set standard working hours per day for an employee."""
    body = {"employee": {"id": employee_id}, "fromDate": from_date, "hoursPerDay": hours_per_day}
    make_request("POST", state["base_url"], "/employee/standardTime", state["token"], json_body=body)


@app.command("hourly-rate")
def create_hourly_rate(
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    date: str = typer.Option(..., help="Effective date YYYY-MM-DD [REQUIRED]"),
    rate: Optional[float] = typer.Option(None, help="Hourly rate"),
    budget_rate: Optional[float] = typer.Option(None, help="Budget hourly rate"),
    hour_cost_rate: Optional[float] = typer.Option(None, help="Hour cost rate"),
) -> None:
    """Set hourly cost and rate for an employee."""
    body: dict = {"employee": {"id": employee_id}, "date": date}
    if rate is not None:
        body["rate"] = rate
    if budget_rate is not None:
        body["budgetRate"] = budget_rate
    if hour_cost_rate is not None:
        body["hourCostRate"] = hour_cost_rate
    make_request("POST", state["base_url"], "/employee/hourlyCostAndRate", state["token"], json_body=body)


@employment_app.command("occupation-codes")
def list_occupation_codes(
    code: Optional[str] = typer.Option(None, help="Filter by 4-digit STYRK code (e.g. 1211)"),
    name: Optional[str] = typer.Option(None, help="Filter by name (contains)"),
    count: int = typer.Option(1000, help="Max results"),
) -> None:
    """List occupation/STYRK codes. Use --code for 4-digit STYRK code — returns first matching code."""
    import json as _json
    import requests as _requests
    params: dict = {"fields": "id,code,nameNO", "count": count, "from": 0}
    if code:
        params["code"] = code
    if name:
        params["nameNO"] = name
    resp = _requests.get(
        f"{state['base_url']}/employee/employment/occupationCode",
        auth=("0", state["token"]),
        params=params,
        timeout=15,
    )
    data = resp.json()
    # If filtering by 4-digit code, find the first code that starts with those 4 digits
    if code and len(code) == 4:
        values = data.get("values", [])
        matched = [v for v in values if v.get("code", "").startswith(code)]
        if matched:
            data = {"fullResultSize": len(matched), "from": 0, "count": len(matched), "values": matched[:5]}
        else:
            # No prefix match — return first result as fallback
            data = {"fullResultSize": data.get("fullResultSize", 0), "from": 0, "count": min(5, len(values)), "values": values[:5],
                    "note": f"No codes starting with {code} found. Showing closest matches."}
    print(_json.dumps(data, indent=2, ensure_ascii=False))


@employment_app.command("list")
def list_employments(
    employee_id: Optional[int] = typer.Option(None, help="Filter by employee ID"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List employments."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if employee_id:
        params["employeeId"] = employee_id
    make_request("GET", state["base_url"], "/employee/employment", state["token"], params=params)


@employment_app.command("create")
def create_employment(
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    start_date: str = typer.Option(..., help="Start date YYYY-MM-DD [REQUIRED]"),
    division_id: Optional[int] = typer.Option(None, help="Division ID (required for salary transactions)"),
    end_date: Optional[str] = typer.Option(None, help="End date YYYY-MM-DD"),
    employment_end_reason: Optional[str] = typer.Option(None, help="End reason enum"),
    tax_deduction_code: Optional[str] = typer.Option(None, help="Tax deduction code: lopiNo7, workersPension_no, etc."),
    employment_id_str: Optional[str] = typer.Option(None, "--employment-id-str", help="External employment ID string"),
) -> None:
    """Create an employment for an employee. Set --division-id for salary/payroll tasks."""
    body: dict = {"employee": {"id": employee_id}, "startDate": start_date}
    if division_id:
        body["division"] = {"id": division_id}
    if end_date:
        body["endDate"] = end_date
    if employment_end_reason:
        body["employmentEndReason"] = employment_end_reason
    if tax_deduction_code:
        body["taxDeductionCode"] = tax_deduction_code
    if employment_id_str:
        body["employmentId"] = employment_id_str
    make_request("POST", state["base_url"], "/employee/employment", state["token"], json_body=body)


@employment_app.command("update")
def update_employment(
    id: int = typer.Option(..., help="Employment ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    start_date: str = typer.Option(..., help="Start date YYYY-MM-DD [REQUIRED]"),
    end_date: Optional[str] = typer.Option(None, help="End date YYYY-MM-DD"),
    employment_end_reason: Optional[str] = typer.Option(None, help="End reason enum"),
) -> None:
    """Update an employment."""
    body: dict = {"id": id, "version": version, "employee": {"id": employee_id}, "startDate": start_date}
    if end_date:
        body["endDate"] = end_date
    if employment_end_reason:
        body["employmentEndReason"] = employment_end_reason
    make_request("PUT", state["base_url"], f"/employee/employment/{id}", state["token"], json_body=body)


@employment_app.command("details-create")
def create_employment_details(
    employment_id: int = typer.Option(..., help="Employment ID [REQUIRED]"),
    date: str = typer.Option(..., help="Effective date YYYY-MM-DD [REQUIRED]"),
    employment_type: str = typer.Option("ORDINARY", help="ORDINARY, MARITIME, FREELANCE"),
    employment_form: str = typer.Option("PERMANENT", help="PERMANENT, TEMPORARY, etc."),
    remuneration_type: str = typer.Option("MONTHLY_WAGE", help="MONTHLY_WAGE, HOURLY_WAGE, etc."),
    working_hours_scheme: str = typer.Option("NOT_SHIFT", help="NOT_SHIFT, ROUND_THE_CLOCK, etc."),
    annual_salary: Optional[float] = typer.Option(None, help="Annual salary (monthlySalary auto-calculated)"),
    hourly_wage: Optional[float] = typer.Option(None, help="Hourly wage (for HOURLY_WAGE type)"),
    percent_of_full_time_equivalent: Optional[float] = typer.Option(None, help="Percentage of full-time"),
    occupation_code_id: Optional[int] = typer.Option(None, help="Occupation/STYRK code ID"),
    shift_duration_hours: Optional[float] = typer.Option(None, help="Shift duration in hours"),
) -> None:
    """Create employment details. Defaults: ORDINARY, PERMANENT, MONTHLY_WAGE, NOT_SHIFT."""
    body: dict = {
        "employment": {"id": employment_id},
        "date": date,
        "employmentType": employment_type,
        "employmentForm": employment_form,
        "remunerationType": remuneration_type,
        "workingHoursScheme": working_hours_scheme,
    }
    if annual_salary is not None:
        body["annualSalary"] = annual_salary
    if hourly_wage is not None:
        body["hourlyWage"] = hourly_wage
    if percent_of_full_time_equivalent is not None:
        body["percentageOfFullTimeEquivalent"] = percent_of_full_time_equivalent
    if occupation_code_id is not None:
        body["occupationCode"] = {"id": occupation_code_id}
    if shift_duration_hours is not None:
        body["shiftDurationHours"] = shift_duration_hours
    make_request("POST", state["base_url"], "/employee/employment/details", state["token"], json_body=body)
