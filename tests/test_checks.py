import pytest

from filingproof.checks import check, find_quote, what_to_copy
from filingproof.ingest.tables import read_table
from filingproof.models import Draft, Scope
from tests.fakes import passage
from tests.tables import APPLE_2024, APPLE_SEGMENTS, IBM_2025

IN_2024 = Scope(ticker="AAPL", fiscal_year=2024, years=(2024,))
CHINA_ROW = "Net sales  $  66,952  $  72,559  $  74,200"


def table_passage(block=APPLE_SEGMENTS, above="(in millions):", report=APPLE_2024):
    return passage(1, f"{above}\n{block}", report, read_table(block, above, report))


CHINA = table_passage()


def run(sentence, quote, source=CHINA, scope=IN_2024):
    draft = Draft(sentence=sentence, passage_number=1, quote=quote)
    checks = check(draft, source, scope)
    assert [c.name for c in checks] == ["quote", "numbers", "unit", "year"]
    return {c.name: c for c in checks}


def statuses(*arguments, **named):
    return {name: c.status for name, c in run(*arguments, **named).items()}


ALL_PASS = dict.fromkeys(["quote", "numbers", "unit", "year"], "pass")


@pytest.mark.parametrize(
    "sentence, quote, name, status",
    [
        ("Sales were $66,952 million.", CHINA_ROW, "quote", "pass"),
        ("Sales were $66,952 million.", "China $66,952", "quote", "fail"),  # not word for word
        ("Sales were $66.9 billion.", CHINA_ROW, "numbers", "fail"),
        ("Sales were $66,952 billion.", CHINA_ROW, "unit", "fail"),
        ("Sales were $66,952.", CHINA_ROW, "unit", "fail"),  # would read as dollars
        ("Sales were $72,559 million.", CHINA_ROW, "year", "fail"),  # that is fiscal 2023
        ("Sales were $66,952 million.", CHINA_ROW, "year", "pass"),
    ],
)
def test_table_answers(sentence, quote, name, status):
    assert run(sentence, quote)[name].status == status


# Quotes


def test_a_right_answer_passes_everything():
    assert statuses("Sales were $66,952 million in fiscal 2024.", CHINA_ROW) == ALL_PASS


def test_spaces_bars_and_quote_marks_are_ignored_in_quotes():
    source = passage(1, "The company\u2019s \u201cServices\u201d sales  grew.")
    quote = '"The company\'s "Services" | sales grew."'
    assert run("Services grew.", quote, source)["quote"].status == "pass"


def test_part_of_a_number_is_not_a_quote():
    assert run("Sales were $6,952 million.", "6,952")["quote"].status == "fail"


@pytest.mark.parametrize("quote", ["", "  ", '""', "."])
def test_an_empty_quote_fails(quote):
    assert run("Sales grew.", quote)["quote"].status == "fail"


# Numbers


def test_number_elsewhere_in_the_passage_is_nearby():
    text = "Gross profit rate increased 23 basis points. Pricing drove the increase."
    checks = run("It rose 23 basis points.", "Pricing drove the increase.", passage(1, text))
    assert checks["numbers"].status == "nearby"


def test_dates_are_not_figures():
    source = passage(1, "Apple is based in Cupertino.")
    sentence = "As of September 28, 2024, in its fiscal 2024 10-K, Apple is in Cupertino."
    assert statuses(sentence, source.text, source) == ALL_PASS


LOSS = "2024  2023\nNet income (loss)  $  (2,701)  7,189\nDividends paid  (1,831)  (1,500)"
LOSS_ROW = "Net income (loss)  $  (2,701)  7,189"


@pytest.mark.parametrize(
    "sentence, status",
    [
        ("It had a loss of $2,701 million.", "pass"),
        ("Net income was $(2,701) million.", "pass"),
        ("Net income was -$2,701 million.", "pass"),
        ("Net income was $2,701 million.", "fail"),
    ],
)
def test_losses(sentence, status):
    assert run(sentence, LOSS_ROW, table_passage(LOSS))["numbers"].status == status


