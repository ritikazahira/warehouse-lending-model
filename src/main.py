"""
Runs the warehouse facility model end to end:

1. Generates a synthetic loan pool.
2. Calculates the initial borrowing base and sizes the facility draw
   at 90% of it (a typical advance cushion a warehouse lender leaves).
3. Runs a 12-month baseline simulation.
4. Runs a stress simulation with a collateral value shock applied at
   month 6, to show what happens to availability and the waterfall
   when collateral values decline.
5. Writes period-by-period results to data/ as CSVs and prints a
   summary to the console.
"""

import copy
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from loan_pool import generate_loan_pool
from borrowing_base import calculate_borrowing_base
from facility import run_simulation, SimulationResult

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
N_MONTHS = 12
STRESS_SHOCK_PCT = -0.15   # 15% collateral value markdown
STRESS_SHOCK_MONTH = 6


def write_simulation_csv(sim: SimulationResult, filename: str):
    path = os.path.join(DATA_DIR, filename)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "month", "collections", "senior_interest_paid", "servicing_fee_paid",
            "principal_paydown_paid", "reserve_funding_paid", "residual_to_equity",
            "shortfall", "facility_balance_end", "reserve_balance_end",
            "borrowing_base", "availability", "in_compliance",
        ])
        for period, bb in zip(sim.periods, sim.borrowing_base_history):
            steps_by_label = {s.label: s.amount for s in period.steps}
            writer.writerow([
                period.period,
                period.collections,
                steps_by_label.get("Senior facility interest", 0),
                steps_by_label.get("Servicing fee", 0),
                steps_by_label.get("Mandatory principal paydown", 0),
                steps_by_label.get("Reserve account funding", 0),
                period.residual_to_equity,
                period.shortfall,
                period.facility_balance_end,
                period.reserve_balance_end,
                bb.borrowing_base,
                bb.availability,
                bb.is_in_compliance,
            ])
    print(f"wrote {len(sim.periods)} periods -> data/{filename}")


def print_summary(label: str, sim: SimulationResult):
    print(f"\n--- {label} ---")
    breaches = [p.period for p, bb in zip(sim.periods, sim.borrowing_base_history) if not bb.is_in_compliance]
    total_paydown = sum(s.amount for p in sim.periods for s in p.steps if s.label == "Mandatory principal paydown")
    total_residual = sum(p.residual_to_equity for p in sim.periods)
    final_facility_balance = sim.periods[-1].facility_balance_end
    final_borrowing_base = sim.borrowing_base_history[-1].borrowing_base

    print(f"Months with a borrowing-base shortfall (cured same-period via mandatory paydown): {breaches if breaches else 'none'}")
    print(f"Total mandatory principal paydown over period: ${total_paydown:,.2f}")
    print(f"Total residual released to equity: ${total_residual:,.2f}")
    print(f"Final facility balance: ${final_facility_balance:,.2f}")
    print(f"Final borrowing base: ${final_borrowing_base:,.2f}")


if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)

    # --- Baseline scenario ---
    pool = generate_loan_pool(n_loans=2500, target_pool_balance=150_000_000)
    initial_bb = calculate_borrowing_base(pool=pool, facility_balance=0.0)
    initial_draw = round(initial_bb.borrowing_base * 0.80, 2)

    print(f"Initial pool balance: ${pool.total_balance:,.2f}")
    print(f"Initial borrowing base: ${initial_bb.borrowing_base:,.2f}")
    print(f"Initial facility draw (80% of BB): ${initial_draw:,.2f}")
    print(f"Balance by asset class: {pool.balance_by_asset_class()}")
    print(f"Balance by delinquency: {pool.balance_by_delinquency()}")

    baseline_pool = copy.deepcopy(pool)
    baseline_sim = run_simulation(
        pool=baseline_pool,
        n_months=N_MONTHS,
        initial_facility_balance=initial_draw,
    )
    write_simulation_csv(baseline_sim, "baseline_simulation.csv")
    print_summary("Baseline (no shock)", baseline_sim)

    # --- Stress scenario: collateral value shock at month 6 ---
    stress_pool = copy.deepcopy(pool)
    stress_sim = run_simulation(
        pool=stress_pool,
        n_months=N_MONTHS,
        initial_facility_balance=initial_draw,
        market_value_shock_schedule={STRESS_SHOCK_MONTH: STRESS_SHOCK_PCT},
    )
    write_simulation_csv(stress_sim, "stress_simulation.csv")
    print_summary(f"Stress ({STRESS_SHOCK_PCT:.0%} collateral shock at month {STRESS_SHOCK_MONTH})", stress_sim)
