# RoadSense dashboard and backend

Start the server below and open [RoadSense](http://127.0.0.1:8000/). FastAPI serves the HTML, CSS and JavaScript directly. No frontend build or model files are required.

- **Demo data** shows simulated readings and records in the browser. Filtering and CSV export use the selected data source.
- **Live data** refreshes every four seconds. Sensor lab accepts up to 100 rows. Preview locally or explicitly send them to SQLite under device ID browser-lab. Loading the example creates synthetic readings. Sending these writes only to telemetry.
- **ESP32** can POST to `/api/telemetry` with the same JSON format as sensor-data below, even without a model. GET returns the most recently updated device and its latest 100 raw readings (or null). The preview is independent of predictions. It does not retain GPS or replay data when a model becomes available. Send to both routes if you need both features later.

FastAPI service for one-second vibration windows. Python 3.12 recommended. Uses SQLite and local Joblib files. No model training or downloads.

## Start on Windows

From the project directory in PowerShell, skip the first two commands if the environment is already installed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn roadsense.main:app --host 127.0.0.1 --port 8000
```

On Linux or macOS use python3 and .venv/bin/python. Open [Swagger UI](http://127.0.0.1:8000/docs) or [health](http://127.0.0.1:8000/health).

Place **trusted files only** here before starting or restarting. Joblib deserialization can execute code.

- `models/RoadSense_Frequency_RF_Candidate.pkl`
- `models/RoadSense_Frequency_Feature_Names.pkl`

Match the training environment's scikit-learn, NumPy and Joblib versions. Adjust requirements to the original versions if necessary. The loader rejects scikit-learn version warnings, unrecognized or duplicate features, conflicting model columns and unsupported labels. Check the server log if loading fails. Startup runs one zero-window inference without saving it. Both POSTs return 503 without consuming samples if loading fails.

Optional environment variables are ROADSENSE_MODEL_DIR, ROADSENSE_DB (default data/roadsense.sqlite3) and ROADSENSE_ORIGINS (comma-separated exact frontend origins). Local defaults allow localhost ports 5173 and 3000 and 127.0.0.1 port 5173. Docker Compose uses localhost ports 5173 and 3000 as frontend defaults. Run `docker compose up --build` for a loopback-only container with read-only model files and a separate persistent database volume.

For an ESP32 on a trusted private network, bind Uvicorn to the computer's LAN address and use that address on the ESP32. Restrict firewall access to trusted clients. This local API has no authentication or TLS. CORS only affects browsers. Keep stored location data private.

## Requests and responses

Use JSON with Content-Type application/json. Run `.\.venv\Scripts\python.exe examples/client.py` in another terminal for runnable requests to all five routes. With a loaded model this writes two synthetic detections, so use a separate test database. The examples below illustrate response shapes and do not report measured predictions.

**GET /health** returns `{"status":"running","model_loaded":false}` until both files load successfully at startup.

**POST /api/predict** requires exactly 100 rows of six finite numbers in chronological order at 100 Hz. Each row is [accel X, accel Y, accel Z, gyro X, gyro Y, gyro Z]. Use the units and orientation from training. Both GPS fields are optional as a pair. This Python example builds the complete JSON body.

```python
import json
from urllib.request import Request, urlopen

body = {"samples": [[0.1, 0.0, 9.81, 0, 0, 0] for _ in range(100)]}
request = Request("http://127.0.0.1:8000/api/predict",
                  data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
print(json.load(urlopen(request)))
```

```json
{"id":1,"timestamp":"2026-01-01T12:00:00+00:00","device_id":null,"prediction":"NOT_POTHOLE","pothole_probability":0.12,"not_pothole_probability":0.88,"latitude":null,"longitude":null}
```

**POST /api/sensor-data** accepts 1–1000 rows per call. Example first request and response for a new stream

```json
{"device_id":"esp32-01","samples":[[0.1,0.0,9.81,0.01,0.02,0.03]]}
```
```json
{"buffered_samples":1,"results":[]}
```

Each complete, non-overlapping window adds one detection object to results. SQLite saves the remaining rows by device across restarts. Use a unique device_id per continuous stream, send sequentially, and change the ID after gaps. The server cannot detect lost or duplicated requests or verify sampling cadence. GPS comes from the request completing each window. Missing coordinates remain null. Timestamps are UTC processing times. Failures roll back the batch.

**GET /api/history?limit=100&offset=0** returns a JSON array of detection objects, newest ID first, or `[]` when empty. Limit ranges from 1 to 500.

**GET /api/statistics** returns totals from both POST routes, for example `{"predictions":10,"pothole_detections":2}`. These count windows, not unique road defects.

Invalid input returns 422. Database unavailability returns 503 and inference errors return 500.

## Verify against training

For each axis the extractor subtracts its mean, uses NumPy rfft and rfftfreq at 100 Hz, drops DC and squares the magnitude. For the remaining 1–50 Hz bins it uses the first maximum-power frequency, power-weighted centroid, summed power and Shannon entropy in bits (−Σ p log₂ p with p = power / summed power, ignoring zero terms). A zero-power channel produces four zeros. No scaling, tapering or overlap is applied. Numeric 1 or true means POTHOLE. Verify these conventions with training before interpreting results.

The loader maps axis and metric names such as acc_x_dominant_freq and gyro_z_spectral_entropy to the exact saved sequence and preserves original column spelling. If naming differs, check the training code before adding aliases in roadsense/inference.py.

Create a reference JSON object with keys `samples` (100 × 6) and `expected` (24 original training values in saved order). Run the following with the virtual environment active.

```powershell
python -m roadsense.verify reference.json
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check roadsense examples tests
```

Tests use temporary SQLite files and a deterministic test double. They do not evaluate the trained classifier or establish field accuracy.
