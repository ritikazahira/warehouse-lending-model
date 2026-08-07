"""
Ages a loan pool forward one month: applies scheduled principal
amortization and migrates each loan's delinquency status through a
simple Markov transition. This is what lets the facility simulation run
across multiple periods instead of being a single static snapshot.
"""

import random

from loan_pool import LoanPool

# Month-over-month delinquency transition probabilities. Rows are the
# starting status, columns are (stays same, rolls forward one bucket,
# cures back to current). DEFAULT is absorbing -- once there, stays.
# These are illustrative, not calibrated to any real portfolio.
TRANSITIONS = {
    "CURRENT":     {"CURRENT": 0.965, "30DPD": 0.035},
    "30DPD":       {"CURRENT": 0.45, "30DPD": 0.25, "60DPD": 0.30},
    "60DPD":       {"30DPD": 0.20, "60DPD": 0.30, "90DPD_PLUS": 0.50},
    "90DPD_PLUS":  {"60DPD": 0.10, "90DPD_PLUS": 0.30, "DEFAULT": 0.60},
    "DEFAULT":     {"DEFAULT": 1.0},
}


def _next_status(current_status: str) -> str:
    options = TRANSITIONS[current_status]
    return random.choices(list(options.keys()), weights=list(options.values()))[0]


def age_pool_one_month(pool: LoanPool) -> None:
    """Mutates the pool in place: amortizes balances, migrates delinquency."""
    for loan in pool.loans:
        if loan.delinquency_status == "DEFAULT":
            continue  # defaulted loans stop paying and stop amortizing

        # Only CURRENT and 30DPD loans are assumed to make a payment;
        # 60+ DPD loans are non-performing and don't amortize until they cure
        if loan.delinquency_status in ("CURRENT", "30DPD"):
            paydown = loan.scheduled_principal()
            loan.current_balance = round(max(0.0, loan.current_balance - paydown), 2)
            if loan.remaining_term_months > 0:
                loan.remaining_term_months -= 1

        loan.delinquency_status = _next_status(loan.delinquency_status)
