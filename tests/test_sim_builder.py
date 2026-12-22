"""The simulation builder without Qt: blocks with files, edits, the prompt."""

import json

import pytest

from brainfeeder.services import blocks, sim_builder, simulations, user_sims
from brainfeeder.services.prompt_builder import build_system_prompt
from test_user_sims import package


def file_block(path, text):
    return f'````bf:sim-file path="{path}"\n{text}\n````'


def edit_block(path, *pairs):
    body = "\n".join(f"<<<<<<< SEARCH\n{a}\n=======\n{b}\n>>>>>>> REPLACE" for a, b in pairs)
    return f'````bf:sim-edit path="{path}"\n{body}\n````'


def apply(base, text):
    return sim_builder.apply_blocks(base, blocks.split(text))


def test_whole_files_make_a_package():
    files = package()
    answer = "Here it is.\n" + "\n".join(file_block(p, t) for p, t in files.items()) + "\nTry x = 2."
    result, problems = apply({}, answer)
    assert problems == [] and user_sims.check_files(result).id == "test-sim"
    assert apply({}, "No files here") is None


def test_new_id_starts_a_new_package_and_the_same_id_keeps_files():
    base = {**package(), "extra.js": "1"}
    other = {**package(), "manifest.json": package(id="other-sim")["manifest.json"]}
    same = "\n".join(file_block(p, t) for p, t in package().items())
    new = "\n".join(file_block(p, t) for p, t in other.items())
    assert "extra.js" in apply(base, same)[0]
    assert "extra.js" not in apply(base, new)[0]


def test_edits():
    base = {"index.html": "a = 1;\n  b = 2;  \nc = 3;\n"}
    files, problems = apply(base, edit_block("index.html", ("a = 1;", "a = 10;"), ("  b = 2;\nc = 3;", "bc = 23;")))
    assert problems == [] and files["index.html"] == "a = 10;\nbc = 23;\n"
    files, problems = apply(base, edit_block("index.html", ("= 3", "= 4")))      # a part of a line
    assert problems == [] and files["index.html"].endswith("\nc = 4;\n")
    files, problems = apply(base, edit_block("index.html", ("zzz", "y"), ("a = 1;", "a = 5;")))
    assert len(problems) == 1 and "edit 1" in problems[0] and files["index.html"].startswith("a = 5;")
    assert "2 times" in apply({"a.js": "x\nx\n"}, edit_block("a.js", ("x", "y")))[1][0]
    assert "no such file" in apply(base, edit_block("nope.js", ("x", "y")))[1][0]
    # deleting lines: an empty REPLACE
    body = '````bf:sim-edit path="index.html"\n<<<<<<< SEARCH\na = 1;\n=======\n>>>>>>> REPLACE\n````'
    assert apply(base, body)[0]["index.html"].startswith("  b = 2;")


def test_bad_paths_and_cut_off_answers_are_reported():
    files, problems = apply({}, file_block("../evil.js", "x"))
    assert files == {} and "../evil.js" in problems[0]
    files, problems = apply(package(), '````bf:sim-file path="index.html"\n<html>')
    assert files == package() and "cut off" in problems[0]


def test_old_files_are_cut_from_the_history():
    text = "Intro\n" + file_block("index.html", "SECRET ```js\n```") + "\nmiddle\n" + edit_block("a.js", ("OLD", "NEW")) \
        + '\n```bf:sim\n{"set": {"x": 1}}\n```\nend'
    out = sim_builder.strip_files(text)
    assert "SECRET" not in out and "OLD" not in out
    assert "file index.html" in out and "edits of a.js" in out and '{"set": {"x": 1}}' in out
    assert out.startswith("Intro\n") and out.endswith("end") and "middle" in out
    assert sim_builder.strip_files("plain") == "plain"


def test_reference_and_prompt():
    full, compact = sim_builder.reference(), sim_builder.reference(compact=True)
    assert "BF.loop(step, draw)" in full and "createStage(container, options)" in compact and "Example: earth-moon" in full
    assert "Example: pendulum" in compact and "earth-moon" not in compact.split("## Example")[-1]
    system = build_system_prompt("Rules.", [], [], ("B", full), "<simulation/>", sim_builder.draft_context(package()))
    assert system.index("## Example") < system.index("<draft>\n<file path=\"manifest.json\">") < system.index("<simulation/>")


@pytest.mark.parametrize("pkg", simulations.builtin(), ids=lambda p: p.id)
def test_own_copy_of_a_builtin(pkg):
    files = user_sims.read_package(pkg.folder)
    copy = sim_builder.own_copy(files)
    m = user_sims.check_files(copy)
    assert m.name["ru"].endswith("(моя версия)") and json.loads(copy["manifest.json"])["based_on"] == pkg.id
    assert sim_builder.own_copy(copy)["manifest.json"] == copy["manifest.json"]
