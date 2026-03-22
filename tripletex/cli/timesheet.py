"""Tripletex CLI — timesheet and activity commands."""

from __future__ import annotations

from typing import Optional

import typer

from cli.http import make_request
from cli.state import state

app = typer.Typer(name="timesheet", help="Timesheet entries and activities.", no_args_is_help=True)
activity_app = typer.Typer(name="activity", help="Manage activities.", no_args_is_help=True)
app.add_typer(activity_app, name="activity")


@app.command("list")
def list_entries(
    employee_id: Optional[int] = typer.Option(None, help="Filter by employee ID"),
    project_id: Optional[int] = typer.Option(None, help="Filter by project ID"),
    date_from: Optional[str] = typer.Option(None, help="From date YYYY-MM-DD"),
    date_to: Optional[str] = typer.Option(None, help="To date YYYY-MM-DD"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List timesheet entries."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if employee_id:
        params["employeeId"] = employee_id
    if project_id:
        params["projectId"] = project_id
    if date_from:
        params["dateFrom"] = date_from
    if date_to:
        params["dateTo"] = date_to
    make_request("GET", state["base_url"], "/timesheet/entry", state["token"], params=params)


@app.command("create")
def create_entry(
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    project_id: int = typer.Option(..., help="Project ID [REQUIRED]"),
    activity_id: int = typer.Option(..., help="Activity ID [REQUIRED]"),
    date: str = typer.Option(..., help="Date YYYY-MM-DD [REQUIRED]"),
    hours: float = typer.Option(..., help="Number of hours [REQUIRED]"),
    comment: Optional[str] = typer.Option(None, help="Comment"),
) -> None:
    """Register timesheet hours for an employee on a project activity."""
    body: dict = {
        "employee": {"id": employee_id},
        "project": {"id": project_id},
        "activity": {"id": activity_id},
        "date": date,
        "hours": hours,
    }
    if comment:
        body["comment"] = comment
    make_request("POST", state["base_url"], "/timesheet/entry", state["token"], json_body=body)


@app.command("update")
def update_entry(
    id: int = typer.Option(..., help="Timesheet entry ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    employee_id: int = typer.Option(..., help="Employee ID [REQUIRED]"),
    project_id: int = typer.Option(..., help="Project ID [REQUIRED]"),
    activity_id: int = typer.Option(..., help="Activity ID [REQUIRED]"),
    date: str = typer.Option(..., help="Date YYYY-MM-DD [REQUIRED]"),
    hours: float = typer.Option(..., help="Number of hours [REQUIRED]"),
    comment: Optional[str] = typer.Option(None, help="Comment"),
) -> None:
    """Update a timesheet entry."""
    body: dict = {
        "id": id, "version": version,
        "employee": {"id": employee_id}, "project": {"id": project_id},
        "activity": {"id": activity_id}, "date": date, "hours": hours,
    }
    if comment:
        body["comment"] = comment
    make_request("PUT", state["base_url"], f"/timesheet/entry/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_entry(
    id: int = typer.Option(..., help="Timesheet entry ID [REQUIRED]"),
) -> None:
    """Delete a timesheet entry."""
    make_request("DELETE", state["base_url"], f"/timesheet/entry/{id}", state["token"])


@activity_app.command("list")
def list_activities(
    name: Optional[str] = typer.Option(None, help="Filter by name"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List activities."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if name:
        params["name"] = name
    make_request("GET", state["base_url"], "/activity", state["token"], params=params)


@activity_app.command("create")
def create_activity(
    name: str = typer.Option(..., help="Activity name [REQUIRED]"),
    activity_type: str = typer.Option("PROJECT_GENERAL_ACTIVITY", help="GENERAL_ACTIVITY, PROJECT_GENERAL_ACTIVITY (use for projects), PROJECT_SPECIFIC_ACTIVITY (use project/projectActivity), or TASK"),
    is_chargeable: bool = typer.Option(True, help="Is chargeable to customer"),
    rate: Optional[float] = typer.Option(None, help="Hourly rate"),
) -> None:
    """Create an activity. Use PROJECT_GENERAL_ACTIVITY for project-linked activities. GENERAL_ACTIVITY for standalone. PROJECT_SPECIFIC_ACTIVITY must use project/projectActivity endpoint instead."""
    body: dict = {"name": name, "activityType": activity_type, "isChargeable": is_chargeable}
    if rate is not None:
        body["rate"] = rate
    make_request("POST", state["base_url"], "/activity", state["token"], json_body=body)


@activity_app.command("update")
def update_activity(
    id: int = typer.Option(..., help="Activity ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    name: str = typer.Option(..., help="Activity name [REQUIRED]"),
    activity_type: Optional[str] = typer.Option(None, help="GENERAL_ACTIVITY, PROJECT_GENERAL_ACTIVITY, PROJECT_SPECIFIC_ACTIVITY, or TASK"),
    is_chargeable: Optional[bool] = typer.Option(None, help="Is chargeable"),
    rate: Optional[float] = typer.Option(None, help="Hourly rate"),
) -> None:
    """Update an activity (e.g. set hourly rate)."""
    body: dict = {"id": id, "version": version, "name": name}
    if activity_type:
        body["activityType"] = activity_type
    if is_chargeable is not None:
        body["isChargeable"] = is_chargeable
    if rate is not None:
        body["rate"] = rate
    make_request("PUT", state["base_url"], f"/activity/{id}", state["token"], json_body=body)


@activity_app.command("project-link")
def link_activity_to_project(
    project_id: int = typer.Option(..., help="Project ID [REQUIRED]"),
    activity_id: int = typer.Option(..., help="Activity ID [REQUIRED]"),
    budget_hours: Optional[float] = typer.Option(None, help="Budget hours"),
    budget_hourly_rate: Optional[float] = typer.Option(None, help="Budget hourly rate"),
) -> None:
    """Link an activity to a project (create project activity)."""
    body: dict = {
        "project": {"id": project_id},
        "activity": {"id": activity_id},
    }
    if budget_hours is not None:
        body["budgetHours"] = budget_hours
    if budget_hourly_rate is not None:
        body["budgetHourlyRateCurrency"] = budget_hourly_rate
    make_request("POST", state["base_url"], "/project/projectActivity", state["token"], json_body=body)
