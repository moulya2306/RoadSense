import re
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.exceptions import InconsistentVersionWarning

MODEL = "RoadSense_Frequency_RF_Candidate.pkl"
NAMES = "RoadSense_Frequency_Feature_Names.pkl"
AXES = ("ax", "ay", "az", "gx", "gy", "gz")
METRICS = (
    "dominant_frequency",
    "spectral_centroid",
    "spectral_energy",
    "spectral_entropy",
)


def features(samples):
    x = np.asarray(samples, dtype=np.float64)
    if x.shape != (100, 6) or not np.isfinite(x).all():
        raise ValueError("Expected 100 finite six-axis readings")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        centered = x - x.mean(axis=0)
        centered[:, np.ptp(x, axis=0) == 0] = 0
        fft = np.fft.rfft(centered, axis=0)[1:]
        freq = np.fft.rfftfreq(100, d=1 / 100)[1:]
        power = np.abs(fft) ** 2
        energy = power.sum(axis=0)
        p = np.divide(power, energy, out=np.zeros_like(power), where=energy > 0)
        dominant = np.where(energy > 0, freq[power.argmax(axis=0)], 0)
        centroid = freq @ p
        entropy = -(p * np.log2(p, where=p > 0, out=np.zeros_like(p))).sum(axis=0)
        return np.column_stack((dominant, centroid, energy, entropy)).ravel()


def normalize(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def permutation(names):
    lookup = {}
    for i, axis in enumerate(AXES):
        prefixes = (
            ("a", "acc", "accel", "accelerometer", "acceleration")
            if i < 3
            else ("g", "gyro", "gyroscope", "angularvelocity")
        )
        for j, aliases in enumerate(
            (
                (
                    "dominantfrequency",
                    "dominantfreq",
                    "domfreq",
                    "domfrequency",
                    "peakfreq",
                ),
                ("spectralcentroid", "centroid", "speccentroid"),
                ("spectralenergy", "energy", "specenergy"),
                ("spectralentropy", "entropy", "specentropy"),
            )
        ):
            for prefix in prefixes:
                for metric in aliases:
                    channel = prefix + axis[1]
                    for key in (channel + metric, metric + channel):
                        lookup[key] = 4 * i + j
    order = [lookup.get(normalize(name), -1) for name in names]
    if sorted(order) != list(range(24)):
        raise ValueError(f"Expected 24 unique recognized FFT features, got {names}")
    return order


class Predictor:
    def __init__(self, directory: Path):
        with warnings.catch_warnings():
            warnings.simplefilter("error", InconsistentVersionWarning)
            self.names = list(joblib.load(directory / NAMES))
            self.order = permutation(self.names)
            self.model = joblib.load(directory / MODEL)
        if (
            self.model.n_features_in_ != 24
            or list(getattr(self.model, "feature_names_in_", self.names)) != self.names
        ):
            raise ValueError("Model columns disagree with saved features")
        classes = [str(c).upper().replace(" ", "_") for c in self.model.classes_]
        for negative, positive in (
            ("0", "1"),
            ("0.0", "1.0"),
            ("FALSE", "TRUE"),
            ("NOT_POTHOLE", "POTHOLE"),
            ("NON_POTHOLE", "POTHOLE"),
        ):
            if sorted(classes) == sorted([negative, positive]):
                self.positive = classes.index(positive)
                break
        else:
            raise ValueError(f"Unsupported class labels {classes}")
        self.predict(np.zeros((100, 6)))

    def predict(self, samples):
        row = features(samples)[self.order].reshape(1, 24)
        if hasattr(self.model, "feature_names_in_"):
            row = pd.DataFrame(row, columns=self.names)
        probabilities = np.asarray(self.model.predict_proba(row)[0], dtype=float)
        if (
            probabilities.shape != (2,)
            or not np.all((probabilities >= 0) & (probabilities <= 1))
            or not np.isclose(probabilities.sum(), 1)
        ):
            raise RuntimeError("Invalid classifier probabilities")
        # RandomForestClassifier.predict uses the first maximum in classes_ order.
        return {
            "prediction": "POTHOLE"
            if probabilities.argmax() == self.positive
            else "NOT_POTHOLE",
            "pothole_probability": float(probabilities[self.positive]),
            "not_pothole_probability": float(probabilities[1 - self.positive]),
        }
