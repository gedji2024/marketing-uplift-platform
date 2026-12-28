"""Paths, config and small helpers shared by every step."""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(os.environ.get("MUP_ROOT", Path(__file__).resolve().parents[2]))
CFG = yaml.safe_load((ROOT / "config.yaml").read_text())
SEED = CFG["seed"]
RAW, MARTS, ART = ROOT / "data/raw", ROOT / "data/marts", ROOT / "artifacts"

UPLIFT_FEATURES = ["recency_months", "log_history", "bought_mens", "bought_womens", "is_new",
                   "zip_suburban", "zip_urban", "channel_phone", "channel_web"]
CONTROL = "No E-Mail"


def mart(name):
    return pd.read_parquet(MARTS / f"{name}.parquet")


def save(name, obj):
    ART.mkdir(exist_ok=True)
    (ART / f"{name}.json").write_text(json.dumps(obj, indent=2, default=_plain))


def load(name):
    return json.loads((ART / f"{name}.json").read_text())


def _plain(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def ci(samples, level=0.95):
    a = (1 - level) / 2
    return [float(np.quantile(samples, a)), float(np.quantile(samples, 1 - a))]


def mlflow_setup(experiment):
    import mlflow
    ART.mkdir(exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{ART / 'mlflow.db'}")
    if mlflow.get_experiment_by_name(experiment) is None:
        mlflow.create_experiment(experiment, artifact_location=(ART / "mlruns").as_uri())
    mlflow.set_experiment(experiment)
    return mlflow
