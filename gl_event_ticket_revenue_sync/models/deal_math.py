"""Pure arithmetic shared by ticket entry and the revenue source.

The public ticket price includes VAT and the VVK fee. The fee is part of
the gross proceeds, deducted only for the artist's share.
"""
import math


def vvk_fee(gross_unit):
    """Fee in EUR for a positive gross ticket price, with inclusive thresholds."""
    gross = abs(float(gross_unit or 0.0))
    if not math.isfinite(gross) or gross <= 0:
        return 0.0
    return 1.0 if gross <= 22 else 1.5 if gross <= 32 else 2.0 if gross <= 48 else 2.5


def line_fee(gross, quantity):
    """Signed fee from the actual sold/refunded gross (not today's catalog)."""
    if not gross or not quantity:
        return 0.0
    unit = round(abs(gross / quantity), 2)
    return math.copysign(abs(quantity) * vvk_fee(unit), gross)


def deal_amount(vvk_gross, ak_gross, fees, share, guarantee, vat, round_money=lambda x: round(x, 2)):
    """Contractual gross and tax-exclusive artist costs. Zero share is valid."""
    if share is None:
        return None
    if not all(math.isfinite(x) for x in (vvk_gross, ak_gross, fees, share, guarantee, vat)):
        return None
    if not 0 <= share <= 1 or guarantee < 0 or not 0 <= vat <= 100:
        return None
    variable = (vvk_gross - fees + ak_gross) * share
    gross = round_money(max(guarantee, variable) if guarantee else variable)
    return gross, round_money(gross / (1.0 + vat / 100.0))
