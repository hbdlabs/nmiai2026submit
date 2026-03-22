"""Tripletex CLI — vision/document extraction using Gemini."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import typer

app = typer.Typer(name="vision", help="Extract data from PDF/image files using Gemini.", no_args_is_help=True)


@app.command("extract")
def extract_document(
    file_path: str = typer.Option(..., help="Path to PDF or image file [REQUIRED]"),
    prompt: str = typer.Option(
        "Extract all relevant accounting data from this document. Return structured JSON with fields like: amounts, dates, names, descriptions, account numbers, invoice numbers, line items. Be precise with numbers and dates.",
        help="Extraction prompt",
    ),
) -> None:
    """Extract structured data from a PDF or image using Gemini vision model."""
    from google import genai

    path = Path(file_path)
    if not path.exists():
        print(json.dumps({"error": f"File not found: {file_path}"}))
        raise typer.Exit(1)

    content = path.read_bytes()
    mime_type = _guess_mime(path.suffix)

    client = genai.Client(vertexai=True, project="antire", location="global")
    response = client.models.generate_content(
        model="gemini-3.1-flash-lite-preview",
        contents=[
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(content).decode()}},
                    {"text": prompt},
                ],
            }
        ],
    )

    print(response.text)


def _guess_mime(suffix: str) -> str:
    return {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(suffix.lower(), "application/octet-stream")
