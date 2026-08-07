"""
Borrowing base calculation: how much a warehouse lender will advance
against a pledged loan pool.

Mechanics modeled here follow standard ABF warehouse conventions:
- Advance rates are set per asset class, reflecting collateral risk.
- Loans that fall delinquent get a reduced advance rate, and loans past
  a defined delinquency threshold are excluded entirely (ineligible
  collateral doesn't count toward the borrowing base, even though it's
  still technically pledged).
- The borrowing base is the sum of (eligible balance x advance rate)
  across the pool. Facility availability is borrowing base minus the
  amount already drawn.
"""

from dataclasses import dataclass
from typing import Dict

from loan_pool import LoanPool, DELINQUENCY_STATUSES

# Base advance rate by asset class, applied to CURRENT loans
BASE_ADVANCE_RATES = {
    "Prime Auto": 0.87,
    "Non-Prime Auto": 0.78,
    "Consumer Installment": 0.72,
    "Equipment Finance": 0.75,
}

# Multiplier applied to the base advance rate depending on delinquency
# bucket. 60DPD+ and DEFAULT are ineligible collateral (multiplier 0).
DELINQUENCY_ADVANCE_MULTIPLIER = {
    "CURRENT": 1.00,
    "30DPD": 0.70,
    "60DPD": 0.00,
    "90DPD_PLUS": 0.00,
    "DEFAULT": 0.00,
}

# Concentration limit: no single asset class may contribute more than
# this share of the borrowing base, a standard warehouse facility
# covenant to prevent over-reliance on one collateral type.
CONCENTRATION_LIMIT_PCT = 0.50


@dataclass
class BorrowingBaseResult:
    eligible_balance_by_class: Dict[str, float]
    ineligible_balance_by_class: Dict[str, float]
    gross_advance_by_class: Dict[str, float]
    concentration_haircut: float
    borrowing_base: float
    facility_balance: float
    availability: float          # borrowing base minus facility balance
    is_in_compliance: bool       # False if facility_balance > borrowing_base


def calculate_borrowing_base(
    pool: LoanPool,
    facility_balance: float,
    market_value_shock_pct: float = 0.0,
    advance_rate_overrides: Dict[str, float] = None,
) -> BorrowingBaseResult:
    """
    market_value_shock_pct: uniform decline applied to collateral value
    before advance rates are applied (e.g. -0.10 for a 10% markdown),
    used for stress testing.

    advance_rate_overrides: optional per-asset-class advance rates that
    replace BASE_ADVANCE_RATES, also used for stress testing (e.g. a
    lender tightening advance rates in response to pool deterioration).
    """
    advance_rates = dict(BASE_ADVANCE_RATES)
    if advance_rate_overrides:
        advance_rates.update(advance_rate_overrides)

    eligible_balance_by_class = {ac: 0.0 for ac in advance_rates}
    ineligible_balance_by_class = {ac: 0.0 for ac in advance_rates}
    gross_advance_by_class = {ac: 0.0 for ac in advance_rates}

    for loan in pool.loans:
        shocked_balance = loan.current_balance * (1 + market_value_shock_pct)
        multiplier = DELINQUENCY_ADVANCE_MULTIPLIER[loan.delinquency_status]

        if multiplier > 0:
            eligible_balance_by_class[loan.asset_class] += shocked_balance
            gross_advance_by_class[loan.asset_class] += (
                shocked_balance * advance_rates[loan.asset_class] * multiplier
            )
        else:
            ineligible_balance_by_class[loan.asset_class] += shocked_balance

    eligible_balance_by_class = {k: round(v, 2) for k, v in eligible_balance_by_class.items()}
    ineligible_balance_by_class = {k: round(v, 2) for k, v in ineligible_balance_by_class.items()}
    gross_advance_by_class = {k: round(v, 2) for k, v in gross_advance_by_class.items()}

    gross_borrowing_base = sum(gross_advance_by_class.values())

    # Apply the concentration limit: if any asset class's advance exceeds
    # the limit as a share of the gross borrowing base, cap it and drop
    # the excess from the borrowing base entirely.
    concentration_haircut = 0.0
    if gross_borrowing_base > 0:
        cap = gross_borrowing_base * CONCENTRATION_LIMIT_PCT
        for ac, advance in gross_advance_by_class.items():
            if advance > cap:
                concentration_haircut += advance - cap

    borrowing_base = round(gross_borrowing_base - concentration_haircut, 2)
    availability = round(borrowing_base - facility_balance, 2)

    return BorrowingBaseResult(
        eligible_balance_by_class=eligible_balance_by_class,
        ineligible_balance_by_class=ineligible_balance_by_class,
        gross_advance_by_class=gross_advance_by_class,
        concentration_haircut=round(concentration_haircut, 2),
        borrowing_base=borrowing_base,
        facility_balance=round(facility_balance, 2),
        availability=availability,
        is_in_compliance=availability >= 0,
    )
