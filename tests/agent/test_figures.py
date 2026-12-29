from datetime import date

import pytest

from filingproof.agent.figures import read_figures, show
from filingproof.checks import check
from filingproof.config import Settings
from filingproof.ingest.tables import read_table
from filingproof.models import Answer, Draft, Scope
from tests.fakes import passage
from tests.tables import APPLE_2024, APPLE_SEGMENTS, APPLE_WITH_CHANGE, report


def answered(sentence, quote, text, table=None, year=None, about=APPLE_2024, status="answered"):
    """An answer with its real checks, as version 1 makes it."""
    source = passage(1, text, about, table)
    scope = Scope(ticker=about.ticker, fiscal_year=about.fiscal_year, years=(year or 2024,))
    draft = Draft(sentence=sentence, passage_number=1, quote=quote)
    return Answer(
        question="",
        scope=scope,
        status=status,
        sentence=sentence,
        quote=quote,
        first_try=None,
        source=source,
        checks=tuple(check(draft, source, scope)),
        read=(),
        seconds={},
        settings=Settings(),
    )


def from_table(sentence, quote, layout=APPLE_SEGMENTS, above="(in millions):", **more):
    table = read_table(layout, above, APPLE_2024)
    return answered(sentence, quote, f"{above}\n{layout}", table, **more)


CHINA = "Net sales  $  66,952  $  72,559  $  74,200"


def test_a_table_row_gives_every_year_it_shows():
    figures = read_figures(from_table("Sales were $66,952 million.", CHINA), "sales", APPLE_2024)
    assert [(f.year, f.amount, f.shown) for f in figures] == [
        (2024, 66_952e6, "$66,952 million"),
        (2023, 72_559e6, "$72,559 million"),
        (2022, 74_200e6, "$74,200 million"),
    ]
    assert {(f.kind, f.called, f.doubt) for f in figures} == {("money", "Net sales", None)}
    assert [f.cell for f in figures] == ["$66,952", "$72,559", "$74,200"]


def test_columns_of_changes_are_not_years():
    row = "Greater China  66,952  (8)%  72,559  (2)%  74,200"
    figures = read_figures(
        from_table("Sales were $66,952 million.", row, APPLE_WITH_CHANGE), "sales", APPLE_2024
    )
    assert [(f.year, f.amount) for f in figures] == [
        (2024, 66_952e6),
        (2023, 72_559e6),
        (2022, 74_200e6),
    ]


def test_brackets_mean_below_zero_for_a_profit_but_not_for_a_payment():
    layout = "2024  2023\nNet income (loss)  $  (2,701)  $  7,189\nDividends paid  (1,831)  (1,500)"
    loss = read_figures(
        from_table(
            "The net loss was $2,701 million.", "Net income (loss)  $  (2,701)  $  7,189", layout
        ),
        "net income",
        APPLE_2024,
    )
    assert [(f.amount, f.shown) for f in loss] == [
        (-2701e6, "−$2,701 million"),
        (7189e6, "$7,189 million"),
    ]
    paid = read_figures(
        from_table(
            "It paid $1,831 million in dividends.", "Dividends paid  (1,831)  (1,500)", layout
        ),
        "dividends paid",
        APPLE_2024,
    )
    assert [f.amount for f in paid] == [1831e6, 1500e6]


def test_an_amount_per_share_keeps_its_cents():
    layout = (
        "2024  2023\nNet income  $  93,736  $  96,995\nDiluted earnings per share  $  6.08  $  6.13"
    )
    [now, before] = read_figures(
        from_table(
            "Diluted earnings were $6.08 per share.",
            "Diluted earnings per share  $  6.08  $  6.13",
            layout,
        ),
        "diluted earnings per share",
        APPLE_2024,
    )
    assert (now.kind, now.amount, now.shown, before.shown) == ("per_share", 6.08, "$6.08", "$6.13")
    assert now.doubt is None


def test_a_percentage_in_a_table():
    layout = "2024  2023\nGross margin percentage  46.2%  44.1%"
    [now, before] = read_figures(
        from_table("It was 46.2%.", "Gross margin percentage  46.2%  44.1%", layout),
        "gross margin percentage",
        APPLE_2024,
    )
    assert (now.kind, now.amount, now.shown, before.amount) == ("percent", 46.2, "46.2%", 44.1)


