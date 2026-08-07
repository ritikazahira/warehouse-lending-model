"""
Builds a chart comparing the baseline and stress scenarios: facility
balance and borrowing base over the 12-month simulation. Run after
main.py has generated data/baseline_simulation.csv and
data/stress_simulation.csv.
"""

import csv
import os

import matplotlib.pyplot as plt

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DOCS_DIR = os.path.join(os.path.dirname(__file__), "..", "docs")


def load_csv(filename):
    path = os.path.join(DATA_DIR, filename)
    months, facility_balance, borrowing_base = [], [], []
    with open(path) as f:
        for row in csv.DictReader(f):
            months.append(int(row["month"]))
            facility_balance.append(float(row["facility_balance_end"]))
            borrowing_base.append(float(row["borrowing_base"]))
    return months, facility_balance, borrowing_base


if __name__ == "__main__":
    os.makedirs(DOCS_DIR, exist_ok=True)

    b_months, b_facility, b_bb = load_csv("baseline_simulation.csv")
    s_months, s_facility, s_bb = load_csv("stress_simulation.csv")

    fig, ax = plt.subplots(figsize=(9, 5.5))

    ax.plot(b_months, b_facility, label="Facility balance (baseline)", color="#1f6feb", linewidth=2)
    ax.plot(b_months, b_bb, label="Borrowing base (baseline)", color="#1f6feb", linewidth=2, linestyle="--")
    ax.plot(s_months, s_facility, label="Facility balance (stress)", color="#d1242f", linewidth=2)
    ax.plot(s_months, s_bb, label="Borrowing base (stress)", color="#d1242f", linewidth=2, linestyle="--")

    ax.axvline(x=6, color="gray", linestyle=":", linewidth=1)
    ax.text(6.1, ax.get_ylim()[1] * 0.95, "15% collateral shock applied", fontsize=8, color="gray")

    ax.set_xlabel("Month")
    ax.set_ylabel("USD")
    ax.set_title("Warehouse Facility: Balance vs. Borrowing Base, Baseline vs. Stress")
    ax.legend(loc="lower left", fontsize=8)
    ax.grid(alpha=0.3)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"${x/1e6:.0f}M"))

    fig.tight_layout()
    out_path = os.path.join(DOCS_DIR, "baseline_vs_stress.png")
    fig.savefig(out_path, dpi=150)
    print(f"saved chart -> docs/baseline_vs_stress.png")
