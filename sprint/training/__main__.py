"""Train one closed-set acoustic head from the completed Session 04A fit cache."""

import argparse
from pathlib import Path

from .artifacts import export_head
from .features import train_from_cache
from .heads import WIDTHS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, required=True, help="Completed Session 04A fit cache.")
    parser.add_argument("--session03", type=Path, required=True, help="Verified full Session 03 results ZIP.")
    parser.add_argument("--dataset", choices=WIDTHS, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory for the model and report.")
    parser.add_argument("--labels", type=Path, help="Override the BirdNET vocabulary CSV bundled with the cache.")
    args = parser.parse_args()
    try:
        head, report, provenance = train_from_cache(args.features, args.dataset, args.session03, args.labels)
        path = export_head(args.output, head, report, provenance)
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")
    print(f"{args.dataset} model and validation report written to {path}")


if __name__ == "__main__":
    main()
