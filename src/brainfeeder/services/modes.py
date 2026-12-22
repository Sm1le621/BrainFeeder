"""Built-in agent modes: Markdown instructions shipped with the app (config.MODES_DIR/*.md).

A chat stores only the mode id (the file name); the client adds the mode text to the system prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from brainfeeder import config
from brainfeeder.services.skills import split_frontmatter

# Order in the mode picker
ORDER = ["socratic", "examiner", "simple", "conversation", "researcher", "builder"]


@dataclass(frozen=True)
class Mode:
    id: str
    name: str         # English name from the frontmatter (the UI shows a translated one)
    description: str
    body: str         # instructions without the frontmatter


@cache
def all_modes() -> tuple[Mode, ...]:
    found = {}
    for path in config.MODES_DIR.glob("*.md"):
        fields, body = split_frontmatter(path.read_text(encoding="utf-8"))
        found[path.stem] = Mode(path.stem, fields.get("name", path.stem), fields.get("description", ""), body.strip())
    ordered = [found.pop(i) for i in ORDER if i in found]
    return tuple(ordered + sorted(found.values(), key=lambda m: m.id))


def get_mode(mode_id: str | None) -> Mode | None:
    """The mode with this id, or None (no mode, or a mode this app version doesn't have)."""
    return next((m for m in all_modes() if m.id == mode_id), None) if mode_id else None
