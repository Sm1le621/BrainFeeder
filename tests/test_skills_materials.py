from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from brainfeeder.services import ServiceError, auth, chat, materials, skills
from brainfeeder.services.prompt_builder import DEFAULT_RULES, build_system_prompt

SOCRATIC = """---
name: socratic-tutor
description: >
  Teaches by asking guiding questions
  instead of giving answers.
---

# Socratic tutor

Ask one question at a time.
"""


def test_frontmatter_parsing():
    fields, body = skills.split_frontmatter(SOCRATIC)
    assert fields["name"] == "socratic-tutor"
    assert fields["description"] == "Teaches by asking guiding questions instead of giving answers."
    assert body.startswith("# Socratic tutor")


def test_name_falls_back_to_heading_then_filename():
    assert skills.parse_skill_markdown("# My Skill\ntext", "file")[0] == "My Skill"
    assert skills.parse_skill_markdown("just text", "file")[0] == "file"


def test_import_skill_file(db, tmp_path):
    user = auth.register("eve", "e@example.com", "password123")
    folder = tmp_path / "socratic"
    folder.mkdir()
    path = folder / "SKILL.md"
    path.write_text(SOCRATIC, encoding="utf-8")
    skill = skills.import_skill_file(user.id, path)
    assert skill.name == "socratic-tutor"
    assert [s.id for s in skills.list_skills(user.id)] == [skill.id]


def _make_pdf(path: Path, text: str) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as fh:
        writer.write(fh)


def test_extract_text_formats(tmp_path):
    md = tmp_path / "notes.md"
    md.write_text("# Notes\nПривет", encoding="utf-8")
    assert "Привет" in materials.extract_text(md)

    cp = tmp_path / "old.txt"
    cp.write_bytes("Кириллица".encode("cp1251"))
    assert materials.extract_text(cp) == "Кириллица"

    pdf = tmp_path / "book.pdf"
    _make_pdf(pdf, "Hello PDF")
    assert "Hello PDF" in materials.extract_text(pdf)

    with pytest.raises(ServiceError) as err:
        materials.extract_text(tmp_path / "x.docx")
    assert err.value.code == "unsupported_type"

    empty = tmp_path / "empty.txt"
    empty.write_text("   ")
    with pytest.raises(ServiceError) as err:
        materials.extract_text(empty)
    assert err.value.code == "empty_text"


def test_material_lifecycle(db, tmp_path):
    user = auth.register("frank", "f@example.com", "password123")
    src = tmp_path / "src.txt"
    src.write_text("Theory of everything", encoding="utf-8")
    info = materials.add_material(user.id, src)
    assert info.char_count == len("Theory of everything")
    stored = list((tmp_path / "materials" / str(user.id)).iterdir())
    assert len(stored) == 1
    materials.delete_material(user.id, info.id)
    assert materials.list_materials(user.id) == []
    assert not stored[0].exists()


def test_chat_context_and_ownership(db, tmp_path):
    owner = auth.register("gina", "g@example.com", "password123")
    other = auth.register("hank", "h@example.com", "password123")
    sk = skills.create_skill(owner.id, "", "", SOCRATIC)
    src = tmp_path / "m.md"
    src.write_text("Material body", encoding="utf-8")
    mat = materials.add_material(owner.id, src)
    foreign = skills.create_skill(other.id, "x", "", "foreign skill")

    c = chat.create_chat(owner.id)
    chat.set_chat_skills(owner.id, c.id, [sk.id, foreign.id])  # foreign skill must be ignored
    chat.set_chat_materials(owner.id, c.id, [mat.id])
    chat.add_message(owner.id, c.id, "user", "Explain   recursion please")
    chat.add_message(owner.id, c.id, "assistant", "Sure")

    info = chat.get_chat(owner.id, c.id)
    assert info.title == "Explain recursion please"
    assert info.skill_ids == [sk.id]
    assert [m.role for m in chat.get_messages(owner.id, c.id)] == ["user", "assistant"]

    with pytest.raises(ServiceError):
        chat.get_messages(other.id, c.id)

    skills_ctx, mats_ctx = chat.get_context(owner.id, c.id)
    prompt = build_system_prompt("", skills_ctx, mats_ctx)
    assert prompt.startswith(DEFAULT_RULES)
    assert '<skill name="socratic-tutor">' in prompt
    assert "name: socratic-tutor" not in prompt  # frontmatter stripped
    assert '<material name="m.md">\nMaterial body\n</material>' in prompt
