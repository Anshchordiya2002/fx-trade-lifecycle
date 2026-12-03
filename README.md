# FX Forward Trade Lifecycle & Controls

A Python model of the lifecycle of FX forward hedges, from order capture to settlement, with an automated control at every hand-off between systems. It runs a synthetic week of currency overlay hedges, injects realistic operational errors, and reports straight-through processing (STP) and every exception by stage.

Most operational risk in FX lives at the hand-offs between systems, not inside any one of them. This project makes those hand-offs and their controls explicit and testable.

## Lifecycle and controls

| Stage | Systems involved (generic) | Control | Operational risk it catches |
|---|---|---|---|
| **1. Order capture** | Order management system, client static data | **OC1** order complete · **OC2** valid pair, side, tenor, instruction · **OC3** known client · **OC4** ticket-size limit | Incomplete instructions, fat-finger notionals, trading for unknown accounts |
| **2. Pre-trade** | Credit engine, market data | **PT1** credit limit on potential future exposure | Counterparty exposure beyond approved limits |
| **3. Execution** | Execution venue or liquidity providers, benchmark feed | **EX1** executed rate vs covered-interest-parity forward · **EX2** order timing (fix cut-off, stale orders) · **EX3** fix orders filled at the 4pm fix | Off-market fills, missed benchmarks, execution outside the client's instruction |
| **4. Booking & confirmation** | Booking system, confirmation matching | **CF1** booking matches execution · **CF2** counterparty confirmation matches · **CF3** confirmation received by cut-off | Booking errors, unmatched or unconfirmed trades, disputes |
| **5. Settlement** | Settlement system, SSI database, CLS, correspondent banks | **ST1** value date per market convention and holiday calendars · **ST2** settlement instructions match static data · **ST3** CLS vs bilateral routing | Failed settlement, misdirected payments, principal (Herstatt) risk |

Trades that fail order capture or the credit check are **blocked** and never executed, so they do not consume credit limit. Trades that fail a later control are **executed with exceptions** and need investigation before settlement.

## System dependencies

```mermaid
flowchart LR
  C[Client hedge instruction] --> OMS[Order management system]
  SD[(Client static data<br/>limits, SSIs)] --> OMS
  OMS --> CR[Pre-trade credit engine]
  SD --> CR
  MD[(Market data<br/>spot, deposit rates, 4pm fix)] --> CR
  CR --> EX[Execution venue /<br/>liquidity providers]
  MD --> EX
  EX --> BK[Trade booking]
  BK --> CM[Confirmation matching]
  CP[Counterparty confirmation] --> CM
  CM --> ST[Settlement system]
  SD --> ST
  CAL[(Holiday calendars)] --> ST
  ST --> CLS[CLS]
  ST --> NOS[Correspondent banks<br/>bilateral settlement]
```

A failure in any upstream dependency surfaces as a break downstream. A stale static-data SSI, for example, only shows up at settlement (ST2), and a wrong value date can pass confirmation matching when both sides booked the same wrong date, so it is caught separately at ST1.

## Quick start

No third-party dependencies; Python 3.9+.

```bash
python3 -m fx_lifecycle                  # 50 trades with 15 injected faults
python3 -m fx_lifecycle --clean          # same book, no faults
python3 -m fx_lifecycle --trades 500 --seed 1
```

Reports are written to `out/trades.csv` (one row per trade: value dates, model forward, forward points, executed rate, settlement route, status) and `out/exceptions.csv` (one row per break).

## Sample output

```text
FX forward trade lifecycle: 50 trades, 14 Sep to 18 Sep 2026 (illustrative data)

Straight-through processing: 35/50 (70%)
Blocked before execution:    5
Executed with exceptions:    10

Stage                         HIGH  MEDIUM   LOW
1 Order capture                  4       0     0
2 Pre-trade                      1       0     0
3 Execution                      4       0     0
4 Booking & confirmation         5       0     0
5 Settlement                     2       0     6

Controls fired:
  CF1  Booking matches execution     1
  CF2  Confirmation matched          3
  CF3  Confirmation by cut-off       1
  EX1  Price vs model forward        1
  EX2  Order timing                  2
  EX3  Fix order filled at fix       1
  OC1  Order complete                1
  OC2  Valid instrument              1
  OC3  Known client                  1
  OC4  Ticket size limit             1
  PT1  Credit limit (PFE)            1
  ST1  Value date per convention     1
  ST2  SSI matches static data       1
  ST3  Settlement routing            6

Settlement routing: CLS 39, bilateral 6
Injected faults caught by their intended control: 15/15
```

The six LOW settlement flags are USD/TRY trades: TRY is not a CLS currency, so they settle bilaterally. That is flagged as a risk, not counted as a break.

## Methodology

- **Value dates.** Spot is T+2 (T+1 for USD/CAD and USD/TRY), counting days that are business days in both currencies. Forward value dates add the tenor to the spot date and apply the modified following convention.
- **Forward pricing.** Covered interest parity: `F = S × (1 + r_quote × d / basis_quote) / (1 + r_base × d / basis_base)`, with ACT/360 or ACT/365 by currency.
- **Credit exposure.** Potential future exposure at 95% confidence: `notional_USD × annual vol × 1.645 × √(tenor / 12)`, accumulated per client across the week.
- **Benchmark execution.** Fix orders must arrive before a 15:45 cut-off and fill at the 4pm fix within 0.5 bps. Risk-transfer orders must execute within 30 minutes.

## Tests

```bash
python3 -m pip install pytest && python3 -m pytest -q
```

28 tests covering:

- a clean book of 200 trades is 100% straight-through, with no false positives
- each of the 15 fault types is caught by its intended control, without flagging any other trade
- value dates across weekends, Japanese holidays, US Thanksgiving and month-end
- covered interest parity pricing, pip conventions and PFE scaling

## Limitations

- All market and static data is **illustrative**: round, internally consistent numbers, not live or historical rates. Holiday calendars are a partial subset for Sep 2026 – Jan 2027.
- Simplified conventions: no end-of-month rule, no special USD T+1 holiday rule, and no non-deliverable forwards.
- A single market data snapshot is used for the whole week.
- This is a model of controls, not a production order management or settlement system.

## Author

Ansh Chordiya · [github.com/anshchordiya2002](https://github.com/anshchordiya2002)
