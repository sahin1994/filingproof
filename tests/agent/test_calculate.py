import pytest

from filingproof.agent.calculate import Refused, calculate
from filingproof.agent.figures import Figure, show

NAMES = {"AAPL": "Apple", "IBM": "IBM", "FDX": "FedEx", "WMT": "Walmart", "COP": "ConocoPhillips"}


def figure(ticker, year, amount, measure="total revenue", kind="money", step=1e6, month=12, **more):
    if kind == "money":
        amount *= 1e6
    return Figure(
        id=f"{ticker}{year}",
        ticker=ticker,
        company=NAMES[ticker],
        measure=measure,
        year=year,
        ended=(year, month),
        amount=amount,
        step=step,
        kind=kind,
        shown=show(amount, step, kind),
        cell="",
        called=None,
        **more,
    )


APPLE = figure("AAPL", 2025, 416_161)
APPLE_24 = figure("AAPL", 2024, 391_035)
IBM = figure("IBM", 2025, 67_535)


def says(operation, *figures):
    return calculate(operation, figures).sentence


def test_the_difference_over_time_goes_forward_whatever_the_order():
    expected = (
        "Apple's total revenue rose by $25,126 million, from $391,035 million in fiscal 2024 "
        "to $416,161 million in fiscal 2025."
    )
    assert says("difference", APPLE, APPLE_24) == says("difference", APPLE_24, APPLE) == expected
    result = calculate("difference", [APPLE_24, APPLE])
    assert result.amount == 25_126e6
    assert result.formula == "$416,161 million − $391,035 million = $25,126 million"


def test_a_fall_is_called_a_fall():
    sales = [figure("IBM", 2024, 6_000), figure("IBM", 2025, 5_000)]
    assert says("difference", *sales).startswith("IBM's total revenue fell by $1,000 million, from")
    assert says("percent_change", *sales).startswith("IBM's total revenue fell 16.7%, from")
    assert calculate("percent_change", sales).amount == pytest.approx(-16.667, abs=0.001)


def test_two_companies_are_compared_with_the_larger_first():
    expected = (
        "Apple's total revenue was $416,161 million in fiscal 2025, $348,626 million more than "
        "IBM's, which was $67,535 million."
    )
    assert says("difference", IBM, APPLE) == says("difference", APPLE, IBM) == expected


def test_different_years_are_named_for_each_company():
    assert says("times", APPLE, figure("IBM", 2024, 62_753)) == (
        "Apple's total revenue was $416,161 million in fiscal 2025, 6.6 times IBM's, "
        "which was $62,753 million in fiscal 2024."
    )


def test_a_change_across_zero_says_both_ends():
    figures = [
        figure("COP", 2020, -2_701, "net income"),
        figure("COP", 2021, 8_079, "net income"),
    ]
    assert says("difference", *figures) == (
        "ConocoPhillips' net income went from −$2,701 million in fiscal 2020 to $8,079 million "
        "in fiscal 2021, a change of $10,780 million."
    )
    with pytest.raises(Refused, match="zero or a loss"):
        calculate("percent_change", figures)


def test_a_share_is_a_margin():
    income = figure("WMT", 2025, 29_348, "operating income")
    result = calculate("share", [income, figure("WMT", 2025, 680_985)])
    assert result.sentence == (
        "Walmart's operating income was 4.3% of its total revenue in fiscal 2025: "
        "$29,348 million of $680,985 million."
    )
    assert result.formula == "$29,348 million ÷ $680,985 million = 4.3%"
    assert result.figure.measure == "operating income as a share of total revenue"


def test_margins_of_two_companies_can_be_compared():
    margins = [
        calculate(
            "share", [figure(t, 2025, part, "operating income"), figure(t, 2025, whole)]
        ).figure
        for t, part, whole in [("WMT", 29_348, 680_985), ("AAPL", 133_050, 416_161)]
    ]
    assert says("difference", *margins) == (
        "Apple's operating income as a share of total revenue was 32.0% in fiscal 2025, "
        "27.7 percentage points more than Walmart's, which was 4.3%."
    )


def test_growth_of_two_companies_can_be_ranked():
    growth = [
        calculate("percent_change", pair).figure
        for pair in [(APPLE_24, APPLE), (figure("IBM", 2024, 62_753), IBM)]
    ]
    assert says("highest", *growth) == (
        "Of the 2 companies compared, IBM had the highest growth in total revenue from fiscal "
        "2024 to fiscal 2025: 7.6%. Next was Apple, with 6.4%."
    )


def test_the_highest_and_lowest_company():
    three = [IBM, APPLE, figure("FDX", 2025, 87_926)]
    assert says("highest", *three) == (
        "Of the 3 companies compared, Apple had the highest total revenue in fiscal 2025: "
        "$416,161 million. Next was FedEx, with $87,926 million."
    )
    result = calculate("lowest", three)
    assert result.sentence == (
        "Of the 3 companies compared, IBM had the lowest total revenue in fiscal 2025: "
        "$67,535 million. Next was FedEx, with $87,926 million."
    )
    assert [f.ticker for f in result.figures] == ["IBM", "FDX", "AAPL"]


def test_the_highest_year_of_one_company():
    assert says("highest", APPLE_24, APPLE, figure("AAPL", 2023, 383_285)) == (
        "Of the 3 years compared, Apple's total revenue was highest in fiscal 2025, at "
        "$416,161 million. Next was fiscal 2024, with $391,035 million."
    )


