"""Send synthetic data to the local development server. Writes to history."""

import json
import math
from urllib.request import Request, urlopen


def call(path, **payload):
    body = json.dumps(payload).encode() if payload else None
    request = Request(
        "http://127.0.0.1:8000" + path,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        result = json.load(response)
        print(path, result)
        return result


if __name__ == "__main__":
    if call("/health")["model_loaded"]:
        rows = [
            [math.sin(2 * math.pi * f * i / 100) for f in range(1, 7)]
            for i in range(100)
        ]
        call("/api/predict", samples=rows)
        for start in (0, 50):
            call("/api/sensor-data", device_id="demo", samples=rows[start : start + 50])
    call("/api/history?limit=2")
    call("/api/statistics")
