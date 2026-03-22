"""Tripletex CLI — product commands."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_list_request, make_request
from cli.state import state

app = typer.Typer(name="product", help="Manage products.", no_args_is_help=True)


@app.command("list")
def list_products(
    name: Optional[str] = typer.Option(None, help="Filter by name (partial match)"),
    product_number: Optional[str] = typer.Option(None, help="Filter by product number"),
    is_inactive: Optional[bool] = typer.Option(None, help="Filter by inactive status"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List products. No required params."""
    params: dict = {"fields": fields, "count": count, "from": 0}
    if name:
        params["name"] = name
    if product_number:
        params["productNumber"] = product_number
    if is_inactive is not None:
        params["isInactive"] = is_inactive
    make_request("GET", state["base_url"], "/product", state["token"], params=params)


@app.command("create")
def create_product(
    name: str = typer.Option(..., help="Product name [REQUIRED]"),
    number: Optional[str] = typer.Option(None, help="Product number (must be unique)"),
    description: Optional[str] = typer.Option(None, help="Description"),
    price_excluding_vat: Optional[float] = typer.Option(None, help="Price excl. VAT"),
    price_including_vat: Optional[float] = typer.Option(None, help="Price incl. VAT (overrides excl. if both set)"),
    vat_type_id: Optional[int] = typer.Option(None, help="VAT type ID (0=none, 6=outside VAT law)"),
    cost_excluding_vat: Optional[float] = typer.Option(None, help="Cost/purchase price excl. VAT"),
    is_stock_item: Optional[bool] = typer.Option(None, help="Is a stock item"),

) -> None:
    """Create a product. Only name is required. Duplicate number is rejected."""
    body: dict = {"name": name}
    if number:
        body["number"] = number
    if description:
        body["description"] = description
    if price_excluding_vat is not None:
        body["priceExcludingVatCurrency"] = price_excluding_vat
    if price_including_vat is not None:
        body["priceIncludingVatCurrency"] = price_including_vat
    if vat_type_id is not None:
        body["vatType"] = {"id": vat_type_id}
    if cost_excluding_vat is not None:
        body["costExcludingVatCurrency"] = cost_excluding_vat
    if is_stock_item is not None:
        body["isStockItem"] = is_stock_item
    make_request("POST", state["base_url"], "/product", state["token"], json_body=body)


@app.command("create-batch")
def create_products_batch(
    json_data: str = typer.Option(..., "--json", help='JSON array of product objects. Each needs: name'),
) -> None:
    """Create multiple products in one API call."""
    products = json.loads(json_data)
    make_list_request("POST", state["base_url"], "/product/list", state["token"], json_body=products)


@app.command("update")
def update_product(
    id: int = typer.Option(..., help="Product ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    name: str = typer.Option(..., help="Product name [REQUIRED — PUT is full replace]"),
    number: Optional[str] = typer.Option(None, help="Product number"),
    description: Optional[str] = typer.Option(None, help="Description"),
    price_excluding_vat: Optional[float] = typer.Option(None, help="Price excl. VAT"),
    price_including_vat: Optional[float] = typer.Option(None, help="Price incl. VAT"),
    vat_type_id: Optional[int] = typer.Option(None, help="VAT type ID"),
) -> None:
    """Update a product. PUT is full replacement — omitted fields get zeroed."""
    body: dict = {"id": id, "version": version, "name": name}
    if number:
        body["number"] = number
    if description:
        body["description"] = description
    if price_excluding_vat is not None:
        body["priceExcludingVatCurrency"] = price_excluding_vat
    if price_including_vat is not None:
        body["priceIncludingVatCurrency"] = price_including_vat
    if vat_type_id is not None:
        body["vatType"] = {"id": vat_type_id}
    make_request("PUT", state["base_url"], f"/product/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_product(
    id: int = typer.Option(..., help="Product ID [REQUIRED]"),
) -> None:
    """Delete a product. Products used in orderlines cannot be deleted."""
    make_request("DELETE", state["base_url"], f"/product/{id}", state["token"])
