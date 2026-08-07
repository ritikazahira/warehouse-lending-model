"""
Runs a multi-month simulation of the warehouse facility: each period,
the borrowing base is recalculated against the current pool, any
shortfall versus the outstanding facility balance becomes a mandatory
paydown in that period's waterfall, and the pool ages forward for the
next period.
"""

from dataclasses import dataclass, field
from typing import List, Dict

from loan_pool import LoanPool
from borrowing_base import calculate_borrowing_base, BorrowingBaseResult
from waterfall import run_waterfall_period, PeriodResult
from pool_aging import age_pool_one_month

FACILITY_RATE_ANNUAL = 0.068  # senior facility coupon (SOFR + spread, simplified to a flat rate)


@dataclass
class SimulationResult:
    periods: List[PeriodResult] = field(default_factory=list)
    borrowing_base_history: List[BorrowingBaseResult] = field(default_factory=list)


def run_simulation(
    pool: LoanPool,
    n_months: int,
    initial_facility_balance: float,
    market_value_shock_schedule: Dict[int, float] = None,
) -> SimulationResult:
    """
    market_value_shock_schedule: optional {month_number: shock_pct} to
    apply a collateral value markdown starting at a given month, and
    held constant from that point forward (used for stress testing).
    """
    market_value_shock_schedule = market_value_shock_schedule or {}
    facility_balance = initial_facility_balance
    reserve_balance = 0.0
    current_shock = 0.0

    result = SimulationResult()

    for month in range(1, n_months + 1):
        if month in market_value_shock_schedule:
            current_shock = market_value_shock_schedule[month]

        bb_result = calculate_borrowing_base(
            pool=pool,
            facility_balance=facility_balance,
            market_value_shock_pct=current_shock,
        )
        result.borrowing_base_history.append(bb_result)

        required_paydown = max(0.0, -bb_result.availability)

        period_result = run_waterfall_period(
            pool=pool,
            facility_balance=facility_balance,
            facility_rate_annual=FACILITY_RATE_ANNUAL,
            reserve_balance=reserve_balance,
            required_principal_paydown=required_paydown,
            period=month,
        )
        result.periods.append(period_result)

        facility_balance = period_result.facility_balance_end
        reserve_balance = period_result.reserve_balance_end

        age_pool_one_month(pool)

    return result
