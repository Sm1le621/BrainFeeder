"""Formulas and diagrams in answers: finding them in Markdown, drawing them, reading answers aloud."""

import pytest

from brainfeeder.bridge.rich_renderer import RichImageProvider, RichRenderer
from brainfeeder.bridge.sim_checks import _wait
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.services import rich_text


def kinds(text):
    return [(p.kind, p.text) for p in rich_text.split(text)]


def found(text):
    seen = []
    rich_text.replace_formulas(text, lambda tex, display, line: seen.append(tex))
    return seen


@pytest.mark.parametrize("text, formulas", [
    ("Energy $E = mc^2$, mass \\(m\\).", ["E = mc^2", "m"]),
    ("It costs $5 and $10, or $5-$10, or 7$.", []),
    ("Он стоит $5 в месяц или 10$ за два", []),
    ("price $5/month or 10$ later", []),
    ("скорость $v_{\\text{средняя скорость}}$.", ["v_{\\text{средняя скорость}}"]),
    ("code `$x$` and ``a ` $y$`` stay", []),
    ("escaped \\$x\\$ too", []),
    ("inline $$a+b$$ in a line", ["a+b"]),
    ("$|x| < 3$ | next cell", ["|x| < 3"]),
    ("```python\ncost = '$a$'\n```\n$b$", ["b"]),
    ("$a$ and\n\n$b$", ["a", "b"]),
    ("shell $HOME/bin:$PATH", []),
])
def test_inline_formulas(text, formulas):
    assert found(text) == formulas


def test_parts():
    assert kinds("Plain **text**") == [("text", "Plain **text**")]
    assert kinds("Look:\n\n$$\nx = 1\n$$\n\nand \\[y\\]\n\\[z\\].\nEnd") == [
        ("text", "Look:"), ("display", "x = 1"), ("text", "and \\[y\\]"), ("display", "z"), ("text", "End"),
    ]
    assert kinds("\\begin{align}a&=b\\\\c&=d\\end{align}") == [("display", "\\begin{align}a&=b\\\\c&=d\\end{align}")]
    assert kinds("A\n```mermaid\ngraph TD\n A-->B\n```\nB") == [("text", "A"), ("mermaid", "graph TD\n A-->B"), ("text", "B")]
    # still being written, or code about formulas
    assert kinds("A\n```mermaid\ngraph") == [("text", "A\n```mermaid\ngraph")]
    assert kinds("A $$x = ") == [("text", "A $$x = ")]
    assert [k for k, _ in kinds("```tex\n$$\nx\n$$\n```")] == ["text"]
    # the text after a formula in a list item must not turn into a code block
    assert kinds("1. Step\n\n    $$x$$\n    where x is big\n\n2. Next")[2] == ("text", "where x is big\n\n2. Next")


def test_speech_text():
    text = ("# Закон\n\n**Сила** равна $F = ma$, см. [тут](https://a.b/c) и `код`.\n\n- раз\n- *два*\n\n"
            "| a | b |\n|---|---|\n| 1 | 2 |\n\n```python\nprint(1)\n```\n$$x$$\n```bf:quiz\n{}\n```\nsnake_case <b>ok</b>")
    assert rich_text.speech_text(text) == "Закон\nСила равна, см. тут и код.\nраз\nдва\na, b\n1, 2\nsnake_case ok"


def test_renderer(qt_app):
    sandbox = WebSandbox()
    rich = RichRenderer(sandbox)
    images = RichImageProvider(rich)
    try:
        assert rich.text("no formulas") == "no formulas" and rich._window is None     # the page starts when needed
        assert rich.text("$x_{ср}$ grows") == "$x_{ср}$ grows"                          # its source for now
        diagram = "graph TD\n A[Старт] --> B[Конец]"
        jobs = [("display", "\\frac{\\Delta s}{\\Delta t}"), ("display", "\\ce{2H2 + O2 -> 2H2O}"), ("mermaid", diagram),
                ("mermaid", "sequenceDiagram\n A->>B: hi"), ("display", "\\frac{a"), ("mermaid", "graph TD\n A[[")]
        assert all(rich.picture(*j)["state"] == "pending" for j in jobs)
        assert _wait(40, lambda: not rich._jobs)
        got = [rich.picture(*j) for j in jobs]
        assert [p["state"] for p in got] == ["ready"] * 4 + ["error"] * 2, got
        assert "brace" in got[4]["error"]
        html = rich.text("$x_{ср}$ grows")
        assert html.startswith('<img src="image://rich/') and html.endswith("/> grows")
        image = images.requestImage(got[0]["source"].removeprefix("image://rich/"), None, None)
        assert image.width() == pytest.approx(got[0]["width"] * 2, abs=2) and not image.isNull()
        inline = html.split("image://rich/")[1].split('"')[0]
        assert images.requestImage(inline, None, None).height() == 2 * int(html.split('height="')[1].split('"')[0])
        assert images.requestImage("missing", None, None).isNull()
        # another theme: new pictures, and the revision tells QML to ask again
        before = rich.revision
        rich.setLook({"text": "#FFFFFF", "font": "sans-serif", "px": 15, "scale": 1, "vars": {}})
        assert rich.revision > before and rich.picture(*jobs[0])["state"] == "pending"
        assert _wait(20, lambda: rich.picture(*jobs[0])["state"] == "ready")
        # a page that hangs is replaced
        rich.picture("display", "y")
        rich._give_up()
        assert rich.picture("display", "y")["state"] == "error" and rich._window is None
        rich.picture("display", "z")
        assert _wait(20, lambda: rich.picture("display", "z")["state"] == "ready")
    finally:
        rich.close()
        _wait(0.1)
