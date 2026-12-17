"""Shrink the tool metadata advertised to MCP clients.

Tool schemas are loaded into the calling model's context window, so every
redundant character costs tokens on every session. Source docstrings keep their
full Google-style ``Args:``/``Returns:`` sections for maintainers; this module
trims what is *advertised*:

- the description keeps only the docstring prose (parameters are already
  described per-field in ``inputSchema``);
- Pydantic's auto-generated ``title`` keys are removed;
- nullable optionals (``anyOf: [X, {"type": "null"}]`` with ``default: null``)
  collapse to ``X`` — omission from ``required`` already marks them optional.

Argument validation is unaffected: FastMCP validates calls against each tool's
Pydantic argument model, not against the advertised JSON schema.
"""

from __future__ import annotations

import inspect
import re
from typing import Any

from mcp.server.fastmcp import FastMCP

_SECTION_RE = re.compile(r"^(Args|Returns):\s*$")


def compact_description(doc: str | None) -> str | None:
    """Return the docstring prose with ``Args:``/``Returns:`` sections removed."""
    if not doc:
        return doc
    kept: list[str] = []
    in_section = False
    for line in inspect.cleandoc(doc).splitlines():
        if _SECTION_RE.match(line):
            in_section = True
            continue
        if in_section and line and not line[0].isspace():
            in_section = False
        if not in_section:
            kept.append(line)
    return "\n".join(kept).strip()


def compact_schema(node: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a JSON schema without titles and nullable ``anyOf``s."""
    out = {k: v for k, v in node.items() if not (k == "title" and isinstance(v, str))}

    branches = out.get("anyOf")
    if isinstance(branches, list):
        non_null = [b for b in branches if b != {"type": "null"}]
        if len(non_null) == 1 and len(non_null) < len(branches):
            del out["anyOf"]
            out = {**non_null[0], **out}
            if out.get("default", ...) is None:
                del out["default"]

    if isinstance(out.get("properties"), dict):
        out["properties"] = {
            name: compact_schema(prop) for name, prop in out["properties"].items()
        }
    for key in ("anyOf", "oneOf", "allOf"):
        if isinstance(out.get(key), list):
            out[key] = [compact_schema(b) for b in out[key]]
    if isinstance(out.get("items"), dict):
        out["items"] = compact_schema(out["items"])
    if isinstance(out.get("$defs"), dict):
        out["$defs"] = {k: compact_schema(v) for k, v in out["$defs"].items()}
    return out


def compact_tool_metadata(mcp: FastMCP) -> None:
    """Compact the description and input schema of every registered tool."""
    for tool in mcp._tool_manager.list_tools():
        tool.description = compact_description(tool.description) or tool.description
        tool.parameters = compact_schema(tool.parameters)
