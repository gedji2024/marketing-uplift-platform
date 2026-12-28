"""Replay test-set customers as JSON events, at a fixed rate. Usage: producer TOPIC N RATE"""
import json
import sys
import time

from confluent_kafka import Producer

from ..common import SEED, mart
from .broker import BOOTSTRAP

RAW_FIELDS = ["customer_id", "recency_months", "history_usd", "bought_mens", "bought_womens", "is_new", "zip_area", "channel"]


def events(n):
    d = mart("mart_uplift_features")
    scored = set(mart("uplift_scores_primary").customer_id)
    d = d[d.customer_id.isin(scored)].sample(n, random_state=SEED)
    return d[RAW_FIELDS].to_dict("records")


def main(topic, n, rate):
    # Idempotent producer: internal retries during the broker restart cannot create duplicates in the log.
    p = Producer({"bootstrap.servers": BOOTSTRAP, "enable.idempotence": True, "linger.ms": 5, "message.timeout.ms": 120000, "log_level": 0})
    failed, t0 = [], time.time()
    for i, e in enumerate(events(n)):
        e["event_id"] = f"evt-{i:06d}"
        time.sleep(max(0, t0 + i / rate - time.time()))
        e["produced_at"] = time.time()
        p.produce(topic, key=str(e["customer_id"]), value=json.dumps(e), callback=lambda err, _: failed.append(err) if err else None)
        p.poll(0)
    left = p.flush(150)
    print(json.dumps({"sent": n, "failed": len(failed) + left}))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), float(sys.argv[3]))
