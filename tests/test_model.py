"""
Sanity tests for the core model logic. Run with:
    python3 -m pytest tests/ -v
from the project root.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from loan_pool import Loan, LoanPool
from borrowing_base import calculate_borrowing_base, BASE_ADVANCE_RATES
from waterfall import run_waterfall_period


def make_simple_pool():
    return LoanPool(loans=[
        Loan(1, "Prime Auto", 10000, 10000, 0.07, 24, "CURRENT"),
        Loan(2, "Prime Auto", 10000, 10000, 0.07, 24, "60DPD"),  # ineligible
        Loan(3, "Non-Prime Auto", 10000, 10000, 0.15, 24, "30DPD"),  # reduced advance
    ])


def test_ineligible_loans_excluded_from_borrowing_base():
    pool = make_simple_pool()
    result = calculate_borrowing_base(pool, facility_balance=0)
    # Loan 2 is 60DPD -> ineligible, should show up as ineligible balance,
    # not contribute to the gross advance for Prime Auto
    assert result.ineligible_balance_by_class["Prime Auto"] == 10000.0
    assert result.eligible_balance_by_class["Prime Auto"] == 10000.0  # only loan 1


def test_delinquent_loan_gets_reduced_advance():
    pool = LoanPool(loans=[Loan(1, "Non-Prime Auto", 10000, 10000, 0.15, 24, "30DPD")])
    result = calculate_borrowing_base(pool, facility_balance=0)
    # Check the gross advance for the asset class directly, since with
    # only one asset class present the 50% concentration cap would
    # otherwise haircut the final borrowing_base and mask the assertion
    expected = 10000 * BASE_ADVANCE_RATES["Non-Prime Auto"] * 0.70
    assert abs(result.gross_advance_by_class["Non-Prime Auto"] - expected) < 0.01


def test_facility_out_of_compliance_when_balance_exceeds_borrowing_base():
    pool = make_simple_pool()
    result = calculate_borrowing_base(pool, facility_balance=100_000)
    assert result.is_in_compliance is False
    assert result.availability < 0


def test_facility_in_compliance_when_balance_below_borrowing_base():
    pool = make_simple_pool()
    result = calculate_borrowing_base(pool, facility_balance=1)
    assert result.is_in_compliance is True


def test_waterfall_pays_interest_before_principal():
    pool = LoanPool(loans=[Loan(1, "Prime Auto", 100000, 100000, 0.12, 24, "CURRENT")])
    period = run_waterfall_period(
        pool=pool,
        facility_balance=50000,
        facility_rate_annual=0.10,
        reserve_balance=0,
        required_principal_paydown=5000,
        period=1,
    )
    interest_step = next(s for s in period.steps if s.label == "Senior facility interest")
    principal_step = next(s for s in period.steps if s.label == "Mandatory principal paydown")
    # Interest should be paid in full before principal gets anything,
    # given collections are sufficient
    assert interest_step.amount == round(50000 * 0.10 / 12, 2)
    assert principal_step.amount <= 5000


def test_waterfall_shortfall_when_collections_insufficient():
    # One tiny loan can't possibly cover interest on a huge facility balance
    pool = LoanPool(loans=[Loan(1, "Prime Auto", 100, 100, 0.05, 24, "CURRENT")])
    period = run_waterfall_period(
        pool=pool,
        facility_balance=10_000_000,
        facility_rate_annual=0.10,
        reserve_balance=0,
        required_principal_paydown=1_000_000,
        period=1,
    )
    assert period.shortfall > 0


def test_market_value_shock_reduces_borrowing_base():
    pool = make_simple_pool()
    base = calculate_borrowing_base(pool, facility_balance=0, market_value_shock_pct=0.0)
    shocked = calculate_borrowing_base(pool, facility_balance=0, market_value_shock_pct=-0.20)
    assert shocked.borrowing_base < base.borrowing_base


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
