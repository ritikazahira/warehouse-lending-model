"""
Generates a synthetic loan pool pledged as collateral to a warehouse
lending facility. Four asset classes are modeled, each with its own
coupon range and delinquency profile, since a real ABF warehouse rarely
funds a single asset type.
"""

import random
from dataclasses import dataclass, field
from typing import List

random.seed(7)

ASSET_CLASSES = ["Prime Auto", "Non-Prime Auto", "Consumer Installment", "Equipment Finance"]

# (min coupon, max coupon) annual, by asset class -- riskier collateral
# carries a higher coupon, which is why advance rates differ too
COUPON_RANGES = {
    "Prime Auto": (0.055, 0.085),
    "Non-Prime Auto": (0.11, 0.18),
    "Consumer Installment": (0.14, 0.24),
    "Equipment Finance": (0.07, 0.11),
}

# Delinquency distribution by asset class: (current, 30dpd, 60dpd, 90dpd+, default)
DELINQUENCY_DIST = {
    "Prime Auto": (0.97, 0.015, 0.008, 0.004, 0.003),
    "Non-Prime Auto": (0.88, 0.05, 0.03, 0.02, 0.02),
    "Consumer Installment": (0.90, 0.045, 0.025, 0.015, 0.015),
    "Equipment Finance": (0.94, 0.03, 0.015, 0.01, 0.005),
}

DELINQUENCY_STATUSES = ["CURRENT", "30DPD", "60DPD", "90DPD_PLUS", "DEFAULT"]


@dataclass
class Loan:
    loan_id: int
    asset_class: str
    original_balance: float
    current_balance: float
    coupon_rate: float           # annual
    remaining_term_months: int
    delinquency_status: str

    def monthly_interest(self) -> float:
        return round(self.current_balance * self.coupon_rate / 12, 2)

    def scheduled_principal(self) -> float:
        """
        Level-payment (mortgage-style) amortization: the principal
        component starts small and grows each period as the balance pays
        down, which is how installment/auto/equipment loans actually
        amortize. Falls back to straight-line if the rate is ~0.
        """
        if self.remaining_term_months <= 0 or self.current_balance <= 0:
            return 0.0

        monthly_rate = self.coupon_rate / 12
        n = self.remaining_term_months

        if monthly_rate < 1e-6:
            return round(self.current_balance / n, 2)

        payment = self.current_balance * (
            monthly_rate * (1 + monthly_rate) ** n
        ) / ((1 + monthly_rate) ** n - 1)
        interest_component = self.current_balance * monthly_rate
        principal_component = payment - interest_component
        return round(max(0.0, min(principal_component, self.current_balance)), 2)


@dataclass
class LoanPool:
    loans: List[Loan] = field(default_factory=list)

    @property
    def total_balance(self) -> float:
        return round(sum(l.current_balance for l in self.loans), 2)

    def balance_by_asset_class(self):
        out = {}
        for l in self.loans:
            out[l.asset_class] = out.get(l.asset_class, 0.0) + l.current_balance
        return {k: round(v, 2) for k, v in out.items()}

    def balance_by_delinquency(self):
        out = {}
        for l in self.loans:
            out[l.delinquency_status] = out.get(l.delinquency_status, 0.0) + l.current_balance
        return {k: round(v, 2) for k, v in out.items()}


def generate_loan_pool(n_loans: int = 2500, target_pool_balance: float = 150_000_000) -> LoanPool:
    """
    Builds a synthetic pool sized to roughly target_pool_balance, split
    across the four asset classes with realistic coupon and delinquency
    profiles.
    """
    # Rough mix: prime auto is the biggest sleeve, equipment the smallest
    class_weights = {
        "Prime Auto": 0.40,
        "Non-Prime Auto": 0.25,
        "Consumer Installment": 0.20,
        "Equipment Finance": 0.15,
    }

    loans = []
    for loan_id in range(1, n_loans + 1):
        asset_class = random.choices(
            list(class_weights.keys()), weights=list(class_weights.values())
        )[0]

        original_balance = round(random.uniform(8_000, 45_000), 2) if "Auto" in asset_class \
            else round(random.uniform(2_000, 25_000), 2) if asset_class == "Consumer Installment" \
            else round(random.uniform(15_000, 120_000), 2)  # Equipment Finance

        # current balance is a partially-amortized fraction of original
        paydown_fraction = random.uniform(0.0, 0.6)
        current_balance = round(original_balance * (1 - paydown_fraction), 2)

        coupon_lo, coupon_hi = COUPON_RANGES[asset_class]
        coupon_rate = round(random.uniform(coupon_lo, coupon_hi), 4)

        remaining_term = random.randint(6, 60)

        status = random.choices(DELINQUENCY_STATUSES, weights=DELINQUENCY_DIST[asset_class])[0]

        loans.append(Loan(
            loan_id=loan_id,
            asset_class=asset_class,
            original_balance=original_balance,
            current_balance=current_balance,
            coupon_rate=coupon_rate,
            remaining_term_months=remaining_term,
            delinquency_status=status,
        ))

    pool = LoanPool(loans=loans)

    # Scale the pool up/down uniformly to land near the target balance,
    # since loan-count-driven generation won't hit it exactly
    scale = target_pool_balance / pool.total_balance if pool.total_balance else 1.0
    for l in pool.loans:
        l.original_balance = round(l.original_balance * scale, 2)
        l.current_balance = round(l.current_balance * scale, 2)

    return pool
