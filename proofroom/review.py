"""Build a self-contained client proof. The returned JSON is untrusted input."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path


def _text(data: dict, key: str, *, optional: bool = False) -> str:
    value = data.get(key, "" if optional else None)
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise ValueError(f"Invalid review field {key}")
    return value


def _preview(url: str) -> str:
    prefix = "data:image/jpeg;base64,"
    if not url.startswith(prefix):
        raise ValueError("Expected an embedded JPEG preview")
    try:
        raw = base64.b64decode(url[len(prefix) :], validate=True)
    except ValueError as exc:
        raise ValueError("Invalid preview encoding") from exc
    if not raw.startswith(b"\xff\xd8\xff"):
        raise ValueError("Invalid JPEG preview")
    return url


def build_review(packet: dict) -> bytes:
    """Render previews for one revision round, without serializing other fields."""
    if not isinstance(packet, dict):
        raise ValueError("Expected a review packet")
    items = packet.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("Select at least one proof")
    proofs = []
    seen = set()
    for row in items:
        if not isinstance(row, dict):
            raise ValueError("Invalid review item")
        key = _text(row, "id")
        version = row.get("version")
        if key in seen or type(version) is not int or version < 1:
            raise ValueError("Invalid or duplicate proof")
        seen.add(key)
        proofs.append(
            {
                "id": key,
                "sku": _text(row, "sku"),
                "version": version,
                "preview": _preview(_text(row, "preview")),
            }
        )
    public = {
        "project_id": _text(packet, "project_id"),
        "round_id": _text(packet, "round_id"),
        "title": _text(packet, "title"),
        "client": _text(packet, "client", optional=True),
        "brief": _text(packet, "brief", optional=True),
        "lang": "en" if packet.get("lang") == "en" else "zh",
        "items": proofs,
    }
    payload = json.dumps(public, ensure_ascii=True, separators=(",", ":"))
    # A client name containing </script> must stay inside the JSON data block.
    payload = (
        payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    )
    page = Path(__file__).with_name("review_template.html").read_text(encoding="utf-8")
    script = page.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")
    page = page.replace("{{SCRIPT_HASH}}", digest).replace("{{LANG}}", public["lang"])
    return page.replace("{{PACKET}}", payload).encode("utf-8")
