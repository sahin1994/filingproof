from filingproof.ingest.tables import (
    find_unit,
    heading_rows,
    is_table,
    read_table,
    split_by_year,
)
from tests.tables import (
    APPLE_2024,
    APPLE_2026,
    APPLE_BALANCE,
    APPLE_ONE_YEAR,
    APPLE_SEGMENTS,
    APPLE_WITH_CHANGE,
    IBM_2025,
    IBM_BALANCE,
    TARGET_2025,
)


def rows(table):
    return {row.label: row.values for row in table.rows}


def test_tables_are_told_apart_from_text():
    assert is_table(APPLE_SEGMENTS)
    assert not is_table("Sales grew in 2024.\nThey fell in 2023.\nCosts rose.\nMargins were 46")


# Units


def test_unit_in_the_table_wins_over_the_line_above():
    assert find_unit(IBM_BALANCE, "(in thousands)") == "millions"


def test_unit_above_the_table():
    above = "Net sales by segment for 2024, 2023 and 2022 (in millions):"
    assert find_unit(APPLE_SEGMENTS, above) == "millions"


def test_nearest_line_wins():
    above = "Shares (in thousands) were bought.\n\nNet sales (in millions):"
    assert find_unit(APPLE_SEGMENTS, above) == "millions"


def test_first_unit_in_a_note_is_the_one_for_money():
    above = "(In millions, except number of shares, which are reflected in thousands)"
    assert find_unit(APPLE_BALANCE, above) == "millions"


def test_other_ways_to_write_a_unit():
    assert find_unit("Millions of Dollars\n2024  2023", "") == "millions"
    assert find_unit("Capital by segment ($MM)\n2024  2023", "") == "millions"
    assert find_unit(APPLE_SEGMENTS, "(DOLLARS IN BILLIONS)") == "billions"


def test_no_unit_is_none_not_a_guess():
    assert (
        find_unit(APPLE_SEGMENTS, "Sales grew by $5.2 billion and reach millions of homes") is None
    )


# Rows


def test_loose_signs_join_their_number():
    block = "2024  2023\nTotal  $  404,548  3  %\nOther  (  46  )  (4)%\nLoss  $  (  46  )  5"
    table = read_table(block, "", APPLE_2024)
    assert rows(table) == {
        "Total": ("$404,548", "3%"),
        "Other": ("(46)", "(4)%"),
        "Loss": ("$(46)", "5"),
    }


def test_a_dash_is_a_value():
    table = read_table("2024  2023\nImpairment  $  —  $  21", "", APPLE_2024)
    assert rows(table) == {"Impairment": ("$—", "$21")}


def test_a_note_letter_is_not_a_value():
    table = read_table(IBM_BALANCE, "", IBM_2025)
    assert rows(table)["Marketable securities I"] == ("830", "644")


# Years


def test_values_line_up_with_years():
    table = read_table(APPLE_SEGMENTS, "(in millions):", APPLE_2024)
    row = next(r for r in table.rows if r.values[0] == "$66,952")
    assert table.years == (2024, 2023, 2022)
    assert row.values == ("$66,952", "$72,559", "$74,200")


def test_change_columns_have_no_year():
    assert read_table(APPLE_WITH_CHANGE, "", APPLE_2024).years == (2024, None, 2023, None, 2022)


def test_columns_before_the_years_are_skipped():
    assert read_table(IBM_BALANCE, "", IBM_2025).years == (2025, 2024)


def test_dates_become_fiscal_years():
    block = "January 31, 2026  February 1, 2025\nInventory  $  12,000  $  12,740"
    assert read_table(block, "", TARGET_2025).years == (2025, 2024)


def test_split_date_headings():
    assert read_table(APPLE_BALANCE, "", APPLE_2026).years == (2026, 2025)


def test_one_date_above_several_years():
    block = "As of January 31,\n2026  2025\nInventory  $  12,000  $  12,740"
    assert read_table(block, "", TARGET_2025).years == (2025, 2024)


def test_a_date_on_the_same_line_as_the_years():
    block = "At January 31:  Notes  2026  2025\nInventory  B  $  12,000  $  12,740"
    assert read_table(block, "", TARGET_2025).years == (2025, 2024)


def test_one_year_covers_every_column():
    assert read_table(APPLE_ONE_YEAR, "", APPLE_2026).years == (2026,) * 4


def test_unclear_columns_are_unknown():
    block = "2024  2023  2022\nSales  1  2  3  4  5\nCosts  1  2  3  4  5"
    assert read_table(block, "", APPLE_2024).years == (None,) * 5


def test_a_heading_after_the_years_makes_them_unknown():
    block = "2024  2023  Location\nPlant  100  90  Texas\nOffice  80  70  Ohio"
    assert set(read_table(block, "", APPLE_2024).years) <= {None}


def test_years_that_change_half_way_down_are_unknown():
    block = "2024\nLevel 1  Level 2\nCash  5  6\nBonds  7  8\n2023\nCash  3  4\nBonds  1  2"
    assert read_table(block, "", APPLE_2024).years == (None, None)


def test_stacked_years_become_one_table_each():
    names = "(In millions)  Walmart U.S.  Sam's Club"
    first = "Fiscal Year Ended September 28, 2024\nNet sales  $441,817  $86,179"
    second = "Fiscal Year Ended September 30, 2023\nNet sales  $420,553  $84,345"
    pieces = split_by_year(f"{names}\n{first}\n{second}")
    assert pieces == [f"{names}\n{first}", f"{names}\n{second}"]
    assert [read_table(p, "", APPLE_2024).years for p in pieces] == [(2024,) * 2, (2023,) * 2]


def test_a_table_with_one_set_of_years_stays_whole():
    assert split_by_year(APPLE_SEGMENTS) == [APPLE_SEGMENTS]


def test_years_stuck_to_the_words_before_them():
    block = "Leases as of May 31 (dollars in millions):2024  2023\nLiabilities  $  14  $  15"
    assert read_table(block, "", APPLE_2024).years == (2024, 2023)


def test_heading_rows_stop_before_the_first_group_name():
    assert heading_rows(APPLE_BALANCE.split("\n")) == 2
    assert heading_rows(IBM_BALANCE.split("\n")) == 2
    assert heading_rows(APPLE_SEGMENTS.split("\n")) == 1
