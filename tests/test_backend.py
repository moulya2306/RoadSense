import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient

from roadsense.inference import AXES, METRICS, MODEL, NAMES, features, permutation
from roadsense.main import create_app


def test_dashboard_without_model(tmp_path):
    app = create_app(tmp_path, tmp_path / "test.sqlite3")
    with TestClient(app) as client:
        assert "RoadSense" in client.get("/").text
        for asset in ("/app.js", "/style.css"):
            assert client.get(asset).status_code == 200
        assert client.get("/api/telemetry").json() is None
        for count in (80, 30):
            response = client.post(
                "/api/telemetry", json={"device_id": "esp", "samples": ROWS[:count]}
            )
            assert response.json()["accepted"] == count
        assert (
            client.post(
                "/api/telemetry", json={"device_id": "esp", "samples": [[1]]}
            ).status_code
            == 422
        )
    with TestClient(app) as client:
        assert client.get("/api/telemetry").json()["samples"] == ROWS
        assert client.get("/api/statistics").json()["predictions"] == 0


ROWS = [[0, 1, 2, 3, 4, 5]] * 100
COLUMNS = [f"{axis}_{metric}" for axis in AXES for metric in METRICS][::-1]


class Stub:
    n_features_in_ = 24
    feature_names_in_ = COLUMNS
    classes_ = (1, 0)

    def predict_proba(self, frame):
        assert list(frame.columns) == COLUMNS
        self.last = frame
        return [[0.8, 0.2]]


@pytest.fixture
def app(tmp_path):
    joblib.dump(Stub(), tmp_path / MODEL)
    joblib.dump(COLUMNS, tmp_path / NAMES)
    return create_app(tmp_path, tmp_path / "test.sqlite3")


def test_fft():
    t = np.arange(100) / 100
    signals = np.sin(2 * np.pi * t[:, None] * np.arange(1, 7)) + 9
    values = features(signals).reshape(6, 4)
    np.testing.assert_allclose(values[:, 0], np.arange(1, 7))
    np.testing.assert_allclose(values[:, 1], np.arange(1, 7))
    np.testing.assert_allclose(values[:, 2], 2500)
    np.testing.assert_allclose(values[:, 3], 0, atol=1e-12)
    signals[:, 0] += 2 * np.sin(2 * np.pi * 6 * t)
    np.testing.assert_allclose(features(signals)[:4], [6, 5, 12500, 0.7219280948873623])
    assert not features(ROWS).any()


def test_order_and_storage(app):
    with TestClient(app) as c:
        assert c.get("/health").json()["model_loaded"]
        rows = np.random.default_rng(7).normal(size=(100, 6)).tolist()
        r = c.post("/api/predict", json={"samples": rows})
        assert r.status_code == 200
        result = r.json()
        assert result["prediction"] == "POTHOLE"
        assert result["pothole_probability"] == 0.8
        assert result["not_pothole_probability"] == 0.2
        assert result["latitude"] is result["longitude"] is None
        np.testing.assert_array_equal(
            app.state.predictor.model.last.values[0], features(rows)[::-1]
        )
        assert c.get("/api/history").json() == [result]
        assert c.get("/api/statistics").json() == {
            "predictions": 1,
            "pothole_detections": 1,
        }


def test_devices_and_restart(app):
    def send(device, n):
        return c.post(
            "/api/sensor-data",
            json={
                "device_id": device,
                "samples": ROWS[:1] * n,
                "latitude": 0,
                "longitude": 0,
            },
        ).json()

    with TestClient(app) as c:
        assert send("a", 60) == {"buffered_samples": 60, "results": []}
        assert send("b", 50)["buffered_samples"] == 50
    with TestClient(app) as c:
        data = send("a", 145)
        assert data["buffered_samples"] == 5
        assert len(data["results"]) == 2
        assert data["results"][0]["latitude"] == 0
        assert send("b", 50)["buffered_samples"] == 0
        assert c.get("/api/history?limit=1&offset=1").json()[0]["id"] == 2


def test_rollback(app, monkeypatch):
    with TestClient(app) as c:

        def send(n):
            return c.post(
                "/api/sensor-data", json={"device_id": "esp", "samples": ROWS[:1] * n}
            )

        send(50)
        with monkeypatch.context() as patch:
            patch.setattr(
                app.state.predictor.model, "predict_proba", lambda x: [[2, -1]]
            )
            assert send(50).status_code == 500
        assert send(50).json()["results"][0]["id"] == 1


def test_unavailable(tmp_path):
    with TestClient(create_app(tmp_path, tmp_path / "test.sqlite3")) as c:
        assert not c.get("/health").json()["model_loaded"]
        assert c.post("/api/predict", json={"samples": ROWS}).status_code == 503
        assert c.get("/api/history").json() == []
    with pytest.raises(ValueError):
        permutation(["ax_energy"] * 24)


@pytest.mark.parametrize(
    "payload",
    [
        {"samples": ROWS[:-1]},
        {"samples": ROWS + ROWS},
        {"samples": [[0] * 5] * 100},
        {"samples": [["1"] * 6] * 100},
        {"samples": [[True] * 6] * 100},
        {"samples": ROWS, "latitude": 3},
        {"samples": ROWS, "latitude": 91, "longitude": 0},
    ],
)
def test_validation(app, payload):
    with TestClient(app) as c:
        assert c.post("/api/predict", json=payload).status_code == 422


def test_cors(app):
    with TestClient(app) as c:
        response = c.options(
            "/api/predict",
            headers={
                "origin": "http://localhost:5173",
                "access-control-request-method": "POST",
            },
        )
        assert (
            response.headers["access-control-allow-origin"] == "http://localhost:5173"
        )
