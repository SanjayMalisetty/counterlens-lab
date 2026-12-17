"""Run a disposable, socket-only Postgres cluster and a loopback reporting API."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import random
from statistics import mean, median, stdev
import subprocess
import tempfile
import threading
from time import perf_counter, sleep
import zlib

import psycopg

PAYLOAD = random.Random(7).randbytes(192 * 1024)
TOTAL = 500000
VERSIONS = ("reference", "repeat", "recompute")


@contextmanager
def cluster():
    with tempfile.TemporaryDirectory(prefix="counterlens-", dir="/tmp") as root:
        data = str(Path(root) / "db")
        subprocess.run(
            [
                "initdb",
                "-D",
                data,
                "--no-locale",
                "-E",
                "UTF8",
                "-U",
                "lab",
                "--auth-local=trust",
                "--auth-host=reject",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        ctl = ["pg_ctl", "-D", data, "-w"]
        subprocess.run(
            ctl
            + [
                "-l",
                str(Path(root) / "pg.log"),
                "-o",
                f"-h '' -k {root} -c max_parallel_workers_per_gather=0",
                "start",
            ],
            check=True,
        )
        try:
            params = dict(
                host=root,
                dbname="postgres",
                user="lab",
                port=5432,
                autocommit=True,
                options="-c statement_timeout=10000",
            )
            with psycopg.connect(**params) as db:
                db.execute(
                    "CREATE TABLE account (id integer primary key, balance integer)"
                )
                db.execute("INSERT INTO account VALUES (1, %s)", (TOTAL,))
                db.execute(
                    "CREATE TABLE ledger AS SELECT 1 AS amount FROM generate_series(1,500000)"
                )
                db.execute("ANALYZE ledger")
                yield params, db.info.server_version
        finally:
            subprocess.run(ctl + ["stop", "-m", "fast"], check=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/report":
            self.send_error(404)
            return
        body, span = self.server.pool.submit(self.server.report).result()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Database-Ms", str(span))
        self.end_headers()
        self.wfile.write(body)


def measure(params, version, workers, schedule=None):
    local = threading.local()
    conns = []

    def connect():
        local.db = psycopg.connect(**params)
        conns.append(local.db)

    def report():
        start = perf_counter()
        db = local.db
        with db.transaction():
            if version in ("lock", "recompute"):
                db.execute("SELECT id FROM account WHERE id=1 FOR UPDATE").fetchone()
            if version in ("scan", "recompute"):
                total = db.execute("SELECT sum(amount) FROM ledger").fetchone()[0]
            else:
                total = db.execute("SELECT balance FROM account WHERE id=1").fetchone()[
                    0
                ]
        span = 1000 * (perf_counter() - start)
        return zlib.compress(str(total).encode() + PAYLOAD, 3), span

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:

        def request(due=None):
            start = perf_counter() if due is None else due
            conn = HTTPConnection(*server.server_address, timeout=30)
            try:
                conn.request("GET", "/report")
                response = conn.getresponse()
                body = response.read()
                elapsed = 1000 * (perf_counter() - start)
                if (
                    response.status != 200
                    or zlib.decompress(body) != str(TOTAL).encode() + PAYLOAD
                ):
                    raise ValueError("Bad response")
                return elapsed, float(response.getheader("X-Database-Ms"))
            finally:
                conn.close()

        server.report = report
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        try:
            with (
                ThreadPoolExecutor(workers, initializer=connect) as server.pool,
                ThreadPoolExecutor(6) as clients,
            ):

                def batch(count):
                    jobs = [clients.submit(request) for _ in range(count)]
                    return [j.result() for j in jobs]

                batch(6)
                start = perf_counter()
                if schedule is None:
                    samples = batch(48)
                else:
                    jobs = []
                    for delay in schedule:
                        due = start + delay
                        sleep(max(0, due - perf_counter()))
                        jobs.append(clients.submit(request, due))
                    samples = [job.result() for job in jobs]
                seconds = perf_counter() - start
        finally:
            server.shutdown()
            thread.join()
            for conn in conns:
                conn.close()
    lat, db_ms = zip(*samples)
    return dict(
        workers=workers,
        completed=len(samples),
        seconds=seconds,
        rps=len(samples) / seconds,
        db_ms=mean(db_ms),
        p95_ms=sorted(lat)[(95 * len(lat) - 1) // 100],
        samples=samples,
    )


def assess(pairs):
    def changes(key):
        return [100 * (p[2][key] / p[1][key] - 1) for p in pairs]

    gains = changes("rps")
    latency = changes("p95_ms")
    if len(gains) != 10:
        raise ValueError("Expected two staging and eight validation pairs")
    avg = mean(gains[2:])
    margin = 2.365 * stdev(gains[2:]) / 8**0.5
    lo, hi = avg - margin, avg + margin
    p95 = median(latency[2:])
    verdict = "Unresolved"
    if hi < 15:
        verdict = "Below target"
    elif lo > 15 and p95 <= 10:
        verdict = "Supported"
    return dict(
        stage_gain=gains[:2],
        stage_latency=latency[:2],
        stage_pass=min(gains[:2]) >= 15 and max(latency[:2]) <= 10,
        gain=avg,
        lower=lo,
        upper=hi,
        p95_change=p95,
        verdict=verdict,
    )


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    rng = random.Random(194)
    pairs = {v: [] for v in VERSIONS}
    screens = {v: [] for v in VERSIONS}
    with cluster() as (params, version), (out / "measurements.jsonl").open("w") as log:

        def record(v, phase, b, w):
            row = measure(params, v, w)
            print(
                json.dumps(dict(row, version=v, phase=phase, block=b)),
                file=log,
                flush=True,
            )
            return row

        for b in range(3):
            for v in rng.sample(VERSIONS, 3):
                screens[v].append(record(v, "screen", b, 1)["db_ms"])
        base = median(screens["reference"])
        results = {}
        for v in VERSIONS:
            value = median(screens[v])
            results[v] = dict(db_ms=value, flag=value > 2 * base and value - base >= 1)
            print(v, results[v], flush=True)
        for b in range(10):
            phase = "staging" if b < 2 else "validation"
            for v in rng.sample(VERSIONS, 3):
                pairs[v].append(
                    {w: record(v, phase, b, w) for w in rng.sample([1, 2], 2)}
                )
            print(phase, b + 1, flush=True)
        for v in VERSIONS:
            results[v].update(assess(pairs[v]))
    (out / "summary.json").write_text(
        json.dumps(dict(postgres=version, results=results), indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="New directory for the raw observations and report"
    )
    run(parser.parse_args().output)