def test_brackets_around_a_payment_are_not_a_loss():
    quote = "Dividends paid  (1,831)  (1,500)"
    checks = run("Dividends were $1,831 million.", quote, table_passage(LOSS))
    assert checks["numbers"].status == "pass"


# Units


def test_unknown_unit_or_year_is_unknown_not_pass():
    source = table_passage("Level 1  Level 2\nCash  5,100  6,200\nBonds  7,300  8,400", above="")
    checks = run("Cash was $5,100 million.", "Cash  5,100  6,200", source)
    assert (checks["unit"].status, checks["year"].status) == ("unknown", "unknown")


def test_percent_cells_need_no_unit():
    source = table_passage("2024  2023\nGross margin  46.2%  44.1%")
    assert statuses("It was 46.2%.", "Gross margin  46.2%  44.1%", source) == ALL_PASS
    assert (
        run("It was 46.2 million.", "Gross margin  46.2%  44.1%", source)["unit"].status == "fail"
    )


def test_per_share_figures_need_no_unit():
    block = "2025  2024\nNet income  $  10,593  $  6,023\nAssuming dilution  $  11.14  $  6.43"
    source = table_passage(block, "($ in millions except per share amounts)", IBM_2025)
    scope = Scope(ticker="IBM", fiscal_year=2025, years=(2025,))
    row = "Assuming dilution  $  11.14  $  6.43"
    assert statuses("Diluted earnings were $11.14 per share.", row, source, scope) == ALL_PASS
    assert run("They were $11.14 million.", row, source, scope)["unit"].status == "fail"


def test_a_count_in_a_money_table_is_not_an_error():
    source = table_passage("2024  2023\nStores  4,605  4,615")
    assert run("There were 4,605 stores.", "Stores  4,605  4,615", source)["unit"].status == (
        "unknown"
    )


def test_units_in_text():
    source = passage(1, "The company returned $23.5 billion to shareholders.")
    assert statuses("It returned $23.5 billion.", source.text, source) == ALL_PASS
    assert run("It returned $23.5 million.", source.text, source)["unit"].status == "fail"
    assert run("It returned $23.5.", source.text, source)["unit"].status == "fail"


def test_one_unit_word_can_cover_two_figures():
    source = passage(1, "Costs were $1.2 and $3.4 billion for the two plants.")
    assert run("They were $1.2 billion.", source.text, source)["unit"].status == "pass"


def test_a_figure_in_a_report_without_readable_tables_is_unknown():
    source = passage(1, "Total Assets\n\n62,618", section="Other, tables not readable")
    checks = run("Total assets were $62,618 million.", "Total Assets 62,618", source)
    assert (checks["quote"].status, checks["unit"].status) == ("pass", "unknown")


# Years


@pytest.mark.parametrize("rate, status", [("5.5%", "pass"), ("7.0%", "fail")])
def test_respectively(rate, status):
    source = passage(1, "Rates were 5.5% and 7.0% in fiscal 2024 and 2023, respectively.")
    assert run(f"The rate was {rate}.", source.text, source)["year"].status == status


def test_text_without_a_year_passes_with_the_report_named():
    source = passage(1, "Sales grew 3% because of new phones.")
    year = run("Sales grew 3%.", source.text, source)["year"]
    assert (year.status, year.detail) == ("pass", "From the fiscal 2024 report")


def test_text_with_the_wrong_year_fails():
    source = passage(1, "Sales grew 2% in 2024. Sales grew 8% in 2023.")
    assert run("Sales grew 8%.", "Sales grew 8% in 2023.", source)["year"].status == "fail"


def test_a_year_that_is_only_compared_with_does_not_count():
    source = passage(1, "Sales grew 2% compared to 2023.")
    assert run("Sales grew 2%.", source.text, source)["year"].status == "pass"


