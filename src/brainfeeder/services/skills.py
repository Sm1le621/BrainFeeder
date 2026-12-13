"""Skills: Markdown instructions for the agent (SKILL.md-style, optional frontmatter)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from brainfeeder.db.models import Skill
from brainfeeder.db.session import session_scope
from brainfeeder.services import ServiceError


@dataclass(frozen=True)
class SkillInfo:
    id: int
    name: str
    description: str
    content: str


def _info(skill: Skill) -> SkillInfo:
    return SkillInfo(skill.id, skill.name, skill.description, skill.content)


def split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse a simple YAML-like frontmatter block (`key: value`, plus `>`/`|` folded values).

    Returns (fields, body). Text without frontmatter returns ({}, text).
    """
    normalized = text.replace("\r\n", "\n").lstrip("﻿")
    if not normalized.startswith("---\n"):
        return {}, text
    end = normalized.find("\n---", 4)
    if end == -1:
        return {}, text
    header = normalized[4:end]
    body = normalized[end + 4 :].lstrip("\n")
    if body.startswith("-"):  # tolerate '----' style closers
        body = body.lstrip("-").lstrip("\n")

    fields: dict[str, str] = {}
    lines = header.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#") or line.startswith((" ", "\t")):
            i += 1
            continue
        key, sep, value = line.partition(":")
        if not sep:
            i += 1
            continue
        key = key.strip()
        value = value.strip()
        if value in (">", "|", ">-", "|-", ">+", "|+"):
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            joiner = " " if value.startswith(">") else "\n"
            fields[key] = joiner.join(part for part in block if part).strip()
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key] = value
        i += 1
    return fields, body


def parse_skill_markdown(text: str, fallback_name: str) -> tuple[str, str]:
    """Return (name, description) for a skill document."""
    fields, body = split_frontmatter(text)
    name = fields.get("name", "").strip()
    description = fields.get("description", "").strip()
    if not name:
        for line in body.splitlines():
            if line.startswith("# "):
                name = line[2:].strip()
                break
    return (name or fallback_name).strip()[:128], description


def list_skills(user_id: int) -> list[SkillInfo]:
    with session_scope() as s:
        rows = s.scalars(select(Skill).where(Skill.user_id == user_id).order_by(Skill.name))
        return [_info(r) for r in rows]


def create_skill(user_id: int, name: str, description: str, content: str) -> SkillInfo:
    if not content.strip():
        raise ServiceError("empty_skill")
    if not name.strip():
        name, parsed_desc = parse_skill_markdown(content, "Skill")
        description = description or parsed_desc
    with session_scope() as s:
        skill = Skill(
            user_id=user_id, name=name.strip()[:128], description=description.strip(), content=content
        )
        s.add(skill)
        s.flush()
        return _info(skill)


def import_skill_text(user_id: int, filename: str, text: str, folder: str = "") -> SkillInfo:
    """Create a skill from a Markdown file's content (used by the API server)."""
    path = Path(filename)
    if path.suffix.lower() not in (".md", ".markdown", ".txt"):
        raise ServiceError("unsupported_type", path.suffix)
    fallback = (folder or "Skill") if path.stem.upper() == "SKILL" else path.stem
    name, description = parse_skill_markdown(text.lstrip("﻿"), fallback)
    return create_skill(user_id, name, description, text.lstrip("﻿"))


def import_skill_file(user_id: int, path: str | Path) -> SkillInfo:
    path = Path(path)
    if path.suffix.lower() not in (".md", ".markdown", ".txt"):
        raise ServiceError("unsupported_type", path.suffix)
    return import_skill_text(user_id, path.name, path.read_text(encoding="utf-8-sig"), path.parent.name)


def update_skill(user_id: int, skill_id: int, name: str, description: str, content: str) -> SkillInfo:
    if not content.strip():
        raise ServiceError("empty_skill")
    with session_scope() as s:
        skill = s.get(Skill, skill_id)
        if skill is None or skill.user_id != user_id:
            raise ServiceError("not_found")
        skill.name = (name.strip() or skill.name)[:128]
        skill.description = description.strip()
        skill.content = content
        return _info(skill)


def delete_skill(user_id: int, skill_id: int) -> None:
    with session_scope() as s:
        skill = s.get(Skill, skill_id)
        if skill is not None and skill.user_id == user_id:
            s.delete(skill)
