"""Render rows as a Markdown table that is safe to paste into tickets and wikis."""

import re

_WS = re.compile(r"\s+")


def clean_cell(value: object) -> str:
    """Flatten whitespace and neutralise markup; empty becomes one space.

    Cell text comes from untrusted files. Backslash and pipe are escaped, images (`![`), raw HTML
    (`<`, `>`) and Redmine macros (`{{`) are defused; plain links and URLs stay clickable.
    """
    text = _WS.sub(" ", str(value).replace("\t", " ")).strip()
    text = text.replace("\\", "\\\\").replace("|", "\\|")
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    text = text.replace("![", "\\![").replace("{{", "{&#123;")
    return text or " "


def to_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["|" + "".join(f"{clean_cell(h)} |" for h in headers), "|" + "--|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join(clean_cell(c) for c in row) + " |")
    return "\n".join(lines) + "\n"