def test_text_without_a_year_is_unknown_for_an_earlier_year():
    source = passage(1, "Sales grew 3% because of new phones.")
    earlier = Scope(ticker="AAPL", fiscal_year=2024, years=(2022,))
    assert run("Sales grew 3%.", source.text, source, earlier)["year"].status == "unknown"


def test_change_question_checks_each_figure_against_its_own_year():
    both = Scope(ticker="AAPL", fiscal_year=2024, years=(2023, 2024))
    right = "Sales fell from $72,559 million in 2023 to $66,952 million in 2024."
    swapped = "Sales went from $66,952 million in 2023 to $72,559 million in 2024."
    assert run(right, CHINA_ROW, scope=both)["year"].status == "pass"
    assert run(swapped, CHINA_ROW, scope=both)["year"].status == "fail"


def test_an_answer_about_another_year_fails():
    sentence = "Sales were $72,559 million in fiscal 2023."
    assert run(sentence, CHINA_ROW)["year"].status == "fail"


def test_a_row_with_a_missing_cell_has_no_certain_year():
    source = table_passage("2024  2023  2022\nCash  5  6  7\nBonds  8  9  1\nLoans  30  40")
    assert run("Loans were 30.", "Loans  30  40", source)["year"].status == "unknown"


# Lists that end in "respectively"

LISTS = [
    # A second sentence follows, with a year of its own
    ("Sales rose 2.3% and 14.6% in fiscal 2024 and 2023, respectively. For fiscal 2024, they grew.",
     "2.3%", "14.6%"),
    # Two figures for each year
    ("Sales rose $1.8 billion or 2.2% and $10.8 billion or 14.7% for 2024 and 2023, respectively.",
     "2.2%", "14.7%"),
    # Two lists before the years
    ("Rates were 5% and 6%, and margins 7% and 8%, in 2024 and 2023, respectively.", "7%", "8%"),
    # The years come first, one of them in a date
    ("As of September 28, 2024 and 2023, it had debt of $5 billion and $6 billion, respectively.",
     "$5 billion", "$6 billion"),
]  # fmt: skip


@pytest.mark.parametrize("text, this_year, year_before", LISTS)
def test_respectively_in_longer_text(text, this_year, year_before):
    source = passage(1, text)
    assert run(f"It was {this_year}.", text, source)["year"].status == "pass"
    assert run(f"It was {year_before}.", text, source)["year"].status == "fail"


def test_a_list_that_does_not_match_its_years_is_unknown():
    text = "Rates were 5%, 6% and 7% in fiscal 2024 and 2023, respectively."
    assert run("It was 5%.", text, passage(1, text))["year"].status == "unknown"


# Rounding


def test_a_figure_repeated_in_rounded_form_is_fine():
    assert statuses("Sales were $66,952 million (or $67.0 billion).", CHINA_ROW) == ALL_PASS
    assert statuses("Sales were $66,952 million (or $66.952 billion).", CHINA_ROW) == ALL_PASS
    assert run("Sales were $66,952 million (or $66.9 billion).", CHINA_ROW)["numbers"].status == (
        "fail"
    )


# What to tell the model before its second try


def advice(sentence, quote, source=CHINA):
    return what_to_copy(Draft(sentence=sentence, passage_number=1, quote=quote), source)


def test_a_rounded_figure_is_told_what_to_copy():
    assert advice("Sales were $67.0 billion.", CHINA_ROW) == "Copy 66,952 as it is written."
    assert advice("Sales were $66.952 billion.", CHINA_ROW) == "Copy 66,952 as it is written."
    assert advice("Sales were $66.9 billion.", CHINA_ROW) == ""


def test_a_quote_put_together_from_a_table_is_told_which_line_to_copy():
    stitched = "Greater China | Net sales | 66,952"
    line = "Net sales  $  66,952  $  72,559  $  74,200"
    assert run("Sales were $66,952 million.", stitched)["quote"].status == "fail"
    assert advice("Sales were $66,952 million.", stitched) == f'Quote this whole line: "{line}"'
    assert advice("Sales were $1 million.", "made up") == ""


