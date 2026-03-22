"""Tripletex CLI — search the OpenAPI spec to discover real endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import typer

app = typer.Typer(name="apidocs", help="Search the Tripletex OpenAPI spec.", no_args_is_help=True)

SPEC_FILE = Path(__file__).parent.parent / "openapi.json"


@app.command("search")
def search_endpoints(
    keyword: str = typer.Option(..., help="Search keyword e.g. 'salary', 'payment', 'reconciliation' [REQUIRED]"),
) -> None:
    """Search the OpenAPI spec for real API endpoints matching a keyword. Returns actual paths and methods."""
    spec = json.loads(SPEC_FILE.read_text())
    results = []
    kw = keyword.lower()
    for path, methods in spec.get("paths", {}).items():
        if kw in path.lower():
            ops = [m.upper() for m in methods if m in ("get", "post", "put", "delete")]
            if ops:
                results.append({"path": path, "methods": ops})
    print(json.dumps({"keyword": keyword, "results": results[:30], "total": len(results)}, indent=2))


@app.command("schema")
def show_schema(
    name: str = typer.Option(..., help="Schema name e.g. 'SalaryTransaction', 'Invoice' [REQUIRED]"),
) -> None:
    """Show the fields of a schema from the OpenAPI spec."""
    spec = json.loads(SPEC_FILE.read_text())
    # Search case-insensitive
    for schema_name, schema in spec.get("components", {}).get("schemas", {}).items():
        if schema_name.lower() == name.lower():
            props = schema.get("properties", {})
            fields = {}
            for pname, pinfo in sorted(props.items()):
                if pinfo.get("readOnly"):
                    continue
                ptype = pinfo.get("type", pinfo.get("$ref", "?").split("/")[-1])
                fields[pname] = ptype
            print(json.dumps({"schema": schema_name, "fields": fields}, indent=2))
            return
    print(json.dumps({"error": f"Schema '{name}' not found"}))
