"""Command line wrapper for ccri.convert.

    python scripts/convert_civic_questions.py --csv data/external/civicactions/questions.csv \
        --dataset-dir data-civic
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ccri.convert import convert  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert the authored question table into the dataset schema")
    parser.add_argument("--csv", type=Path, required=True, help="One row per wording")
    parser.add_argument("--dataset-dir", type=Path, default=Path("data-civic"))
    parser.add_argument("--force", action="store_true", help="Overwrite an existing questions.json")
    args = parser.parse_args()
    try:
        summary = convert(args.csv, args.dataset_dir, force=args.force)
    except (FileExistsError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))
    if summary["review_slots_to_fill"]:
        print(f"Two independent reviewers must fill {summary['review_slots_to_fill']} slots "
              f"before a real run.", file=sys.stderr)


if __name__ == "__main__":
    main()
