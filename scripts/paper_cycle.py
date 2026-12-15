#!/usr/bin/env python3
"""Run one forward-only Sortino Funding public-data paper cycle."""
from __future__ import annotations
import argparse, json, os, sys, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sortino_funding.paper import run_cycle

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-data-dir", type=Path, default=Path("../market-data"))
    parser.add_argument("--paper-state-dir", type=Path, default=Path("../paper-state"))
    parser.add_argument("--report-dir", type=Path, default=Path("."))
    parser.add_argument("--event-name", default=os.environ.get("GITHUB_EVENT_NAME", "manual"))
    parser.add_argument(
        "--allow-manual-daily-decision", action="store_true",
        help="Permit a daily rebalance on this push only when the one-time authorization marker is present.",
    )
    parser.add_argument(
        "--funding-coverage-audit-only", action="store_true",
        help="Refresh the full Sortino-ready funding coverage without changing paper positions or paper account state.",
    )
    args = parser.parse_args()
    try:
        result = run_cycle(
            market_data_dir=args.market_data_dir,
            paper_state_dir=args.paper_state_dir,
            report_dir=args.report_dir,
            event_name=args.event_name,
            allow_manual_daily_decision=args.allow_manual_daily_decision,
            funding_coverage_audit_only=args.funding_coverage_audit_only,
        )
        output = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
        args.report_dir.mkdir(parents=True, exist_ok=True)
        (args.report_dir / "PAPER_CYCLE_RESULT.json").write_text(output + "\n", encoding="utf-8")
        print(output, flush=True)
        return 0
    except Exception as exc:
        failure = {"status": "ERROR", "error_type": type(exc).__name__, "error": str(exc)[:1_000]}
        try:
            args.report_dir.mkdir(parents=True, exist_ok=True)
            (args.report_dir / "PAPER_CYCLE_RESULT.json").write_text(json.dumps(failure, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass
        print(json.dumps(failure, indent=2), file=sys.stderr, flush=True)
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
