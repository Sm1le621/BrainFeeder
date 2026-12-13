"""Agent settings, skills and study materials."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, UploadFile

from brainfeeder.services import ServiceError, agent, materials, skills
from brainfeeder_server.deps import CurrentUser
from brainfeeder_server.schemas import (
    AgentIn,
    AgentOut,
    MaterialOut,
    MaterialTextOut,
    SkillImportIn,
    SkillIn,
    SkillOut,
    SpeedIn,
)
from brainfeeder_server.settings import MAX_UPLOAD_BYTES

router = APIRouter()


# --- agent settings ------------------------------------------------------------------------------
@router.get("/agent", response_model=AgentOut, tags=["agent"])
def get_agent(user: CurrentUser) -> AgentOut:
    return AgentOut.of(agent.get_settings(user.id))


@router.put("/agent", response_model=AgentOut, tags=["agent"])
def save_agent(body: AgentIn, user: CurrentUser) -> AgentOut:
    return AgentOut.of(agent.save_settings(user.id, body.provider, body.model, body.rules_text))


@router.put("/agent/speed", response_model=AgentOut, tags=["agent"])
def set_speed(body: SpeedIn, user: CurrentUser) -> AgentOut:
    return AgentOut.of(agent.set_speed(user.id, body.speed))


# --- skills --------------------------------------------------------------------------------------
def _skill(s: skills.SkillInfo) -> SkillOut:
    return SkillOut(id=s.id, name=s.name, description=s.description, content=s.content)


@router.get("/skills", response_model=list[SkillOut], tags=["skills"])
def list_skills(user: CurrentUser) -> list[SkillOut]:
    return [_skill(s) for s in skills.list_skills(user.id)]


@router.post("/skills", response_model=SkillOut, status_code=201, tags=["skills"])
def create_skill(body: SkillIn, user: CurrentUser) -> SkillOut:
    return _skill(skills.create_skill(user.id, body.name, body.description, body.content))


@router.post("/skills/import", response_model=SkillOut, status_code=201, tags=["skills"])
def import_skill(body: SkillImportIn, user: CurrentUser) -> SkillOut:
    return _skill(skills.import_skill_text(user.id, body.filename, body.content, body.folder))


@router.put("/skills/{skill_id}", response_model=SkillOut, tags=["skills"])
def update_skill(skill_id: int, body: SkillIn, user: CurrentUser) -> SkillOut:
    return _skill(skills.update_skill(user.id, skill_id, body.name, body.description, body.content))


@router.delete("/skills/{skill_id}", status_code=204, tags=["skills"])
def delete_skill(skill_id: int, user: CurrentUser) -> None:
    skills.delete_skill(user.id, skill_id)


# --- materials -----------------------------------------------------------------------------------
def _material(m: materials.MaterialInfo) -> MaterialOut:
    return MaterialOut(id=m.id, filename=m.filename, mime=m.mime, char_count=m.char_count, preview=m.preview)


@router.get("/materials", response_model=list[MaterialOut], tags=["materials"])
def list_materials(user: CurrentUser) -> list[MaterialOut]:
    return [_material(m) for m in materials.list_materials(user.id)]


@router.post("/materials", response_model=MaterialOut, status_code=201, tags=["materials"])
def upload_material(file: UploadFile, user: CurrentUser) -> MaterialOut:
    """Upload a PDF/TXT/MD file; its text is extracted on the server."""
    name = Path(file.filename or "file").name[:200] or "file"
    tmp_dir = Path(tempfile.mkdtemp(prefix="bf-upload-"))
    try:
        tmp_path = tmp_dir / name
        size = 0
        with tmp_path.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise ServiceError("too_large", f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB max")
                out.write(chunk)
        return _material(materials.add_material(user.id, tmp_path))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@router.get("/materials/{material_id}/text", response_model=MaterialTextOut, tags=["materials"])
def material_text(material_id: int, user: CurrentUser) -> MaterialTextOut:
    return MaterialTextOut(id=material_id, text=materials.get_text(user.id, material_id))


@router.delete("/materials/{material_id}", status_code=204, tags=["materials"])
def delete_material(material_id: int, user: CurrentUser) -> None:
    materials.delete_material(user.id, material_id)


