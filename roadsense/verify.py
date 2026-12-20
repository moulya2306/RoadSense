"""Compare a reference window against the original training features."""

import argparse
import json
import os
from pathlib import Path

import numpy as np

from .inference import Predictor, features


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument(
        "--models", type=Path, default=os.getenv("ROADSENSE_MODEL_DIR", "models")
    )
    args = parser.parse_args()
    model = Predictor(args.models)
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    expected = np.asarray(reference["expected"], dtype=float)
    if expected.shape != (24,) or not np.isfinite(expected).all():
        parser.error("expected must contain 24 finite numbers in saved column order")
    actual = features(reference["samples"])[model.order]
    np.testing.assert_allclose(actual, expected, rtol=1e-7, atol=1e-10)
    print("All 24 features match within tolerance.")
    print(model.predict(reference["samples"]))


if __name__ == "__main__":
    main()
