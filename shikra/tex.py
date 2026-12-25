"""Reading and writing the little LaTeX a CV uses."""
from __future__ import annotations

import re
import unicodedata

SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
SIGNS = {"–": "--", "—": "---", "’": "'", "‘": "`", "“": "``", "”": "''", "…": r"\ldots{}", "→": r"$\rightarrow$", "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$", "·": r"$\cdot$", "•": r"\textbullet{}",
         "₹": "Rs. ", "\u00a0": "~", "°": r"\textdegree{}", "µ": r"$\mu$", "μ": r"$\mu$", "³": r"\textsuperscript{3}", "²": r"\textsuperscript{2}", "−": "-"}  # fmt: skip


def escape(text: str) -> str:
    """Any text as LaTeX that prints it. Nothing in it can act as a command, whoever wrote it."""
    out = []
    for char in unicodedata.normalize("NFC", text or ""):
        if char in SPECIAL:
            out.append(SPECIAL[char])
        elif char in SIGNS:
            out.append(SIGNS[char])
        elif ord(char) < 0x250 and (char.isprintable() or char == " "):
            out.append(char)
        elif char in "\n\t":
            out.append(" ")
    return re.sub(r" {2,}", " ", "".join(out)).strip()


def bold(text: str) -> str:
    """Escaped text in which **words between two stars** are bold."""
    parts = re.split(r"\*\*(.+?)\*\*", text or "")
    joined = "".join(rf"\textbf{{{escape(p)}}}" if i % 2 else _keep_ends(p) for i, p in enumerate(parts))
    return joined.strip()


def unbold(text: str) -> str:
    """The same words without the ** marks, for a form's plain text box."""
    return text.replace("**", "")


def _keep_ends(text: str) -> str:
    body = escape(text)
    return (" " if text[:1] == " " and body else "") + body + (" " if text[-1:] == " " and body else "") if body else (" " if text.strip(" ") == "" and text else "")


def group(text: str, at: int) -> tuple[str, int]:
    """What stands between the brace at `at` and its partner, and the place after it."""
    if text[at : at + 1] != "{":
        raise ValueError(f"no brace at {at}")
    depth, i = 0, at
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "%":  # a comment runs to the end of its line
            end = text.find("\n", i)
            i = len(text) if end < 0 else end + 1
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if not depth:
                return text[at + 1 : i], i + 1
        i += 1
    raise ValueError("a brace is never closed")


def args(text: str, at: int, count: int) -> tuple[list[str], int]:
    out = []
    for _ in range(count):
        while at < len(text) and (text[at].isspace() or text[at] == "%"):
            at = (text.find("\n", at) + 1 or len(text)) if text[at] == "%" else at + 1
        value, at = group(text, at)
        out.append(value)
    return out, at


def commands(text: str, name: str, count: int) -> list[tuple[int, list[str], int]]:
    """Every use of \\name{..}{..}: where it starts, its arguments, where it ends. Uses in comments do not count."""
    out = []
    for match in re.finditer(rf"\\{name}(?![A-Za-z])", text):
        line = text[text.rfind("\n", 0, match.start()) + 1 : match.start()]
        if re.search(r"(?<!\\)%", line):
            continue
        try:
            values, end = args(text, match.end(), count)
        except ValueError:
            continue
        out.append((match.start(), values, end))
    return out


def plain(tex: str) -> str:
    """LaTeX as the words a reader sees."""
    text = re.sub(r"(?<!\\)%.*", "", tex or "")
    text = re.sub(r"\\(?:begin|end)\{[^{}]*\}(?:\[[^\]]*\])?", "\n", text)  # the lengths in their options are nobody's facts
    text = re.sub(r"\\href\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", text)
    text = re.sub(r"\\\\(?:\[[^\]]*\])?", "\n", text)
    text = re.sub(r"\\(?:color|vspace|hspace|fontsize|selectfont|input|includegraphics)\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})*", "", text)
    text = re.sub(r"\\textbackslash\{\}", "\x00", text)
    text = re.sub(r"\\ldots(?:\{\})?", "…", text)
    text = re.sub(r"\$\\(rightarrow|times|geq|leq|cdot|mu)\$", lambda m: {"rightarrow": "→", "times": "×", "geq": "≥", "leq": "≤", "cdot": "·", "mu": "µ"}[m.group(1)], text)
    text = re.sub(r"\\,", " ", text)
    text = re.sub(r"\\(?:quad|qquad|;|:)(?![A-Za-z])", " ", text)
    text = re.sub(r"\\([&%$#_{}])", "\x01\\1", text)
    for _ in range(4):
        text = re.sub(r"\\[A-Za-z]+\*?\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\[A-Za-z]+\*?", "", text)
    text = re.sub(r"(?<!\x01)[{}]", "", text).replace("\x01", "").replace("\x00", "\\")
    text = text.replace("---", "—").replace("--", "–").replace("``", "“").replace("''", "”").replace("~", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r" *\n *", "\n", text)).strip()


def marked(tex: str) -> str:
    """LaTeX as text in which bold words stand between two stars, the way bullets are edited in the panel."""
    out, at = [], 0
    for start, values, end in commands(tex, "textbf", 1):
        if start < at:
            continue
        out += [tex[at:start], "\x02" + values[0] + "\x02"]
        at = end
    out.append(tex[at:])
    return plain("".join(out)).replace("\x02", "**")
