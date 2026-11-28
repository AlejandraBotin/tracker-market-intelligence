"""Daily data update (run by GitHub Actions, cron, or by hand).

    python update_data.py            # incremental: last 14 days of every source
    python update_data.py --full     # first run: ~13 months of history
    python update_data.py --profiles # also re-download the PVGIS solar profiles
    python update_data.py --model-history   # one-off: older daily prices to train the forecast
"""
import argparse
import sys

from src.store import build_model_history, update_all

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="download the full history")
    parser.add_argument("--profiles", action="store_true", help="refresh PVGIS solar profiles")
    parser.add_argument("--markets", nargs="*", help="only these market codes, e.g. ES US")
    parser.add_argument("--model-history", action="store_true",
                        help="download older daily prices and weather to train the forecast")
    args = parser.parse_args()

    if args.model_history:
        build_model_history(args.markets)
        sys.exit(0)

    log = update_all(full=args.full, markets=args.markets, with_profiles=args.profiles)
    failed = [e["source"] for e in log if e["status"] != "ok"]
    print(f"Done. {len(log) - len(failed)} sources ok, {len(failed)} failed {failed or ''}")
    sys.exit(1 if len(failed) == len(log) else 0)  # only fail the job if *everything* failed
