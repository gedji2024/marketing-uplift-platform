"""Checks on the built data and on serving. Need `run_all.sh` (or ingest + dbt) to have run once."""
import sqlite3

import numpy as np
import pytest

from mup.common import MARTS, UPLIFT_FEATURES, mart
from mup.registry import gate_propensity, gate_uplift
from mup.serving import online_features
from mup.stream.consumer import DDL, store

needs_data = pytest.mark.skipif(not (MARTS / "mart_uplift_features.parquet").exists(), reason="marts not built")


@needs_data
def test_online_features_equal_dbt_features_for_all_customers():
    d = mart("mart_uplift_features")
    online = np.array([online_features(e) for e in d.to_dict("records")])
    assert online.shape == (64000, 9)
    assert np.abs(online - d[UPLIFT_FEATURES].to_numpy(float)).max() < 1e-12


@needs_data
def test_time_split_has_no_overlap_and_no_leak_column():
    d = mart("mart_propensity_features")
    hi, lo = d.groupby("time_split").call_period.max(), d.groupby("time_split").call_period.min()
    assert hi["train"] < lo["validation"] <= hi["validation"] < lo["test"]
    assert not [c for c in d.columns if "duration" in c or "seconds" in c]


GOOD = {"roc_auc_ci": [0.7, 0.8], "ece": 0.01, "brier": 0.1, "brier_constant": 0.2}
CFG = {"min_auc_ci_low": 0.6, "max_ece": 0.05}


@pytest.mark.parametrize("features,change,ok", [
    (["age"], {}, True), (["age", "duration"], {}, False), (["age"], {"roc_auc_ci": [0.55, 0.8]}, False),
    (["age"], {"ece": 0.2}, False), (["age"], {"brier": 0.3}, False)])
def test_gate(features, change, ok):
    assert gate_propensity(features, {**GOOD, **change}, CFG, ["duration"])[0] is ok


def test_uplift_gate():
    assert gate_uplift([0.001, 0.01])[0] and not gate_uplift([-0.001, 0.01])[0]


def test_redelivery_does_not_duplicate_decisions():
    db = sqlite3.connect(":memory:"); db.executescript(DDL)
    msgs = [({"event_id": f"e{i}", "customer_id": i}, 0, i) for i in range(5)]
    for _ in range(2):
        store(db, msgs, np.full(5, 0.1), 1, "champion")
    assert db.execute("select count(*) from decisions").fetchone()[0] == 5
    assert db.execute("select count(*) from deliveries").fetchone()[0] == 10
