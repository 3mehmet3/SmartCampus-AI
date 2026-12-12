"""Stand-in for the maket's ESP32 web server (GET /veri, GET /komut) for development.

Usage: python -m scripts.fake_esp32 [--port 8081]
"""

import argparse
import json
import math
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAMPLE = json.loads(Path(__file__).with_name("esp32_veri_sample.json").read_text(encoding="utf-8"))
STARTED = time.monotonic()


def veri() -> dict:
    t = time.monotonic() - STARTED
    data = json.loads(json.dumps(SAMPLE))
    amfi_on = int(t // 15) % 2 == 0
    data["dk"] = (SAMPLE["dk"] + int(t / (SAMPLE["simSaatSn"] / 60))) % 480
    data["oda"][0].update(dolu=amfi_on, gorunen=amfi_on, isik=47 if amfi_on else 0)
    data["fan"][0] = 59 if amfi_on else 0
    data["s"]["hareket"] = amfi_on and random.random() < 0.6
    data["s"]["isik"] = 600 + random.randint(-20, 20)
    data["s"]["sic"] = round(24.5 + 0.5 * math.sin(t / 60), 1)
    data["W"] = round(2.5 + (2.4 if amfi_on else 0) + random.uniform(-0.1, 0.1), 2)
    data["V"] = round(12.05 - 0.01 * data["W"], 2)
    data["mA"] = round(data["W"] / data["V"] * 1000, 1)
    return data


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/veri":
            body, kind = json.dumps(veri()).encode(), "application/json"
        elif self.path.startswith("/komut"):
            body, kind = b"ok", "text/plain"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8081)
    args = parser.parse_args()
    print(f"fake ESP32 on http://localhost:{args.port}/veri")
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
