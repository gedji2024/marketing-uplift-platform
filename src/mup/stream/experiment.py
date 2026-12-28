"""Two runs on one broker: a clean run for latency, then a run with forced crashes for idempotence."""
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time

import numpy as np

from ..common import CFG, MARTS, ROOT, save
from .broker import Broker

S = CFG["stream"]


def spawn(module, *args, **env):
    log = open(ROOT / "runtime/stream.log", "a")
    return subprocess.Popen([sys.executable, "-W", "ignore", "-m", f"mup.stream.{module}", *map(str, args)], cwd=ROOT,
                            env={**os.environ, **env}, stdout=subprocess.PIPE if module == "producer" else log, stderr=log, text=True)


def count(path, sql="select count(*) from decisions"):
    try:
        return sqlite3.connect(path, timeout=10).execute(sql).fetchone()[0]
    except sqlite3.OperationalError:
        return 0


def run(broker, topic, n, consumer_kills=0, broker_kills=0, timeout=300):
    path = ROOT / f"runtime/{topic}.db"
    for suffix in ("", "-wal", "-shm", ".ready"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)
    broker.create_topic(topic)
    crash = lambda k: {"CRASH_AT_BATCH": str(5 + 3 * k)} if k < consumer_kills else {}
    cons, killed, b_killed, t0 = spawn("consumer", topic, path, **crash(0)), 0, 0, time.time()
    if not consumer_kills:                               # latency run: do not measure Python start-up
        while not path.with_name(path.name + ".ready").exists() and time.time() - t0 < 60:
            time.sleep(0.1)
    prod = spawn("producer", topic, n, S["rate_per_s"])
    while time.time() - t0 < timeout:
        if cons.poll() is not None:                      # supervisor: restart a dead consumer
            assert cons.returncode == -signal.SIGKILL, f"consumer failed with {cons.returncode}"
            killed += 1
            cons = spawn("consumer", topic, path, **crash(killed))
        done = count(path)
        if b_killed < broker_kills and done > 0.5 * n:
            broker.kill(); b_killed += 1
            time.sleep(1); broker.start()
        if done >= n and prod.poll() is not None and killed >= consumer_kills:
            break
        time.sleep(0.2)
    time.sleep(1)
    cons.send_signal(signal.SIGTERM); cons.wait(30)
    sent = json.loads(prod.communicate(timeout=160)[0])
    db = sqlite3.connect(path)
    import pandas as pd
    dec = pd.read_sql("select * from decisions", db)
    dlv = pd.read_sql("select * from deliveries", db)
    lat = pd.read_sql("select seconds from latency", db).seconds
    j = dec.merge(pd.read_parquet(MARTS / "uplift_scores_primary.parquet"), on="customer_id", suffixes=("", "_batch"))
    return {"events_sent": sent["sent"], "producer_failures": sent["failed"], "consumer_kills": killed, "broker_kills": b_killed,
            "deliveries": len(dlv), "redelivered": len(dlv) - dlv.event_id.nunique(), "decisions": len(dec),
            "missing": n - dec.event_id.nunique(), "duplicate_decisions": len(dec) - dec.event_id.nunique(),
            "compared_with_batch": len(j), "max_abs_score_diff": float((j.score - j.score_batch).abs().max()),
            "contact_share": dec.contact.mean(), "model_alias": dec.alias.iloc[0], "seconds": time.time() - t0,
            "latency_ms": {f"p{q}": 1000 * float(np.percentile(lat, q)) for q in (50, 95, 99)}}


def main():
    broker = Broker()
    try:
        # Kafka topics cannot be reused between runs, so each run has its own.
        clean = run(broker, "clean", S["events"])
        crash = run(broker, "crash", S["events"], S["consumer_kills"], S["broker_kills"])
    finally:
        broker.stop()
    del crash["latency_ms"]                              # dominated by the outages, not informative
    ok = all(r["missing"] == 0 and r["duplicate_decisions"] == 0 and r["max_abs_score_diff"] < 1e-6 for r in (clean, crash)) and crash["redelivered"] > 0
    save("stream", {"clean": clean, "crash": crash, "passed": ok})
    print(json.dumps({"clean": clean, "crash": crash, "passed": ok}, indent=1))
    if not ok:
        sys.exit("streaming criteria not met")


if __name__ == "__main__":
    main()
