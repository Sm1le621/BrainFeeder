"""Formulas and diagrams in the Markdown of an answer.

    $E = mc^2$, \\(x\\)                 inline formulas
    $$\\int f(x)\\,dx$$, \\[ ... \\]      display formulas; a separate picture if alone on their lines
    ```mermaid ... ```                 diagrams

Code (fenced or in backticks) and money ("$5 and $10") are left alone.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

_FENCE = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*(?P<info>[^\n`]*)$", re.M)
_ENVIRONMENTS = "equation|align|alignat|gather|multline|eqnarray"
_TOKEN = re.compile(
    r"(?P<esc>\\\\(?![(\[])|\\\$)"                                 # an escaped backslash or dollar
    r"|(?P<tick>`+)(?!`).*?(?<!`)(?P=tick)(?!`)"                   # `code`
    r"|\$\$(?P<dollars>.+?)\$\$"
    r"|\\\[(?P<bracket>.+?)\\\]"
    rf"|(?P<env>\\begin\{{(?P<name>(?:{_ENVIRONMENTS})\*?)\}}.+?\\end\{{(?P=name)\}})"
    r"|\\\((?P<paren>.+?)\\\)"
    r"|(?<![\w$])\$(?P<dollar>(?![\s$])(?:\\.|[^$\\\n]|\n(?!\s*\n))+?(?<!\s))\$(?![\w$])",
    re.S,
)
_WORDS = re.compile(r"[^\W\d_]{2,}[ \t]+[^\W\d_]{2,}")            # prose between two dollar signs, not TeX
_PRICE = re.compile(r"\d[\d.,]*[,;]?[ \t]+[^\W\d_]{2,}[^\\=^_+]*")   # "10, or 7" of "$10, or 7$"
_TEXT_MACRO = re.compile(r"\\[A-Za-z]+(?:\s*\{[^{}]*\})?")
MAX_SOURCE = 20_000


@dataclass(frozen=True)
class Part:
    kind: str     # "text" | "display" | "mermaid"
    text: str     # Markdown, TeX or Mermaid source


def _formula(m: re.Match) -> tuple[str, bool] | None:
    """(TeX, display) of a token, or None if it is not a formula."""
    for name in ("dollars", "bracket", "env"):
        if m[name] is not None:
            return (m[name].strip(), True) if m[name].strip() else None
    tex = m["paren"] if m["paren"] is not None else m["dollar"]
    if tex is None or (m["dollar"] is not None and (_WORDS.search(_TEXT_MACRO.sub(" ", tex)) or _PRICE.fullmatch(tex))):
        return None
    return tex.strip(), False


def _code_blocks(text: str) -> list[tuple[int, int, str, str]]:
    """(start, end, info, body) of the fenced blocks; an unclosed one runs to the end with info "?"."""
    found, pos = [], 0
    while (m := _FENCE.search(text, pos)) is not None:
        close = re.compile(rf"^[ \t]*{re.escape(m['fence'][0])}{{{len(m['fence'])},}}[ \t]*$", re.M).search(text, m.end())
        if close is None:
            found.append((m.start(), len(text), "?", ""))
            break
        found.append((m.start(), close.end(), m["info"].strip().lower(), text[m.end() + 1:close.start()]))
        pos = close.end()
    return found


def split(text: str) -> list[Part]:
    """Markdown pieces, display formulas that stand on their own lines, and diagrams, in order."""
    if "$" not in text and "\\" not in text and "mermaid" not in text:
        return [Part("text", text)] if text.strip() else []
    parts: list[Part] = []
    pending = ""

    def flush() -> None:
        nonlocal pending
        if pending.strip():
            parts.append(Part("text", _dedent_start(pending.strip("\n")) if parts else pending.strip("\n")))
        pending = ""

    pos = 0
    for start, end, info, body in [*_code_blocks(text), (len(text), len(text), "", "")]:
        prose = text[pos:start]
        at = 0
        for m in _TOKEN.finditer(prose):
            formula = _formula(m)
            if formula is None or not formula[1] or not _alone(prose, m):
                continue
            pending += prose[at:m.start()]
            flush()
            parts.append(Part("display", formula[0]))
            at = m.end()
            if (tail := re.match(r"[ \t]*[.,;:]?[ \t]*(?=\n|$)", prose[at:])) is not None:
                at += tail.end()
        pending += prose[at:]
        if info.split(" ")[0] == "mermaid" and body.strip():
            flush()
            parts.append(Part("mermaid", body.strip("\n")))
        else:
            pending += text[start:end]
        pos = end
    flush()
    return parts


def _alone(text: str, m: re.Match) -> bool:
    before = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
    stop = text.find("\n", m.end())
    after = text[m.end():stop if stop >= 0 else len(text)]
    return not before.strip() and after.strip() in ("", ".", ",", ";", ":")


def _dedent_start(text: str) -> str:
    """After a formula inside a list item its indented continuation would become a code block."""
    first, sep, rest = text.partition("\n\n")
    if re.match(r"[ \t]*(?:[-*+]|\d+[.)])[ \t]", first):
        return text
    return "\n".join(line.lstrip() for line in first.split("\n")) + sep + rest


def replace_formulas(text: str, picture: Callable[[str, bool, int], str | None]) -> str:
    """Markdown with every formula replaced by picture(tex, display, line number); None keeps the source."""
    if "$" not in text and "\\" not in text:
        return text
    out, pos = [], 0

    def swap(m: re.Match) -> str:
        formula = _formula(m)
        new = picture(*formula, text.count("\n", 0, pos + m.start())) if formula and len(formula[0]) <= MAX_SOURCE else None
        return m[0] if new is None else new

    for start, end, *_ in [*_code_blocks(text), (len(text), len(text))]:
        out += [_TOKEN.sub(swap, text[pos:start]), text[start:end]]
        pos = end
    return "".join(out)


_SPEECH = (
    (re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"),                # pictures and links: their text
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),
    (re.compile(r"<https?://[^>]*>|https?://\S+"), " "),
    (re.compile(r"<[^<>\n]+>"), " "),
    (re.compile(r"^[ \t]*\|?[ \t]*:?-{2,}.*$", re.M), " "),        # rules and table separators
    (re.compile(r"^[ \t]*(?:#{1,6}|>|[-*+])[ \t]+", re.M), ""),
    (re.compile(r"[ \t]*\|[ \t]*"), ", "),
    (re.compile(r"\*\*|__|~~|(?<!\w)[*_]|[*_](?!\w)|`"), ""),
)


def speech_text(text: str) -> str:
    """What to read aloud: the words of an answer without Markdown, code, formulas and `bf:` blocks."""
    out, pos = [], 0
    for start, end, *_ in [*_code_blocks(text), (len(text), len(text))]:
        out.append(replace_formulas(text[pos:start], lambda *_: " "))
        pos = end
    result = "\n".join(out)
    for pattern, new in _SPEECH:
        result = pattern.sub(new, result)
    lines = (re.sub(r"[ \t]+([.,;:!?])", r"\1", " ".join(line.split())).strip(" ,") for line in result.split("\n"))
    return "\n".join(line for line in lines if re.search(r"\w", line))
