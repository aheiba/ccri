"""Apply exported standardized logistic coefficients to a new completed query batch.

Usage: python scripts/predict.py --models RUN/analysis/models.json
       --features OTHER_RUN/features.csv --output predictions.csv
No fitting occurs here; input column order is taken from the frozen model file.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    models = json.loads(args.models.read_text(encoding="utf-8"))
    features = pd.read_csv(args.features)
    result = features[["response_id", "question_id"]].copy()
    for name, model in models.items():
        values = features[model["features"]].to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError("Features must be finite")
        z = (values - np.asarray(model["scaler_mean"])) / np.asarray(model["scaler_scale"])
        result[name] = expit(z @ np.asarray(model["coefficient"]) + model["intercept"])
    result.to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
