"""Additional materials: books / handouts whose text goes into the agent context."""

from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import select

from brainfeeder import config
from brainfeeder.db.models import Material
from brainfeeder.db.session import session_scope
from brainfeeder.services import ServiceError

MIME_BY_SUFFIX = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}


@dataclass(frozen=True)
class MaterialInfo:
    id: int
    filename: str
    mime: str
    char_count: int
    preview: str


def _info(m: Material) -> MaterialInfo:
    return MaterialInfo(m.id, m.filename, m.mime, m.char_count, m.text_content[:600])


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def extract_text(path: str | Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in MIME_BY_SUFFIX:
        raise ServiceError("unsupported_type", suffix)
    if suffix == ".pdf":
        try:
            reader = PdfReader(str(path))
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
        except Exception as exc:  # noqa: BLE001 - pypdf raises many types on broken files
            raise ServiceError("unreadable_file", str(exc)) from exc
        text = "\n\n".join(p for p in pages if p)
    else:
        text = _read_text_file(path)
    text = text.replace("\x00", "")  # Postgres TEXT cannot hold NUL bytes
    if not text.strip():
        raise ServiceError("empty_text")
    return text


def _user_dir(user_id: int) -> Path:
    path = config.data_dir() / "materials" / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def add_material(user_id: int, path: str | Path) -> MaterialInfo:
    path = Path(path)
    text = extract_text(path)
    stored = _user_dir(user_id) / f"{uuid.uuid4().hex}{path.suffix.lower()}"
    shutil.copy2(path, stored)
    try:
        with session_scope() as s:
            m = Material(
                user_id=user_id,
                filename=path.name[:255],
                mime=MIME_BY_SUFFIX[path.suffix.lower()],
                text_content=text,
                char_count=len(text),
                file_path=str(stored),
            )
            s.add(m)
            s.flush()
            return _info(m)
    except Exception:
        stored.unlink(missing_ok=True)
        raise


def list_materials(user_id: int) -> list[MaterialInfo]:
    with session_scope() as s:
        rows = s.scalars(
            select(Material).where(Material.user_id == user_id).order_by(Material.created_at.desc())
        )
        return [_info(r) for r in rows]


def get_text(user_id: int, material_id: int) -> str:
    with session_scope() as s:
        m = s.get(Material, material_id)
        if m is None or m.user_id != user_id:
            raise ServiceError("not_found")
        return m.text_content


def delete_material(user_id: int, material_id: int) -> None:
    with session_scope() as s:
        m = s.get(Material, material_id)
        if m is None or m.user_id != user_id:
            return
        file_path = Path(m.file_path)
        s.delete(m)
    file_path.unlink(missing_ok=True)