def test_a_tax_benefit_is_not_a_hidden_loss():
    source = passage(1, "Provision for/(benefit from) income taxes  $  (864)  $  731")
    found = run("It had an income tax benefit of $864 million.", source.text, source)
    assert found["numbers"].status == "pass"


def test_a_table_row_without_its_heading_has_no_known_unit():
    row = "Net cash provided by operating activities  $  35,726  $28,841  $24,181"
    assert run("It was $35,726 million.", row, passage(1, row))["unit"].status == "unknown"


def test_a_percent_does_not_take_the_unit_of_the_amount_after_it():
    text = "iPhone net sales decreased 2% or $4.9 billion during 2024 compared to 2023."
    assert statuses("They fell 2%.", text, passage(1, text)) == ALL_PASS


@pytest.mark.parametrize(
    "sentence, status",
    [
        ("Net income decreased to $2,701 million.", "fail"),
        ("Net income used in the calculation was $2,701 million.", "fail"),
        ("Net loss was $2,701 million.", "pass"),
    ],
)
def test_only_words_that_say_below_zero_count_for_a_loss(sentence, status):
    assert run(sentence, LOSS_ROW, table_passage(LOSS))["numbers"].status == status


@pytest.mark.parametrize(
    "sentence, status",
    [
        ("Sales decreased 5%.", "pass"),
        ("Sales fell by 5%.", "pass"),
        ("Sales grew 5%.", "fail"),
    ],
)
def test_a_fall_in_a_row_of_changes(sentence, status):
    source = table_passage("2024  2023\nChange in net sales  (5)%  8%")
    checks = run(sentence, "Change in net sales  (5)%  8%", source)
    assert checks["numbers"].status == status


# Years that open a sentence, and years outside the report


@pytest.mark.parametrize(
    "text, this_year, year_before",
    [
        ("In 2023, sales were $383.3 billion, and in 2024 sales were $391.0 billion.",
         "$391.0 billion", "$383.3 billion"),
        ("During 2024, it bought back $95.0 billion; during 2023, it bought back $77.6 billion.",
         "$95.0 billion", "$77.6 billion"),
        ("In 2024, sales rose from $5.1 billion in 2023 to $6.2 billion.",
         "$6.2 billion", "$5.1 billion"),
    ],
)  # fmt: skip
def test_a_year_that_opens_a_sentence_covers_the_figures_after_it(text, this_year, year_before):
    source = passage(1, text)
    assert run(f"It was {this_year}.", text, source)["year"].status == "pass"
    assert run(f"It was {year_before}.", text, source)["year"].status == "fail"


def test_a_goal_for_a_later_year_is_not_a_wrong_year():
    text = "We have set a target to reduce emissions intensity by 40% by 2034."
    source = passage(1, text)
    assert run("The target is a 40% cut by 2034.", text, source)["year"].status == "pass"
    assert run("The target is a 40% cut by 2030.", text, source)["year"].status == "fail"
    assert run("The target is a 40% cut.", text, source)["year"].status == "unknown"


def test_an_old_event_is_not_confirmed_rather_than_wrong():
    text = "In 2015, a jury awarded $160 million in damages."
    checks = run("The jury awarded $160 million.", text, passage(1, text))
    assert checks["year"].status == "unknown"


# Where the quote is


@pytest.mark.parametrize(
    "quote, found",
    [
        ("Net sales $ 66,952 $ 72,559", "Net sales  $  66,952  $  72,559"),
        ("net sales | $66,952", "Net sales  $  66,952"),
        ('the "Greater China" segment.', "the “Greater China” segment"),
        ("Net sales 66,95", None),
        ("", None),
    ],
)
def test_the_quote_is_found_in_the_passage(quote, found):
    text = "Sales in the “Greater China” segment:\nNet sales  $  66,952  $  72,559\nOther  1"
    span = find_quote(quote, passage(1, text))
    assert (text[slice(*span)] if span else None) == found
