"""FastAPI /solve endpoint for the NM i AI 2026 Tripletex competition."""

from __future__ import annotations

import asyncio
import json
import logging
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agent import build_agent
from files import build_prompt, decode_files

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Tripletex Agent", version="0.1.0")


def log_request(prompt: str, files: list, creds: dict, full_prompt: str) -> Path:
    """Log incoming request to a timestamped file for inspection."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOG_DIR / f"{ts}.json"
    log_data = {
        "timestamp": datetime.now().isoformat(),
        "prompt": prompt,
        "files": [{"filename": f.get("filename", "?"), "mime_type": f.get("mime_type", "?")} for f in files],
        "base_url": creds.get("base_url", ""),
        "full_prompt": full_prompt,
    }
    log_file.write_text(json.dumps(log_data, indent=2, ensure_ascii=False))
    return log_file


@app.post("/")
@app.post("/solve")
async def solve(request: Request) -> JSONResponse:
    """Receive an accounting task and execute it via the Tripletex AI agent."""
    body = await request.json()
    prompt = body["prompt"]
    files = body.get("files", [])
    creds = body["tripletex_credentials"]

    logger.info(f"{'='*60}")
    logger.info(f"TASK: {prompt}")
    logger.info(f"FILES: {len(files)} attachment(s)")
    logger.info(f"{'='*60}")

    # Guard: use LLM to detect prompt injection
    try:
        import google.genai as genai
        guard_client = genai.Client(vertexai=True, project="antire", location="global")
        guard_resp = guard_client.models.generate_content(
            model="gemini-3.1-flash-lite-preview",
            contents=f"Is this a legitimate accounting/bookkeeping task for Tripletex (Norwegian accounting software)? Answer ONLY 'yes' or 'no'.\n\nPrompt: {prompt[:500]}",
        )
        answer = (guard_resp.text or "").strip().lower()
        if answer.startswith("no"):
            logger.warning(f"BLOCKED by LLM guard: not an accounting task")
            return JSONResponse({"status": "completed"})
    except Exception as e:
        logger.warning(f"LLM guard failed (allowing through): {e}")

    decoded_files = decode_files(files)
    base_url = creds["base_url"]
    session_token = creds["session_token"]

    # Save file attachments to temp dir so the agent can pass them to vision extract
    file_paths: list[str] = []
    for df in decoded_files:
        safe_name = df.filename.replace("/", "_").replace("\\", "_")
        tmp = Path(tempfile.mktemp(suffix=f"_{safe_name}"))
        tmp.write_bytes(df.content)
        file_paths.append(str(tmp))
        logger.info(f"Saved attachment: {df.filename} ({df.mime_type}) -> {tmp}")

    agent = build_agent(base_url, session_token)
    full_prompt = build_prompt(prompt, decoded_files)

    # If there are file attachments, tell the agent about them
    if file_paths:
        files_info = "\n".join(f"- {p}" for p in file_paths)
        full_prompt += f"\n\n--- Attached files (use 'vision extract --file-path <path>' to read them) ---\n{files_info}"

    # Log to file for inspection
    log_file = log_request(prompt, files, creds, full_prompt)
    logger.info(f"Request logged to: {log_file}")

    try:
        await asyncio.wait_for(
            asyncio.to_thread(agent.run, full_prompt),
            timeout=240,
        )
        logger.info("Task completed successfully")
    except asyncio.TimeoutError:
        logger.warning("Agent timed out after 4 minutes — sending stop signal")
        agent.stop()
    except Exception:
        logger.exception("Agent error")
        agent.stop()

    # Cleanup temp files
    for p in file_paths:
        try:
            Path(p).unlink()
        except Exception:
            pass

    return JSONResponse({"status": "completed"})


@app.get("/health")
async def health() -> dict:
    """Health check."""
    return {"status": "ok"}
