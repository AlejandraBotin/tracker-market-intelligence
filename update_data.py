"""Daily data update (run by GitHub Actions, cron, or by hand).

    python update_data.py            # incremental: last 14 days of every source
    python update_data.py --full     # first run: ~13 months of history
    python update_data.py --profiles # also re-download the PVGIS solar profiles
    python update_data.py --model-history   # one-off: older daily prices to train the forecast
    python update_data.py --models-only     # only retrain the forecasts and clusters

The forecasts and clusters are trained at the end and saved in data/models.pkl, so the deployed
app does not have to train them.
"""
import argparse
import os
import sys

from src.store import build_model_history, update_all

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="download the full history")
    parser.add_argument("--profiles", action="store_true", help="refresh PVGIS solar profiles")
    parser.add_argument("--markets", nargs="*", help="only these market codes, e.g. ES US")
    parser.add_argument("--model-history", action="store_true",
                        help="download older daily prices and weather to train the forecast")
    parser.add_argument("--models-only", action="store_true", help="only retrain the forecasts and clusters")
    args = parser.parse_args()

    if args.model_history:
        build_model_history(args.markets)
        sys.exit(0)

    failed, log = [], []
    if not args.models_only:
        log = update_all(full=args.full, markets=args.markets, with_profiles=args.profiles)
        failed = [e["source"] for e in log if e["status"] != "ok"]
        print(f"Done. {len(log) - len(failed)} sources ok, {len(failed)} failed {failed or ''}")

    os.environ["ENABLE_SCHEDULER"] = "0"
    import app
    from src.course_tabs import precompute_all
    from src.store import save_models

    app.DATA.models = {}
    save_models(precompute_all(app.DATA))
    print("Models trained and saved in data/models.pkl")
    sys.exit(1 if log and len(failed) == len(log) else 0)
