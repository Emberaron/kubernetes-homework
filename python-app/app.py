import logging
import math
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Flask, jsonify, request

VERSION = "1.0"
PORT = 5000
MAX_COMPUTE_SECONDS = 15.0

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("app")

app = Flask(__name__)


def is_prime(number):
    if number < 2:
        return False
    for divisor in range(2, math.isqrt(number) + 1):
        if number % divisor == 0:
            return False
    return True


def count_primes(duration):
    deadline = time.monotonic() + duration
    count = 0
    candidate = 2
    while time.monotonic() < deadline:
        if is_prime(candidate):
            count += 1
        candidate += 1
    return count


@app.get("/api/message")
def message():
    return jsonify(message="Hello from Python!", application="Kubernetes homework")


@app.get("/api/info")
def info():
    return jsonify(hostname=socket.gethostname(), version=VERSION)


@app.get("/api/compute")
def compute():
    seconds = request.args.get("seconds", default=1.0, type=float)
    seconds = max(0.0, min(seconds, MAX_COMPUTE_SECONDS))
    started = time.monotonic()
    result = count_primes(seconds)
    return jsonify(
        hostname=socket.gethostname(),
        execution_time=round(time.monotonic() - started, 2),
        calculation="prime numbers",
        result=result,
    )


@app.get("/health")
def health():
    return jsonify(status="ok")


def send_compute_request(url, duration):
    try:
        response = requests.get(url, params={"seconds": duration}, timeout=duration + 10)
        response.raise_for_status()
        data = response.json()
        log.info(
            "ok hostname=%s execution_time=%s result=%s",
            data["hostname"],
            data["execution_time"],
            data["result"],
        )
    except requests.RequestException as error:
        log.error("request failed: %s", error)


def run_load_generator():
    backend_url = os.environ["BACKEND_URL"].rstrip("/")
    interval = float(os.environ["REQUEST_INTERVAL"])
    duration = float(os.environ["COMPUTE_DURATION"])
    concurrency = int(os.environ["CONCURRENT_REQUESTS"])
    url = f"{backend_url}/api/compute"
    log.info(
        "load generator started url=%s interval=%s duration=%s concurrency=%s",
        url,
        interval,
        duration,
        concurrency,
    )
    batch = 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        while True:
            batch += 1
            log.info("batch %s: sending %s requests", batch, concurrency)
            futures = [pool.submit(send_compute_request, url, duration) for _ in range(concurrency)]
            for future in futures:
                future.result()
            time.sleep(interval)


if __name__ == "__main__":
    mode = os.environ.get("APP_MODE", "server")
    if mode == "server":
        app.run(host="0.0.0.0", port=PORT, threaded=True)
    elif mode == "load-generator":
        run_load_generator()
    else:
        raise SystemExit(f"Unknown APP_MODE: {mode}")
