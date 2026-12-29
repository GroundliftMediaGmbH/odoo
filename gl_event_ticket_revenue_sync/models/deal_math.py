"""Pure arithmetic shared by ticket entry and the revenue source.

The entered base includes VAT, excludes the VVK fee, and the customer
pays base + fee. Historical sales are read from their actual gross totals.
"""
import math


def vvk_fee(gross_unit):
    """Fee in EUR for a positive gross base price, with inclusive thresholds."""
    gross = abs(float(gross_unit or 0.0))
    if not math.isfinite(gross) or gross <= 0:
        return 0.0
    return 1.0 if gross <= 22 else 1.5 if gross <= 32 else 2.0 if gross <= 48 else 2.5


def split_vvk_total(total):
    """Recover base and fee from an all-in EUR ticket total.

    For legal configured prices there is a unique matching tariff. Older prices
    and discounted sales can fall in the gaps between tariff bands. Preserve
    their actual total and use the former all-in tariff as deterministic fallback
    (capped by the proceeds for very small amounts).
    """
    total = round(abs(float(total or 0.0)), 2)
    if not math.isfinite(total) or not total:
        return 0.0, 0.0
    for fee in (1.0, 1.5, 2.0, 2.5):
        base = round(total - fee, 2)
        if base > 0 and vvk_fee(base) == fee:
            return base, fee
    fee = min(total, vvk_fee(total))
    return round(total - fee, 2), fee


def line_fee(gross, quantity):
    """Signed fee from the actual sold/refunded gross (not today's catalog)."""
    if not gross or not quantity:
        return 0.0
    unit = round(abs(gross / quantity), 2)
    return math.copysign(abs(quantity) * split_vvk_total(unit)[1], gross)


def allocation_adjustment(actual_gross, quantity, fee, override):
    """Replace the normal fee-free basis by the configured gross price per
    paid ticket. Zero is a valid override; free/unsold places contribute zero.
    The input currency is the event currency. Refunds reverse the allocation.
    """
    if override is None or not actual_gross or not quantity:
        return 0.0
    return math.copysign(abs(quantity) * override, actual_gross) - (actual_gross - fee)


def deal_amount(vvk_gross, ak_gross, fees, share, guarantee, vat, round_money=lambda x: round(x, 2), adjustment=0.0):
    """Contractual gross and tax-exclusive artist costs. Zero share is valid."""
    if share is None:
        return None
    if not all(math.isfinite(x) for x in (vvk_gross, ak_gross, fees, share, guarantee, vat, adjustment)):
        return None
    if not 0 <= share <= 1 or guarantee < 0 or not 0 <= vat <= 100:
        return None
    variable = (vvk_gross - fees + ak_gross + adjustment) * share
    gross = round_money(max(guarantee, variable) if guarantee else variable)
    return gross, round_money(gross / (1.0 + vat / 100.0))
