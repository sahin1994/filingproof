import pytest

from filingproof.ingest.sections import clean_html, name_sections
from tests.filings import FIVE, latest_sections


def test_hidden_data_and_tags_go_but_their_text_stays():
    figure = '<ix:nonFraction scale="6">391,035</ix:nonFraction>'
    html = f"<ix:header><b>hidden</b></ix:header><p>Sales {figure}</p>"
    assert clean_html(html) == "<p>Sales 391,035</p>"


def test_special_spaces_become_normal():
    assert clean_html("<p>5.5%\xa0and&#160;7.0%</p>") == "<p>5.5% and 7.0%</p>"
    assert clean_html("<p>\u200bNet&#8203; sales</p>") == "<p>Net sales</p>"


def test_sections_get_readable_names():
    found = {"part_i_item_1a": "Prices may fall.", "part_ii_item_7": "Sales grew."}
    names = [s.name for s in name_sections(found, "")]
    assert names == ["Risk Factors", "Management's Discussion and Analysis"]


def test_item_numbers_mean_little_in_an_exhibit():
    found = {"part_i_item_1": "Balance sheet.", "part_ii_item_8": "Note A."}
    names = [s.name for s in name_sections(found, "", exhibit=True)]
    assert names == ["Annual Report to Shareholders", "Financial Statements and Notes"]


def test_text_outside_every_section_is_kept():
    whole = "Shares outstanding: 14 billion\n\nPrices may fall."
    sections = name_sections({"part_i_item_1a": "Prices  may fall."}, whole)
    assert [(s.name, s.text) for s in sections][1:] == [("Other", "Shares outstanding: 14 billion")]


def test_text_found_in_two_sections_is_kept_once():
    shared = "Oil prices moved sharply during the year. " * 10
    sections = name_sections({"mda": shared, "part_i_item_1a": shared}, shared)
    assert [s.name for s in sections] == ["Risk Factors"]


def test_a_report_with_no_sections_is_one_section():
    assert [s.name for s in name_sections({}, "Sales grew.")] == ["Annual report"]


@pytest.mark.data
@pytest.mark.parametrize("ticker", FIVE)
def test_the_latest_report_has_the_main_sections(ticker):
    names = {s.name for s in latest_sections(ticker)}
    assert {"Risk Factors", "Management's Discussion and Analysis"} <= names


@pytest.mark.data
def test_ibm_figures_come_from_the_exhibit():
    sections = latest_sections("IBM")
    assert any("Total assets" in s.text for s in sections if "Financial" in s.name)
