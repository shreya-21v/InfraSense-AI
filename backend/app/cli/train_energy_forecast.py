"""Train the research energy model offline; never run during API startup."""

import argparse
import json
from pathlib import Path

from app.services.energy_forecasting import DEFAULT_MODEL_PATH, PROJECT_ROOT, train_bdg2_model


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the BDG2 academic energy forecast prototype.")
    parser.add_argument(
        "--metadata",
        type=Path,
        default=PROJECT_ROOT / "data" / "external" / "bdg2" / "metadata.csv",
    )
    parser.add_argument(
        "--electricity",
        type=Path,
        default=PROJECT_ROOT / "data" / "external" / "bdg2" / "electricity_cleaned.csv",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_MODEL_PATH)
    args = parser.parse_args()
    result = train_bdg2_model(args.metadata, args.electricity, args.output)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
