import argparse
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.runner import run_case, save_record
from evalkit.smoke import run_smoke


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case_id")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--models", default="config/models.local.json")
    p.add_argument("--model", default="candidate-a")
    p.add_argument("--judge", default="judge")
    args = p.parse_args()
    if args.offline:
        record = run_smoke(args.case_id)
    else:
        model_path = Path(args.models)
        if not model_path.is_absolute(): model_path = ROOT / model_path
        models = json.loads(model_path.read_text())["models"]
        record = run_case(args.case_id, models[args.model], models.get(args.judge))
    location = save_record(record, args.model if not args.offline else "offline-smoke")
    print(json.dumps({"case_id": args.case_id, "verdict": record["verdict"], "mode": record["mode"], "trace_file": location, "cost": record["cost"], "ttft_ms": None}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
