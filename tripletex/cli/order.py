"""Tripletex CLI — order and orderline commands."""

from __future__ import annotations

import json
from typing import Optional

import typer

from cli.http import make_list_request, make_request
from cli.state import state

app = typer.Typer(name="order", help="Manage orders and orderlines.", no_args_is_help=True)
orderline_app = typer.Typer(name="orderline", help="Manage orderlines.", no_args_is_help=True)
app.add_typer(orderline_app, name="orderline")


@app.command("list")
def list_orders(
    order_date_from: str = typer.Option(..., help="From date YYYY-MM-DD [REQUIRED]"),
    order_date_to: str = typer.Option(..., help="To date YYYY-MM-DD [REQUIRED]"),
    customer_id: Optional[int] = typer.Option(None, help="Filter by customer ID"),
    is_closed: Optional[bool] = typer.Option(None, help="Filter by closed status"),
    fields: str = typer.Option("*", help="Comma-separated fields"),
    count: int = typer.Option(100, help="Max results"),
) -> None:
    """List orders. Requires date range."""
    params: dict = {
        "orderDateFrom": order_date_from,
        "orderDateTo": order_date_to,
        "fields": fields,
        "count": count,
        "from": 0,
    }
    if customer_id:
        params["customerId"] = customer_id
    if is_closed is not None:
        params["isClosed"] = is_closed
    make_request("GET", state["base_url"], "/order", state["token"], params=params)


@app.command("create")
def create_order(
    customer_id: int = typer.Option(..., help="Customer ID [REQUIRED]"),
    order_date: str = typer.Option(..., help="Order date YYYY-MM-DD [REQUIRED]"),
    delivery_date: str = typer.Option(..., help="Delivery date YYYY-MM-DD [REQUIRED]"),
    reference: Optional[str] = typer.Option(None, help="Reference text (our reference)"),
    invoice_comment: Optional[str] = typer.Option(None, help="Comment on invoice"),
    project_id: Optional[int] = typer.Option(None, help="Project ID to link"),
    department_id: Optional[int] = typer.Option(None, help="Department ID"),
    delivery_comment: Optional[str] = typer.Option(None, help="Delivery comment"),
    currency_id: Optional[int] = typer.Option(None, help="Currency ID for foreign currency orders (look up EUR etc.)"),
) -> None:
    """Create an order for a customer. Use --currency-id for foreign currency invoices (EUR, USD, etc.)."""
    body: dict = {
        "customer": {"id": customer_id},
        "orderDate": order_date,
        "deliveryDate": delivery_date,
    }
    if reference:
        body["reference"] = reference
    if invoice_comment:
        body["invoiceComment"] = invoice_comment
    if project_id:
        body["project"] = {"id": project_id}
    if department_id:
        body["department"] = {"id": department_id}
    if delivery_comment:
        body["deliveryComment"] = delivery_comment
    if currency_id:
        body["currency"] = {"id": currency_id}
    make_request("POST", state["base_url"], "/order", state["token"], json_body=body)


@app.command("update")
def update_order(
    id: int = typer.Option(..., help="Order ID [REQUIRED]"),
    version: int = typer.Option(..., help="Current version [REQUIRED]"),
    customer_id: int = typer.Option(..., help="Customer ID [REQUIRED]"),
    order_date: str = typer.Option(..., help="Order date [REQUIRED]"),
    delivery_date: str = typer.Option(..., help="Delivery date [REQUIRED]"),
    reference: Optional[str] = typer.Option(None, help="Reference text"),
    invoice_comment: Optional[str] = typer.Option(None, help="Comment on invoice"),
) -> None:
    """Update an order. Must re-send customer, orderDate, deliveryDate."""
    body: dict = {
        "id": id,
        "version": version,
        "customer": {"id": customer_id},
        "orderDate": order_date,
        "deliveryDate": delivery_date,
    }
    if reference:
        body["reference"] = reference
    if invoice_comment:
        body["invoiceComment"] = invoice_comment
    make_request("PUT", state["base_url"], f"/order/{id}", state["token"], json_body=body)


@app.command("delete")
def delete_order(
    id: int = typer.Option(..., help="Order ID [REQUIRED]"),
) -> None:
    """Delete an order."""
    make_request("DELETE", state["base_url"], f"/order/{id}", state["token"])


@orderline_app.command("create")
def create_orderline(
    order_id: int = typer.Option(..., help="Order ID [REQUIRED]"),
    product_id: Optional[int] = typer.Option(None, help="Product ID (or use description)"),
    description: Optional[str] = typer.Option(None, help="Description (or use product-id)"),
    count: Optional[float] = typer.Option(None, help="Quantity"),
    unit_price: Optional[float] = typer.Option(None, help="Unit price excl. VAT"),
    vat_type_id: Optional[int] = typer.Option(None, help="VAT type ID"),
    discount: Optional[float] = typer.Option(None, help="Discount percentage"),
) -> None:
    """Create an orderline. Requires order-id and either product-id or description."""
    if not (product_id or description):
        import json
        print(json.dumps({"error": "At least one of --product-id or --description is required"}))
        raise typer.Exit(1)
    body: dict = {"order": {"id": order_id}}
    if product_id:
        body["product"] = {"id": product_id}
    if description:
        body["description"] = description
    if count is not None:
        body["count"] = count
    if unit_price is not None:
        body["unitPriceExcludingVatCurrency"] = unit_price
    if vat_type_id is not None:
        body["vatType"] = {"id": vat_type_id}
    if discount is not None:
        body["discount"] = discount
    make_request("POST", state["base_url"], "/order/orderline", state["token"], json_body=body)


@orderline_app.command("create-batch")
def create_orderlines_batch(
    json_data: str = typer.Option(..., "--json", help='JSON array of orderline objects. Each needs: order.id and product.id or description'),
) -> None:
    """Create multiple orderlines in one API call. Efficient for orders with many line items."""
    orderlines = json.loads(json_data)
    make_list_request("POST", state["base_url"], "/order/orderline/list", state["token"], json_body=orderlines)


@orderline_app.command("update")
def update_orderline(
    id: int = typer.Option(..., help="Orderline ID [REQUIRED]"),
    order_id: int = typer.Option(..., help="Order ID [REQUIRED]"),
    product_id: Optional[int] = typer.Option(None, help="Product ID"),
    description: Optional[str] = typer.Option(None, help="Description"),
    count: Optional[float] = typer.Option(None, help="Quantity"),
    unit_price: Optional[float] = typer.Option(None, help="Unit price excl. VAT"),
) -> None:
    """Update an orderline."""
    body: dict = {"id": id, "order": {"id": order_id}}
    if product_id:
        body["product"] = {"id": product_id}
    if description:
        body["description"] = description
    if count is not None:
        body["count"] = count
    if unit_price is not None:
        body["unitPriceExcludingVatCurrency"] = unit_price
    make_request("PUT", state["base_url"], f"/order/orderline/{id}", state["token"], json_body=body)


@orderline_app.command("delete")
def delete_orderline(
    id: int = typer.Option(..., help="Orderline ID [REQUIRED]"),
) -> None:
    """Delete an orderline."""
    make_request("DELETE", state["base_url"], f"/order/orderline/{id}", state["token"])
