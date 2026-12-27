"""Reads a filing into named sections of clean text."""

import logging
import re
from collections.abc import Mapping

from filingproof.models import Report, Section

# The item numbers are the same in every annual report. The SEC sets them.
ITEM_NAMES = {
    "1": "Business",
    "1a": "Risk Factors",
    "1b": "Unresolved Staff Comments",
    "1c": "Cybersecurity",
    "2": "Properties",
    "3": "Legal Proceedings",
    "4": "Mine Safety Disclosures",
    "5": "Market for Common Stock",
    "6": "Selected Financial Data",
    "7": "Management's Discussion and Analysis",
    "7a": "Market Risk",
    "8": "Financial Statements and Notes",
    "9": "Changes in Accountants",
    "9a": "Controls and Procedures",
    "9b": "Other Information",
    "9c": "Foreign Jurisdictions",
    "10": "Directors and Governance",
    "11": "Executive Compensation",
    "12": "Share Ownership",
    "13": "Related Transactions",
    "14": "Accountant Fees",
    "15": "Exhibits",
    "16": "Summary",
}
# In an exhibit the library guesses item numbers from headings. Only these two hold up.
EXHIBIT_NAMES = {"7": ITEM_NAMES["7"], "8": ITEM_NAMES["8"]}
BLANK_LINE = re.compile(r"\n\s*\n")


def read_sections(report: Report) -> list[Section]:
    """Every section of the report, then those of its exhibits."""
    from edgar.documents import ParserConfig, parse_html

    logging.getLogger("edgar").setLevel(logging.ERROR)
    sections = []
    for number, path in enumerate(report.paths):
        html = clean_html(path.read_text(errors="ignore"))
        document = parse_html(html, ParserConfig(form="10-K"))
        found = {key: section.text() for key, section in document.sections.items()}
        sections += name_sections(found, document.text(), exhibit=number > 0)
    return sections


def clean_html(html: str) -> str:
    """Remove the hidden data block, the data tags and unusual spaces. Visible text stays."""
    html = re.sub(r"(?is)<ix:header.*?</ix:header>", "", html)
    html = re.sub(r"(?is)</?(ix|xbrli|link):[^>]*>", "", html)
    html = re.sub(r"(?s)^\s*<\?xml.*?\?>", "", html)
    html = re.sub(r"(?i)\u200b|\ufeff|&#8203;|&#x200b;", "", html)
    return re.sub(r"(?i)[\xa0\u2002\u2003\u2009\u202f]|&nbsp;|&#160;|&#xa0;", " ", html)


def name_sections(
    found: Mapping[str, str], whole_text: str, exhibit: bool = False
) -> list[Section]:
    """Give sections their usual names, and keep text that no section holds as "Other".

    Sections found by item number come first. The library finds a few others by guessing from
    a heading, and those names are often wrong, so their text goes under "Other" too.
    """
    if not found:
        return [Section(name="Annual report", text=whole_text)]

    sections, seen_blocks, seen_text = [], set(), ""
    for key, text in found.items():
        item = key.partition("_item_")[2]
        name = ITEM_NAMES.get(item)
        if name and exhibit:
            name = EXHIBIT_NAMES.get(item, "Annual Report to Shareholders")
        if name:
            sections.append(Section(name=name, text=text))
            seen_blocks |= {_letters(block) for block in BLANK_LINE.split(text)}
            seen_text += _letters(text)

    other = []
    guessed = [text for key, text in found.items() if "_item_" not in key]
    for block in BLANK_LINE.split("\n\n".join([*guessed, whole_text])):
        letters = _letters(block)
        if not letters or letters in seen_blocks or letters in seen_text:
            continue
        other.append(block)
        seen_blocks.add(letters)
    if other:
        sections.append(Section(name="Other", text="\n\n".join(other)))
    return sections


def _letters(text: str) -> str:
    """Text without spaces and punctuation, to compare blocks that are laid out differently."""
    return re.sub(r"\W+", "", text)
