import argparse
from pathlib import Path

from .lifecycle import run, summary, write_reports
from .sample import generate


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a synthetic week of FX forward hedges through the trade lifecycle.")
    parser.add_argument("--trades", type=int, default=50)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--clean", action="store_true", help="do not inject operational faults")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()

    results, breaks = run(generate(args.trades, args.seed, inject_faults=not args.clean))
    write_reports(results, breaks, args.out)
    print(summary(results, breaks))
    print(f"\nReports: {args.out / 'trades.csv'}, {args.out / 'exceptions.csv'}")


if __name__ == "__main__":
    main()