def test_a_tie_has_no_winner():
    assert says("highest", IBM, figure("FDX", 2025, 67_535)) == (
        "IBM and FedEx tie for the highest total revenue in fiscal 2025, with $67,535 million."
    )


def test_totals_and_averages():
    years = [APPLE, APPLE_24]
    assert says("total", *years) == (
        "Apple's total revenue adds up to $807,196 million over fiscal 2024 and 2025."
    )
    assert says("average", *years) == (
        "Apple's total revenue averaged $403,598 million over fiscal 2024 and 2025."
    )
    assert says("total", APPLE, IBM) == (
        "The total revenue of Apple and IBM adds up to $483,696 million in fiscal 2025."
    )


def test_a_plural_measure_gets_a_plural_verb():
    assets = [figure("AAPL", 2025, 5, "total assets"), figure("IBM", 2025, 3, "total assets")]
    assert "Apple's total assets were $5 million" in says("difference", *assets)
    assert "IBM's, which were $3 million" in says("difference", *assets)


def test_money_for_each_person():
    staff = figure("WMT", 2025, 2_100_000, "number of employees", "count", 1e5)
    assert says("times", figure("WMT", 2025, 680_985), staff) == (
        "Walmart's total revenue was $680,985 million in fiscal 2025 and its number of employees "
        "was 2.1 million. That is $324,279 for each one."
    )


def test_a_result_is_no_more_precise_than_its_figures():
    rounded = figure("WMT", 2025, 16_300, "net income", step=1e8)
    exact = figure("AAPL", 2025, 93_736, "net income")
    assert "$77.4 billion more than" in says("difference", exact, rounded)


@pytest.mark.parametrize(
    ("operation", "figures", "reason"),
    [
        ("difference", [APPLE], "needs two figures"),
        ("highest", [APPLE], "at least two"),
        ("share", [IBM, APPLE], "one company and one year"),
        ("percent_change", [APPLE, IBM], "one company in two years"),
        ("difference", [APPLE, figure("AAPL", 2025, 416_161)], "the same figure"),
        ("highest", [APPLE, figure("IBM", 2025, 5, "net income")], "different measures"),
        ("difference", [APPLE, figure("IBM", 2025, 5, kind="percent", step=1)], "can't be mixed"),
        ("total", [APPLE, figure("IBM", 2025, 5, doubt="No unit.")], "not confirmed: No unit."),
        ("difference", [APPLE, figure("AAPL", 2020, 5, basis=1)], "restated"),
        ("average", [figure("IBM", y, 5, kind="percent", step=1) for y in (2024, 2025)], "percent"),
        ("times", [APPLE, figure("IBM", 2025, 0)], "zero"),
        ("guess", [APPLE, IBM], "no such operation"),
    ],
)  # fmt: skip
def test_what_would_mislead_is_refused(operation, figures, reason):
    with pytest.raises(Refused, match=reason):
        calculate(operation, figures)


def test_amounts_too_rounded_to_tell_apart_have_no_winner():
    rounded = figure("AAPL", 2025, 16_300, step=1e8)
    exact = figure("IBM", 2025, 16_290)
    sentence = says("highest", rounded, exact, figure("FDX", 2025, 5))
    assert sentence == (
        "Apple and IBM are too close to say which had the highest total revenue in fiscal 2025, "
        "once rounding is allowed for: $16.3 billion and $16,290 million."
    )
    for operation in ("difference", "times"):
        with pytest.raises(Refused, match="rounding"):
            calculate(operation, [rounded, exact])


def test_a_percentage_is_no_more_precise_than_its_figures():
    sales = [figure("IBM", 2024, 1_400, step=1e8), figure("IBM", 2025, 1_500, step=1e8)]
    with pytest.raises(Refused, match="rounded"):
        calculate("percent_change", sales)
    sales = [figure("IBM", 2024, 50), figure("IBM", 2025, 80)]
    assert says("percent_change", *sales).startswith("IBM's total revenue rose 60%, from")


def test_no_change_is_not_a_fall():
    sales = [figure("IBM", 2024, 100), figure("IBM", 2025, 100)]
    expected = "IBM's total revenue stayed at $100 million from fiscal 2024 to 2025."
    assert says("percent_change", *sales) == says("difference", *sales) == expected


def test_what_can_not_be_added_up():
    assets = [figure("AAPL", y, 5, measure="total assets") for y in (2024, 2025)]
    with pytest.raises(Refused, match="at one date"):
        calculate("total", assets)
    shares = [
        figure(t, 2025, 6.08, measure="earnings per share", kind="per_share", step=0.01)
        for t in ("AAPL", "IBM")
    ]
    for operation in ("total", "average"):
        with pytest.raises(Refused, match="per share"):
            calculate(operation, shares)


@pytest.mark.parametrize(
    ("measure", "verb"),
    [
        ("dividends paid", "were"),
        ("shares outstanding", "were"),
        ("income before income taxes", "was"),
        ("net income attributable to shareholders", "was"),
    ],
)
def test_the_verb_follows_the_main_word(measure, verb):
    a, b = (figure(t, 2025, n, measure=measure) for t, n in [("IBM", 9), ("AAPL", 5)])
    assert f"{measure} {verb} $9 million" in says("difference", a, b)


def test_a_sentence_starts_with_a_capital():
    same = [figure("IBM", 2024, 9), figure("IBM", 2025, 9)]
    assert says("highest", *same).startswith("Fiscal 2024 and fiscal 2025 tie")
