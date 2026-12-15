"""Parse numbers from text as a source prints them.

``numbers_in`` is the one parser used by the registry of sourced fly values, the second-read
checks and the restatement scan. It reads signs, decimals, exponent forms and thousands
separators; it does not convert units.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")

# A hyphen directly after a digit separates a range and is not a sign. An en dash is a minus,
# as PDF text often prints it, unless it directly follows something a range can end with: a
# digit, a letter of any script, a unit mark (degree, percent, per mille, prime, double prime)
# or a closing bracket. After anything else (a space, an opening bracket, a comparison, a
# quotation mark, Markdown emphasis, another dash) it is a sign.
_SIGN = r"(?P<sign>(?<![0-9])-|(?<![^\W_]|[°%‰′″)\]}])–|[+−])?"
_MINUS_SIGNS = ("-", "−", "–")
# A comma, thin space or narrow no-break space followed by exactly three digits is a thousands
# separator; any other comma or space separates two numbers.
_INTEGER = r"[0-9]+(?:[,  ][0-9]{3}(?![0-9]))*"
_MANTISSA = rf"(?P<mantissa>{_INTEGER}(?:\.[0-9]*)?|\.[0-9]+)"
_EXPONENT = (
    r"(?:[eE](?P<e>[-+−–]?[0-9]+)"
    r"|\s*[×x·⋅]\s*10\^(?P<caret>[-+−–]?[0-9]+)"
    r"|\s*[×x·⋅]\s*10(?P<super>[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?"
)
_NUMBER = re.compile(_SIGN + _MANTISSA + _EXPONENT)


@dataclass(frozen=True)
class NumberToken:
    """One number found in a text.

    Attributes:
        value: The number.
        start: Where the token starts in the text, at its sign when it has one.
        end: Where the token ends.
        decimals: The decimal place of the last printed digit: 2 for ``3.25``, -3 for ``4e3``.
    """

    value: float
    start: int
    end: int
    decimals: int


def number_tokens(text: str) -> list[NumberToken]:
    """Return every number in ``text``, in order, with its position.

    Args:
        text: The text to read.
    """
    tokens = []
    for match in _NUMBER.finditer(text):
        mantissa = re.sub(r"[,  ]", "", match["mantissa"])
        exponent = (
            match["e"]
            or match["caret"]
            or (match["super"] or "").translate(_SUPERSCRIPTS)
        )
        exponent = exponent.replace("−", "-").replace("–", "-")
        sign = "-" if match["sign"] in _MINUS_SIGNS else ""
        literal = sign + mantissa + (f"e{exponent}" if exponent else "")
        fraction = len(mantissa.split(".", 1)[1]) if "." in mantissa else 0
        tokens.append(
            NumberToken(
                value=float(literal),
                start=match.start(),
                end=match.end(),
                decimals=fraction - (int(exponent) if exponent else 0),
            )
        )
    return tokens


def numbers_in(text: str) -> list[float]:
    """Return every number in ``text``, in order, as a float.

    Reads a sign (``-``, ``+``, the Unicode minus or an en dash) written directly before a
    digit or a decimal point, except a hyphen directly after a digit, and an en dash directly
    after a digit, a letter, a unit mark or a closing bracket, which separate a range;
    decimals with or without a leading or trailing
    digit; the exponent forms ``e``, ``× 10^n``, ``x 10^n`` and ``× 10`` with superscript digits,
    with a middle dot (``·`` or ``⋅``) accepted in place of ``×``;
    and a comma, thin space or narrow no-break space followed by exactly three digits as a
    thousands separator.

    Args:
        text: The text to read.
    """
    return [token.value for token in number_tokens(text)]
