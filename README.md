# Warehouse Lending & Collateral Risk Model

A Python model of a warehouse lending facility: a synthetic pool of
consumer and equipment loans gets pledged as collateral, a lender
advances against a borrowing base calculated from that pool, and a
monthly cash flow waterfall pays down interest, fees, and mandatory
principal before releasing any residual cash to equity. Includes a
stress scenario showing what happens to availability and the waterfall
when collateral values decline.

## Why this project

I work in investment operations at Goldman Sachs and I'm building toward
funding/risk-adjacent roles (asset-based finance, repo, collateral
management). This project is meant to demonstrate the mechanics those
roles actually touch: advance rates, haircuts, eligibility criteria,
borrowing base compliance, and waterfall payment priority, not just a
toy interest calculator.

## How a warehouse facility works (the mechanics this models)

A warehouse facility is short-term financing secured by a revolving pool
of loans (auto loans, consumer installment loans, equipment loans, etc.)
that a lender pledges as collateral, typically before those loans get
securitized or sold. The lender doesn't advance the full value of the
pool:

1. **Advance rates** are set per asset class, reflecting how risky that
   collateral is. Prime auto loans get a higher advance rate than
   non-prime or consumer installment loans.
2. **Eligibility criteria** exclude collateral that's fallen too far
   delinquent. A loan that's 60+ days past due doesn't count toward the
   borrowing base at all, even though it's still technically pledged.
3. **Concentration limits** cap how much of the borrowing base any single
   asset class can represent, so the facility isn't over-reliant on one
   collateral type.
4. **The borrowing base test** runs every period: if the facility balance
   (what's actually drawn) exceeds the borrowing base (what the pledged
   collateral currently supports), the facility is required to pay down
   principal to cure the shortfall. This is a normal, expected mechanic,
   not a default, and it's what the waterfall's "mandatory principal
   paydown" step models.
5. **The cash flow waterfall** pays collections out in strict priority:
   senior interest first, then servicing fees, then the mandatory
   paydown, then reserve account funding, and only what's left goes to
   equity.

## Project structure

```
src/
  loan_pool.py       Synthetic collateral pool generator
  pool_aging.py       Amortizes balances and migrates delinquency month to month
  borrowing_base.py   Advance rates, eligibility, concentration limits, BB calc
  waterfall.py         Monthly cash flow waterfall
  facility.py           Multi-month simulation loop tying the above together
  main.py                Runs baseline + stress scenarios, writes CSVs
  make_chart.py       Builds the baseline-vs-stress comparison chart
tests/
  test_model.py        Unit tests on the core borrowing base and waterfall logic
data/                  Generated CSV output (not checked in until you run main.py)
docs/
  baseline_vs_stress.png
```

## The model

**Collateral pool**: ~2,500 loans across four asset classes (Prime Auto,
Non-Prime Auto, Consumer Installment, Equipment Finance), sized to a
~$150M pool. Each loan has a coupon rate, remaining term, and
delinquency status, with realistic delinquency distributions that differ
by asset class (prime auto is cleaner than non-prime).

**Amortization**: standard level-payment (mortgage-style) amortization,
not straight-line, so principal paydown starts slow and accelerates,
matching how installment loans actually behave.

**Delinquency migration**: each month, loans move through a simple Markov
chain (current to 30 to 60 to 90+ to default, with some probability of
curing back), so the pool's composition drifts realistically over the
simulation instead of staying static.

**Borrowing base**:

| Asset class | Base advance rate |
|---|---|
| Prime Auto | 87% |
| Non-Prime Auto | 78% |
| Consumer Installment | 72% |
| Equipment Finance | 75% |

A 30-day-delinquent loan gets a 70% haircut on its advance rate. A
60-day+ delinquent or defaulted loan is fully ineligible. No single asset
class may represent more than 50% of the gross borrowing base; any
excess gets haircut off entirely.

**Waterfall priority** (monthly):
1. Senior facility interest
2. Servicing fee (75 bps annualized on pool balance)
3. Mandatory principal paydown (only what the borrowing base test requires)
4. Reserve account funding, up to 2% of the facility balance
5. Residual to equity

**Stress scenario**: a 15% uniform collateral value markdown applied at
month 6, held constant through month 12. This is a simplified proxy for
a broader market value decline; it isn't paired with a delinquency shock
in this version, so the numbers isolate the pure valuation effect.

## Running it

```bash
pip install -r requirements.txt
python3 src/main.py         # runs baseline + stress simulations, writes data/*.csv
python3 src/make_chart.py   # builds docs/baseline_vs_stress.png
python3 -m pytest tests/ -v # runs the unit test suite (7 tests)
```

## Results (baseline vs. stress)

12-month simulation, $150M initial pool, facility drawn at 80% of the
initial $114.8M borrowing base ($91.8M initial draw):

| | Baseline | Stress (-15% at month 6) |
|---|---|---|
| Months with a borrowing-base shortfall | 5-12 | 6-12 |
| Total mandatory principal paydown | $31.4M | $36.0M |
| Total residual released to equity | $33.9M | $30.0M |
| Final facility balance | $60.4M | $55.9M |
| Final borrowing base | $60.4M | $51.2M |

Even in the baseline (no shock) case, the borrowing base test starts
requiring mandatory paydowns around month 5. That's not a bug, it's the
pool's natural amortization and delinquency drift outpacing the
facility's contractual paydown, which is exactly the dynamic a warehouse
lender's borrowing base test exists to catch and cure automatically. The
stress scenario shows the same dynamic happening earlier and more
severely, with less cash flowing to equity as more of it gets redirected
to curing the shortfall.

![Baseline vs stress](docs/baseline_vs_stress.png)

## Notes and simplifications

- Single senior tranche, no subordination structure; real ABF warehouse
  facilities sometimes have multiple tranches with different advance
  rates and priorities.
- No new originations flow into the pool during the simulation; it's a
  static, amortizing pool rather than a revolving one. A real warehouse
  facility usually has loans flowing in and out continuously.
- The delinquency Markov transition probabilities are illustrative, not
  calibrated to any real portfolio's historical performance.
- All figures are synthetic and not tied to any real fund, lender, or
  borrower.
