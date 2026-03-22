"""Shared HTTP helper for Tripletex CLI commands."""

from __future__ import annotations

import json
import sys
from typing import Any

import requests


def make_request(
    method: str,
    base_url: str,
    path: str,
    token: str,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    silent: bool = False,
) -> dict[str, Any]:
    """Make an authenticated Tripletex API request and return parsed JSON.

    Prints the result as JSON to stdout. On HTTP errors, prints the error
    response as JSON to stdout (not stderr) so the agent always sees it.
    """
    url = f"{base_url}{path}"
    auth = ("0", token)

    resp = requests.request(
        method=method,
        url=url,
        auth=auth,
        params=params,
        json=json_body,
        timeout=25,
    )

    if resp.status_code == 204:
        result = {"deleted": True}
        if not silent:
            print(json.dumps(result))
        return result

    try:
        data = resp.json()
    except Exception:
        data = {"status": resp.status_code, "message": resp.text}

    if resp.status_code >= 400:
        if not silent:
            print(json.dumps(data, ensure_ascii=False))
        return data

    if not silent:
        print(json.dumps(data, ensure_ascii=False))
    return data


def make_list_request(
    method: str,
    base_url: str,
    path: str,
    token: str,
    json_body: list[dict[str, Any]],
) -> dict[str, Any]:
    """Make a bulk /list request with a JSON array body."""
    return make_request(method, base_url, path, token, json_body=json_body)
