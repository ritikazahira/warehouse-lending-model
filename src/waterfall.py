"""
Monthly cash flow waterfall for the warehouse facility.

Collections from the underlying loan pool (scheduled interest + scheduled
principal, net of defaults) get paid out in strict priority order each
period. This is the standard structured-finance payment sequence,
simplified to one tranche of senior debt rather than a multi-tranche
securitization:

    1. Senior facility interest
    2. Servicing / admin fee
    3. Mandatory principal paydown (if the facility is out of compliance
       with the borrowing base test)
    4. Reserve account funding, up to its target balance
    5. Residual released to equity / the originator
"""

from dataclasses import dataclass, field
from typing import List

from loan_pool import LoanPool

SERVICING_FEE_ANNUAL_RATE = 0.0075  # 75 bps of pool balance per year
RESERVE_TARGET_PCT_OF_FACILITY = 0.02  # reserve target = 2% of facility balance


@dataclass
class WaterfallStep:
    label: str
    amount: float


@dataclass
class PeriodResult:
    period: int
    collections: float
    steps: List[WaterfallStep] = field(default_factory=list)
    facility_balance_end: float = 0.0
    reserve_balance_end: float = 0.0
    residual_to_equity: float = 0.0
    shortfall: float = 0.0  # unpaid amount if collections run out mid-waterfall


def run_waterfall_period(
    pool: LoanPool,
    facility_balance: float,
    facility_rate_annual: float,
    reserve_balance: float,
    required_principal_paydown: float,
    period: int,
) -> PeriodResult:
    """
    Runs one month of the waterfall. `required_principal_paydown` is
    computed upstream from the borrowing base test (0 if the facility is
    in compliance, otherwise the shortfall amount that must be cured).
    """
    # Collections: scheduled interest + scheduled principal across the
    # pool, collected only from loans that are actually paying
    # (DEFAULT loans contribute nothing)
    collections = 0.0
    for loan in pool.loans:
        if loan.delinquency_status != "DEFAULT":
            collections += loan.monthly_interest() + loan.scheduled_principal()
    collections = round(collections, 2)

    remaining = collections
    steps: List[WaterfallStep] = []
    shortfall = 0.0

    # --- Step 1: senior facility interest ---
    interest_due = round(facility_balance * facility_rate_annual / 12, 2)
    paid = min(remaining, interest_due)
    steps.append(WaterfallStep("Senior facility interest", paid))
    remaining -= paid
    if paid < interest_due:
        shortfall += interest_due - paid

    # --- Step 2: servicing fee ---
    servicing_due = round(pool.total_balance * SERVICING_FEE_ANNUAL_RATE / 12, 2)
    paid = min(remaining, servicing_due)
    steps.append(WaterfallStep("Servicing fee", paid))
    remaining -= paid
    if paid < servicing_due:
        shortfall += servicing_due - paid

    # --- Step 3: mandatory principal paydown (borrowing base cure) ---
    paid = min(remaining, required_principal_paydown)
    steps.append(WaterfallStep("Mandatory principal paydown", paid))
    remaining -= paid
    facility_balance_end = round(facility_balance - paid, 2)
    if paid < required_principal_paydown:
        shortfall += required_principal_paydown - paid

    # --- Step 4: reserve account funding, up to target ---
    reserve_target = round(facility_balance_end * RESERVE_TARGET_PCT_OF_FACILITY, 2)
    reserve_funding_needed = max(0.0, reserve_target - reserve_balance)
    paid = min(remaining, reserve_funding_needed)
    steps.append(WaterfallStep("Reserve account funding", paid))
    remaining -= paid
    reserve_balance_end = round(reserve_balance + paid, 2)

    # --- Step 5: residual to equity ---
    residual = round(remaining, 2)
    steps.append(WaterfallStep("Residual to equity", residual))

    return PeriodResult(
        period=period,
        collections=collections,
        steps=steps,
        facility_balance_end=facility_balance_end,
        reserve_balance_end=reserve_balance_end,
        residual_to_equity=residual,
        shortfall=round(shortfall, 2),
    )
