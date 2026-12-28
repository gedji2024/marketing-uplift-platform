"""Score events in micro-batches. Order matters: 1) write to SQLite, 2) commit the Kafka offset.

A crash between the two causes redelivery, never loss. The primary key on event_id makes redelivery
harmless. `deliveries` has no key: it records every delivery so the experiment can count them.
Usage: consumer TOPIC DB   (env CRASH_AT_BATCH=k: SIGKILL itself between steps 1 and 2 of batch k)
"""
import json
import os
import signal
import sqlite3
import sys
import time

import numpy as np
from confluent_kafka import Consumer

from ..common import CFG
from ..serving import load_serving_model, online_features
from .broker import BOOTSTRAP

DDL = """
create table if not exists decisions(event_id text primary key, customer_id int, score real, contact int, model_version int, alias text);
create table if not exists deliveries(event_id text, part int, off int, pid int);
create table if not exists latency(event_id text, seconds real);
"""
THRESHOLD = CFG["decision"]["cost_per_contact"] / CFG["decision"]["value_per_visit"]


def store(db, msgs, scores, version, alias):
    """One transaction: decisions are inserted once, deliveries are always appended."""
    with db:
        db.executemany("insert or ignore into decisions values(?,?,?,?,?,?)",
                       [(e["event_id"], e["customer_id"], float(s), int(s > THRESHOLD), version, alias) for (e, _, _), s in zip(msgs, scores)])
        db.executemany("insert into deliveries values(?,?,?,?)", [(e["event_id"], p, o, os.getpid()) for e, p, o in msgs])


def main(topic, path):
    model, alias, version = load_serving_model(f"email-uplift-{CFG['uplift']['primary']['treatment'].split()[0].lower()}")
    db = sqlite3.connect(path)
    db.execute("pragma journal_mode=wal")
    db.executescript(DDL)
    c = Consumer({"bootstrap.servers": BOOTSTRAP, "group.id": f"{topic}-scorer", "enable.auto.commit": False,
                  "auto.offset.reset": "earliest", "session.timeout.ms": 6000, "log_level": 0})
    c.subscribe([topic], on_assign=lambda *_: open(f"{path}.ready", "w").close())
    stop, crash_at, n = [], int(os.environ.get("CRASH_AT_BATCH", 0)), 0
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    while not stop:
        raw = [m for m in c.consume(100, timeout=0.05) if m.error() is None]
        if not raw:
            continue
        msgs = [(json.loads(m.value()), m.partition(), m.offset()) for m in raw]
        scores = model.predict(np.array([online_features(e) for e, _, _ in msgs]))
        store(db, msgs, scores, version, alias)
        done = time.time()
        n += 1
        if n == crash_at:
            os.kill(os.getpid(), signal.SIGKILL)
        try:
            c.commit(asynchronous=False)
        except Exception as err:      # broker away: the offset is retried with the next batch
            print("commit failed:", err, flush=True)
        with db:
            db.executemany("insert into latency values(?,?)", [(e["event_id"], done - e["produced_at"]) for e, _, _ in msgs])
    c.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
