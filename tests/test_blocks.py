"""Parsing `bf:` blocks out of agent answers."""

from brainfeeder.services import blocks
from test_chat_bridge import bridges, qapp  # noqa: F401  (fixtures)

QUIZ = '```bf:quiz\n{"title": "Newton", "questions": [{"q": "F = ?", "a": "ma"}]}\n```'


def kinds(segments):
    return [s.kind for s in segments]


def test_plain_text_is_one_segment():
    segs = blocks.split("Hello **world**\n\n```python\nprint(1)\n```")
    assert kinds(segs) == ["text"] and "```python" in segs[0].text
    assert not blocks.has_blocks("```python\nx\n```") and blocks.has_blocks(QUIZ)


def test_text_and_block():
    segs = blocks.split(f"Let's check.\n\n{QUIZ}\n\nGood luck!")
    assert kinds(segs) == ["text", "block", "text"]
    assert segs[0].text == "Let's check." and segs[2].text == "Good luck!"
    quiz = segs[1]
    assert quiz.type == "quiz" and quiz.data["title"] == "Newton" and not quiz.repaired


def test_trailing_commas_and_cut_off_json_are_repaired():
    segs = blocks.split('```bf:plan\n{"days": [{"n": 1, "tasks": ["read",],},],}\n```')
    assert kinds(segs) == ["block"] and segs[0].data == {"days": [{"n": 1, "tasks": ["read"]}]}
    assert segs[0].repaired

    # the model stopped mid-way: no closing brackets and no closing fence
    segs = blocks.split('Here:\n```bf:quiz\n{"title": "Cut", "questions": [{"q": "unfinished')
    assert kinds(segs) == ["text", "block"]
    assert segs[1].data == {"title": "Cut", "questions": [{"q": "unfinished"}]} and segs[1].repaired


def test_unclosed_block_is_pending_while_streaming():
    segs = blocks.split('Wait\n```bf:quiz\n{"title": "Ne', streaming=True)
    assert kinds(segs) == ["text", "pending"] and segs[1].type == "quiz"


def test_unknown_type_and_broken_json_are_invalid():
    segs = blocks.split("```bf:teleport\n{}\n```\n```bf:quiz\nnot json at all\n```\n```bf:quiz\n[1, 2]\n```")
    assert kinds(segs) == ["invalid", "invalid", "invalid"]
    assert [s.error for s in segs] == ["unknown_type", "bad_json", "bad_json"]
    assert segs[1].text == "not json at all"


def test_text_block_with_attributes():
    html = "<!doctype html>\n<p>```not a fence```</p>"
    segs = blocks.split(f'```bf:sim-file path="index.html"\n{html}\n```')
    assert kinds(segs) == ["block"]
    assert segs[0].attrs == {"path": "index.html"} and segs[0].data == {"text": html}
    # a cut-off file cannot be used
    assert blocks.split('```bf:sim-file path="a.js"\nconst x =')[0].error == "truncated"


def test_longer_fences_and_tildes():
    segs = blocks.split('````bf:cards\n{"cards": ["```inner```"]}\n````\n~~~bf:grade\n{"score": 3}\n~~~')
    assert kinds(segs) == ["block", "block"]
    assert segs[0].data == {"cards": ["```inner```"]} and segs[1].data == {"score": 3}


def test_to_dict_for_qml():
    d = blocks.split(QUIZ)[0].to_dict()
    assert d["kind"] == "block" and d["type"] == "quiz" and d["data"]["title"] == "Newton"


def test_bridge_gives_qml_segments_only_for_answers_with_blocks(bridges):  # noqa: F811
    ch = bridges[4]
    assert ch.answerSegments("Plain **answer**", False) == []
    segs = ch.answerSegments(f"Try this:\n{QUIZ}", False)
    assert [s["kind"] for s in segs] == ["text", "block"] and segs[1]["data"]["title"] == "Newton"
    assert ch.answerSegments('```bf:quiz\n{"ti', True)[0]["kind"] == "pending"
