"""`bf:` blocks in agent answers: fenced code blocks the app turns into widgets.

    ```bf:quiz
    {"title": "Newton's laws", "questions": [...]}
    ```

An answer is split into segments: Markdown text, parsed blocks, a "pending" block (still being
streamed) and invalid blocks (shown as code with a retry button). JSON is read tolerantly:
weak and local models often leave trailing commas or stop before the closing brackets.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

# Known block types. "json": the body is a JSON object; "text": the body is raw text (a file).
# Widgets come with their stages: sim / sim-task (2), sim-file / sim-edit (3), quiz / grade (6), cards (6), plan (7).
TYPES: dict[str, str] = {
    "sim": "json",
    "sim-task": "json",
    "sim-file": "text",
    "sim-edit": "text",
    "quiz": "json",
    "grade": "json",
    "cards": "json",
    "plan": "json",
}

# Opening fence: ```bf:<type> [attributes], e.g. ```bf:sim-file path="index.html"
_OPEN = re.compile(
    r"^[ \t]{0,3}(?P<fence>`{3,}|~{3,})[ \t]*bf:(?P<type>[A-Za-z0-9-]+)(?P<attrs>[^\n`]*)$", re.M
)
_ATTR = re.compile(r'([A-Za-z_][\w-]*)\s*=\s*"([^"]*)"')
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


@dataclass(frozen=True)
class Segment:
    kind: str                     # "text" | "block" | "pending" | "invalid"
    text: str = ""                # Markdown for text; the raw body for blocks
    type: str = ""                # block type (without "bf:")
    data: dict = field(default_factory=dict)    # parsed JSON object ({"text": body} for text blocks)
    attrs: dict = field(default_factory=dict)   # attributes from the fence line
    error: str = ""               # why an invalid block could not be read
    repaired: bool = False        # JSON had to be fixed (trailing commas, missing brackets)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind, "text": self.text, "type": self.type, "data": self.data,
            "attrs": self.attrs, "error": self.error, "repaired": self.repaired,
        }


def has_blocks(text: str) -> bool:
    return "bf:" in text and _OPEN.search(text) is not None


def split(text: str, streaming: bool = False) -> list[Segment]:
    """Segments of an answer. While streaming, an unclosed block becomes a "pending" segment;
    in a finished answer it is parsed as far as possible (a model may stop before the fence)."""
    segments: list[Segment] = []
    pos = 0
    while (m := _OPEN.search(text, pos)) is not None:
        _add_text(segments, text[pos:m.start()])
        fence = m.group("fence")
        body_start = m.end() + 1 if m.end() < len(text) else m.end()
        end = _closing(fence).search(text, body_start)
        btype, attrs = m.group("type").lower(), dict(_ATTR.findall(m.group("attrs")))
        if end is None:
            body = text[body_start:]
            if streaming:
                segments.append(Segment("pending", body, btype, attrs=attrs))
            else:
                segments.append(_block(btype, body, attrs, truncated=True))
            pos = len(text)
            break
        segments.append(_block(btype, text[body_start:end.start()], attrs))
        pos = end.end() + 1
    _add_text(segments, text[pos:])
    return segments


def replace(text: str, types: tuple[str, ...], note: Callable[[str, dict], str]) -> str:
    """`text` with every block of `types` replaced by note(type, attributes)."""
    out, pos = [], 0
    while (m := _OPEN.search(text, pos)) is not None:
        end = _closing(m.group("fence")).search(text, m.end())
        stop = end.end() if end else len(text)
        btype = m.group("type").lower()
        out.append(text[pos:m.start()])
        out.append(note(btype, dict(_ATTR.findall(m.group("attrs")))) if btype in types else text[m.start():stop])
        pos = stop
    return "".join(out) + text[pos:]


def _closing(fence: str) -> re.Pattern:
    return re.compile(rf"^[ \t]{{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$", re.M)


def _add_text(segments: list[Segment], chunk: str) -> None:
    if chunk.strip():
        segments.append(Segment("text", chunk.strip("\n")))


def _block(btype: str, body: str, attrs: dict, truncated: bool = False) -> Segment:
    body = body.rstrip("\n")
    kind = TYPES.get(btype)
    if kind is None:
        return Segment("invalid", body, btype, attrs=attrs, error="unknown_type")
    if kind == "text":
        if truncated:
            return Segment("invalid", body, btype, attrs=attrs, error="truncated")
        return Segment("block", body, btype, {"text": body}, attrs)
    data, repaired = loads_tolerant(body)
    if not isinstance(data, dict):
        return Segment("invalid", body, btype, attrs=attrs, error="bad_json")
    return Segment("block", body, btype, data, attrs, repaired=repaired or truncated)


def loads_tolerant(text: str) -> tuple[object | None, bool]:
    """(value, repaired): strict JSON first, then with trailing commas removed and unclosed
    strings / brackets closed. None if it still cannot be read."""
    try:
        return json.loads(text), False
    except ValueError:
        pass
    fixed = _close_open(_TRAILING_COMMA.sub(r"\1", text.strip()))
    try:
        return json.loads(_TRAILING_COMMA.sub(r"\1", fixed)), True
    except ValueError:
        return None, False


def _close_open(text: str) -> str:
    """Close an unterminated string and the brackets left open at the end of a cut-off JSON."""
    stack: list[str] = []
    in_string = escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack and stack[-1] == ch:
            stack.pop()
    tail = text
    if in_string:
        tail += '"'
    tail = tail.rstrip()
    if tail.endswith(","):
        tail = tail[:-1]
    if tail.endswith(":"):
        tail += " null"
    return tail + "".join(reversed(stack))
