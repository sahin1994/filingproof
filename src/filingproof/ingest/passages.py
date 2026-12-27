"""Cuts sections into labelled passages that are small enough to search and read.

LangChain splits the text. Tables stay whole when they fit. A longer table is cut between rows,
and every piece repeats the line above the table and its headings, so no figure loses its year.
"""

import re
from collections.abc import Callable, Sequence

from langchain_text_splitters import RecursiveCharacterTextSplitter

from filingproof.ingest.sections import BLANK_LINE
from filingproof.ingest.tables import heading_rows, is_table, read_table, split_by_year
from filingproof.models import NOT_READABLE, Passage, Report, Section, Table

MOST_CHARACTERS = 2000
OVERLAP = 200
MOST_TOKENS = 510  # the embedding model reads 512, and adds 2 of its own
LINE_ABOVE = 250  # characters of text kept above a table
UNIT_SEARCH = 1500  # characters above a table where its unit may be named
SHORTEST = 40

CountTokens = Callable[[str], int]
Piece = tuple[str, Table | None]


def make_passages(
    report: Report, sections: Sequence[Section], count_tokens: CountTokens
) -> list[Passage]:
    has_tables = any(is_table(b) for s in sections for b in BLANK_LINE.split(s.text))
    passages: list[Passage] = []
    for section in sections:
        name = section.name if has_tables else f"{section.name}, {NOT_READABLE}"
        label = f"{report.company}, annual report for fiscal year {report.fiscal_year}, {name}"
        limit = MOST_TOKENS - count_tokens(label)
        for text, table in _split_section(section.text, report, limit, count_tokens):
            position = len(passages) + 1
            passages.append(
                Passage(
                    id=f"{report.id}-{position:04}",
                    report_id=report.id,
                    section=name,
                    position=position,
                    label=label,
                    text=text,
                    url=report.url,
                    table=table,
                )
            )
    return passages


def _split_section(
    section: str, report: Report, limit: int, count_tokens: CountTokens
) -> list[Piece]:
    pieces: list[Piece] = []
    text: list[str] = []  # blocks of text waiting to be split
    above = ""
    for block in BLANK_LINE.split(section):
        if is_table(block):
            line_above = _last_words(text[-1]) if text else ""
            pieces += [(t, None) for t in _split_text(text, limit, count_tokens)]
            text = []
            for one_table in split_by_year(block):
                pieces += _split_table(one_table, line_above, above, report, limit, count_tokens)
        else:
            text.append(block.strip())
        above = f"{above}\n\n{block}"[-UNIT_SEARCH:]
    return pieces + [(t, None) for t in _split_text(text, limit, count_tokens)]


def _split_text(blocks: Sequence[str], limit: int, count_tokens: CountTokens) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=MOST_CHARACTERS, chunk_overlap=OVERLAP, keep_separator="end"
    )
    pieces = []
    for piece in splitter.split_text("\n\n".join(b for b in blocks if b)):
        pieces += _fit(piece, limit, count_tokens)
    return [p for p in pieces if len(p) >= SHORTEST]


def _split_table(
    block: str,
    line_above: str,
    above: str,
    report: Report,
    limit: int,
    count_tokens: CountTokens,
) -> list[Piece]:
    lines = [re.sub(r"\s{2,}", "  ", line.strip()) for line in block.split("\n") if line.strip()]
    whole = read_table("\n".join(lines), above, report)
    top = heading_rows(lines)
    head = [line for line in [line_above, *lines[:top]] if line]
    if count_tokens("\n".join(head)) > limit // 2:
        head = lines[:top] if count_tokens("\n".join(lines[:top])) <= limit // 2 else []

    groups: list[list[str]] = [[]]
    group_name = ""
    for line in lines[top:]:
        full = [*head, *groups[-1], line]
        if groups[-1] and (
            count_tokens("\n".join(full)) > limit or sum(map(len, full)) > MOST_CHARACTERS
        ):
            groups.append([group_name] if group_name else [])
        groups[-1].append(line)
        if not re.search(r"\s{2}", line):  # a line with no columns names the rows under it
            group_name = line if count_tokens(line) <= limit // 8 else ""

    pieces: list[Piece] = []
    for group in groups:
        rows = read_table("\n".join([*lines[:top], *group]), above, report).rows
        table = Table(unit=whole.unit, years=whole.years, rows=rows)
        pieces += [(t, table) for t in _fit("\n".join([*head, *group]), limit, count_tokens)]
    return pieces


def _fit(text: str, limit: int, count_tokens: CountTokens) -> list[str]:
    """Split again if the text is still too long for the embedding model."""
    if count_tokens(text) <= limit:
        return [text]
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=limit, chunk_overlap=0, length_function=count_tokens, keep_separator="end"
    )
    return splitter.split_text(text)


def _last_words(text: str) -> str:
    """The end of the text above a table, starting at a whole word."""
    text = " ".join(text.split())
    return text if len(text) <= LINE_ABOVE else text[-LINE_ABOVE:].split(" ", 1)[-1]
