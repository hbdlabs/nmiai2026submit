"""File handling for competition task attachments."""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class DecodedFile:
    filename: str
    mime_type: str
    content: bytes
    text: str | None = None


def decode_files(files: list[dict]) -> list[DecodedFile]:
    """Decode base64-encoded file attachments.

    All PDFs and images are processed by Gemini vision for structured extraction.
    Text files are decoded directly.
    """
    decoded = []
    for f in files:
        content = base64.b64decode(f["content_base64"])
        mime_type = f.get("mime_type", "application/octet-stream")
        filename = f.get("filename", "unknown")

        text = None
        if mime_type.startswith("text/"):
            text = content.decode("utf-8", errors="replace")
        elif mime_type in ("application/pdf",) or mime_type.startswith("image/"):
            logger.info(f"Extracting '{filename}' ({mime_type}) with Gemini vision")
            text = extract_with_gemini(content, mime_type)

        decoded.append(DecodedFile(
            filename=filename,
            mime_type=mime_type,
            content=content,
            text=text,
        ))
    return decoded


def extract_with_gemini(content: bytes, mime_type: str) -> str:
    """Extract text/data from a PDF or image using Gemini vision."""
    try:
        from google import genai

        client = genai.Client(vertexai=True, project="antire", location="global")
        b64 = base64.b64encode(content).decode()
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite-preview",
            contents=[{
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": b64}},
                    {"text": "Extract ALL data from this document. Include every number, date, name, amount, line item, and description. Format as structured text. Be precise with numbers and dates."},
                ],
            }],
        )
        text = response.text
        logger.info(f"Gemini extracted {len(text)} chars")
        return text
    except Exception as e:
        logger.warning(f"Gemini extraction failed: {e}")
        return ""


def build_prompt(prompt: str, decoded_files: list[DecodedFile]) -> str:
    """Build the full prompt including any extracted file text."""
    parts = [prompt]
    for f in decoded_files:
        if f.text:
            parts.append(f"\n--- Attached file: {f.filename} ---\n{f.text}")
    return "\n".join(parts)
