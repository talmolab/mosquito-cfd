"""Tests for ``mosquito_cfd.fly.numbers`` (add-fly-data-inventory, group 6).

Spec requirement: "Numbers are parsed from text as printed".
"""

from __future__ import annotations

import pytest
from _spec_claims import number_tokens as mosquito_number_tokens

from mosquito_cfd.fly.numbers import number_tokens, numbers_in

THIN = " "
NARROW = " "
NO_BREAK = " "
MINUS = "−"
EN_DASH = "–"

PRINTED_FORMS = [
    ("3.25 apples and 17 pears", [3.25, 17.0]),
    ("[2.0, 0.75, 3.5]", [2.0, 0.75, 3.5]),
    ("[1,2,3]", [1.0, 2.0, 3.0]),
    ("4e-07", [4e-07]),
    ("4.25 × 10⁻³", [float("4.25e-3")]),
    ("4.25 × 10^-3", [float("4.25e-3")]),
    ("1,234", [1234.0]),
    ("1,234,567", [1234567.0]),
    (f"1{THIN}234", [1234.0]),
    (f"2{EN_DASH}3", [2.0, 3.0]),
    ("2-3", [2.0, 3.0]),
    ("x=-5", [-5.0]),
    (f"{MINUS}12", [-12.0]),
    ("0 0 -12", [0.0, 0.0, -12.0]),
    ("1 - 2", [1.0, 2.0]),
    ("17.", [17.0]),
    (".5", [0.5]),
    ("no digits", []),
]


@pytest.mark.parametrize(
    ("text", "expected"), PRINTED_FORMS, ids=[t for t, _ in PRINTED_FORMS]
)
def test_printed_forms_are_read_as_numbers(text, expected):
    assert numbers_in(text) == expected


MORE_FORMS = [
    ("4.25E-17 kg", [4.25e-17]),
    ("4.25 x 10^-3", [float("4.25e-3")]),
    ("4.25×10⁻¹⁷", [4.25e-17]),
    ("4.25 × 10⁺³", [4250.0]),
    (f"4.25 × 10^{MINUS}3", [float("4.25e-3")]),
    (f"4e{MINUS}07", [4e-07]),
    # A middle dot as the multiplication sign, as the Melis supplement prints it.
    ("115 · 10⁻⁶m²s⁻¹ at 22°C", [float("115e-6"), 22.0]),
    ("4.25 ⋅ 10^-3", [float("4.25e-3")]),
    ("3 · 10 boxes", [3.0, 10.0]),
    ("3 x 10 boxes", [3.0, 10.0]),
    ("2 x 100", [2.0, 100.0]),
    (f"1{NARROW}234{NARROW}567", [1234567.0]),
    (f"1{NO_BREAK}234", [1.0, 234.0]),
    ("1 234", [1.0, 234.0]),
    ("1,2345", [1.0, 2345.0]),
    ("1,23", [1.0, 23.0]),
    ("-1,234.5 fps", [-1234.5]),
    ("+7", [7.0]),
    ("-.5", [-0.5]),
    ("a-5", [-5.0]),
    (f"2 {EN_DASH}3", [2.0, -3.0]),
    (f"2 {EN_DASH} 3", [2.0, 3.0]),
    (f"{EN_DASH}12.5\u00b0", [-12.5]),
    (f"angle was {EN_DASH}12.5", [-12.5]),
    (f"({EN_DASH}0.5, 0.5)", [-0.5, 0.5]),
    (f"{EN_DASH}.5", [-0.5]),
    (f"pp. 12{EN_DASH}14", [12.0, 14.0]),
    (f"4.25 \u00d7 10^{EN_DASH}3", [float("4.25e-3")]),
    (f"4e{EN_DASH}07", [4e-07]),
    ("2 -3", [2.0, -3.0]),
    (f"2{MINUS}3", [2.0, -3.0]),
    ("-317.250 Hz", [-317.25]),
    ('<x a="3" v="0 0 -12.125"/>', [3.0, 0.0, 0.0, -12.125]),
    ("a b c = 2.0 -0.7525 3.5", [2.0, -0.7525, 3.5]),
    ("5 eggs", [5.0]),
    ("", []),
]


@pytest.mark.parametrize(
    ("text", "expected"), MORE_FORMS, ids=[t for t, _ in MORE_FORMS]
)
def test_further_printed_forms(text, expected):
    assert numbers_in(text) == expected


def test_an_en_dash_sign_is_part_of_the_token():
    text = f"was {EN_DASH}12.5 then"
    (token,) = number_tokens(text)
    assert text[token.start : token.end] == f"{EN_DASH}12.5"
    assert (token.value, token.decimals) == (-12.5, 1)


def test_backticked_identifiers_are_still_read():
    # Masking identifier spans is the restatement scan's job; the parser's behaviour is its own.
    assert numbers_in("the `lpt7919` port") == [7919.0]
    assert numbers_in("`step_dt` = -0.00037") == [-0.00037]


@pytest.mark.parametrize(
    "text",
    [
        "3.25 apples and 17 pears",
        "0.5, 12 and 100.125",
        "values 7 8 9 then 10.0",
        "one 1; two 2; three 3.0",
        "nothing here",
    ],
)
def test_the_fly_parser_agrees_with_the_mosquito_tokeniser_on_plain_decimals(text):
    assert numbers_in(text) == [float(token) for token in mosquito_number_tokens(text)]


def test_tokens_carry_their_position_and_printed_decimals():
    text = "from -3.5 to 17 then 4.25e-3 and 1,234.50"
    tokens = number_tokens(text)
    assert [text[t.start : t.end] for t in tokens] == [
        "-3.5",
        "17",
        "4.25e-3",
        "1,234.50",
    ]
    assert [t.decimals for t in tokens] == [1, 0, 5, 2]
    assert [t.value for t in tokens] == numbers_in(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5°–10°", [5.0, 10.0]),
        ("5%–10%", [5.0, 10.0]),
        ("20 °C–25 °C", [20.0, 25.0]),
        ("2 furlong–3 furlong", [2.0, 3.0]),
        ("wing length–5 furlong", [5.0]),
        ("IL–3", [3.0]),
        ("was –12.5", [-12.5]),
        ("–2", [-2.0]),
        ("(–2)", [-2.0]),
        ("x=–2", [-2.0]),
        ("from –2 to –3", [-2.0, -3.0]),
        ("2 –3", [2.0, -3.0]),
        ("–2––1", [-2.0, -1.0]),
        ("0,–1", [0.0, -1.0]),
        ("±–2", [-2.0]),
    ],
)
def test_an_en_dash_is_a_minus_only_where_a_number_can_start(text, expected):
    assert numbers_in(text) == expected


@pytest.mark.parametrize(
    "before",
    [
        "∼",
        "≃",
        "≠",
        "⩽",
        "→",
        "^",
        '"',
        "“",
        "*",
        "**",
        "_",
        "`",
        "|",
        "≈",
        "<",
        "(",
        "to ",
    ],
)
def test_an_en_dash_after_a_mark_that_is_no_letter_digit_or_unit_is_a_minus(before):
    assert numbers_in(f"x {before}–3") == [-3.0]


@pytest.mark.parametrize(
    "before",
    ["5", "s", "Δ", "µ", "°", "%", "‰", "′", "″", ")", "]", "}"],
)
def test_an_en_dash_after_a_letter_digit_unit_or_closing_bracket_is_no_sign(before):
    assert numbers_in(f"{before}–3")[-1] == 3.0
