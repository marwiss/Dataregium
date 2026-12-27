# This file was generated with the assistance of an AI coding tool.
"""An answer of the app as MCP content, within the sizes the AI programs take (ADR 0048)."""

from __future__ import annotations

import json
import re
from typing import Any

from dataregium.mcp.registry import error_result

MAX_TEXT = 150_000  # characters of JSON text in an answer, without its picture
MAX_PICTURE = 1_000_000  # base64 characters
#: The kinds of picture, and how each begins in base64.
PICTURES = {"image/png": "iVBORw0KGgo", "image/jpeg": "/9j/", "image/webp": "UklGR"}
_BASE64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")


def answer_content(ok: bool, result: Any, error: str | None) -> dict[str, Any]:
    """The app's answer as MCP has it: a picture (``image {mime_type, base64}``) as a picture, the rest as text. What
    is too large, or no picture it says it is, becomes an error that says so."""
    if not ok:
        return error_result(error or "The app gave no reason")
    content: list[dict[str, Any]] = []
    image = result.get("image") if isinstance(result, dict) else None
    if isinstance(image, dict) and "base64" in image:
        data, kind = str(image["base64"] or ""), str(image.get("mime_type") or "")
        if len(data) > MAX_PICTURE:
            return error_result(f"The picture is larger than {MAX_PICTURE} characters: ask for a smaller one.")
        if not data.startswith(PICTURES.get(kind, "\0")) or len(data) % 4 or not _BASE64.fullmatch(data):
            return error_result("The app's answer has a picture that cannot be read.")
        content.append({"type": "image", "data": data, "mimeType": kind})
        result = {**result, "image": {key: value for key, value in image.items() if key != "base64"}}
    try:
        text = json.dumps(result, ensure_ascii=False, allow_nan=False)
    except (ValueError, RecursionError):
        return error_result("The app's answer holds something JSON cannot carry.")
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")  # half an emoji, cut by the app
    if len(text) > MAX_TEXT:
        return error_result(f"The answer is longer than {MAX_TEXT} characters: ask for less.")
    return {"content": [*content, {"type": "text", "text": text}], "isError": False}