def test_a_table_with_no_unit_is_in_doubt():
    [now, *_] = read_figures(
        from_table("Sales were $66,952.", CHINA, above="Sales by region:"), "sales", APPLE_2024
    )
    assert now.doubt == "The table does not say which unit it uses."


def test_a_year_with_two_columns_is_left_out():
    layout = "2024  2023  2024  2023\nNet sales  $  10  $  20  $  30  $  40"
    figures = read_figures(
        from_table("Sales were $30 million.", "Net sales  $  10  $  20  $  30  $  40", layout),
        "sales",
        APPLE_2024,
    )
    assert [(f.year, f.amount) for f in figures] == [(2024, 30e6)]


TEXT = "Net income was $16.3 billion, a decrease of 3%. We had 164,000 employees."


@pytest.mark.parametrize(
    ("sentence", "measure", "amount", "shown", "kind"),
    [
        ("Net income was $16.3 billion.", "net income", 16.3e9, "$16.3 billion", "money"),
        ("Net income was $16.3 billion, down 3%.", "net income", 16.3e9, "$16.3 billion", "money"),
        ("It had 164,000 employees.", "number of employees", 164_000, "164,000", "count"),
    ],
)
def test_a_sentence_gives_one_figure(sentence, measure, amount, shown, kind):
    [figure] = read_figures(answered(sentence, TEXT, TEXT), measure, APPLE_2024)
    assert (figure.amount, figure.shown, figure.kind) == (amount, shown, kind)
    assert (figure.year, figure.called, figure.doubt) == (2024, None, None)


def test_a_sentence_with_two_amounts_is_in_doubt():
    text = "Sales were $5 million in Asia and $6 million in Europe."
    [figure] = read_figures(answered(text, text, text), "sales", APPLE_2024)
    assert figure.doubt == "The sentence holds more than one amount."


@pytest.mark.parametrize(
    ("measure", "amount"), [("net income", -2.7e9), ("provision for credit losses", 2.7e9)]
)
def test_a_loss_is_below_zero_only_when_a_profit_was_asked_for(measure, amount):
    text = "The loss was $2.7 billion."
    [figure] = read_figures(answered(text, text, text), measure, APPLE_2024)
    assert figure.amount == amount


def test_a_number_outside_the_quote_is_in_doubt():
    text = "Sales rose in China. They were $5 million."
    given = answered("Sales were $5 million.", "Sales rose in China.", text, status="nearby")
    [figure] = read_figures(given, "sales", APPLE_2024)
    assert figure.doubt == "$5 million is in the passage, but not in the quote."


def test_no_answer_or_no_figure_gives_nothing():
    text = "Sales depend on trade rules."
    assert read_figures(answered(text, text, text), "sales", APPLE_2024) == []


def test_a_year_ends_in_the_same_month_each_year():
    walmart = report("WMT", "Walmart", 2025, date(2025, 1, 31))
    text = "Net income was $5 million."
    given = answered(text, text, text, year=2025, about=walmart)
    [figure] = read_figures(given, "net income", walmart)
    assert figure.ended == (2025, 1)


@pytest.mark.parametrize(
    ("amount", "step", "kind", "shown"),
    [
        (416_161e6, 1e6, "money", "$416,161 million"),
        (-2_701e6, 1e6, "money", "−$2,701 million"),
        (16.3e9, 1e8, "money", "$16.3 billion"),
        (713e9, 1e9, "money", "$713 billion"),
        (1.25e6, 1e4, "money", "$1.25 million"),
        (1_234e3, 1e3, "money", "$1,234 thousand"),
        (164_000, 1, "count", "164,000"),
        (4.3096, 0.1, "percent", "4.3%"),
        (7.46, 0.01, "per_share", "$7.46"),
    ],
)
def test_amounts_are_shown_as_precisely_as_they_are_known(amount, step, kind, shown):
    assert show(amount, step, kind) == shown
