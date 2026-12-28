"""One feature function and one model wrapper, used by the stream consumer and by the parity test."""
import math

import mlflow
import numpy as np

from .common import UPLIFT_FEATURES


def online_features(e):
    """Same features as dbt/models/marts/mart_uplift_features.sql, from one raw event."""
    zip_area, channel = e["zip_area"].lower(), e["channel"].lower()
    return [float(e["recency_months"]), math.log(e["history_usd"]), float(e["bought_mens"]), float(e["bought_womens"]),
            float(e["is_new"]), float(zip_area == "suburban"), float(zip_area == "urban"),
            float(channel == "phone"), float(channel == "web")]


class PropensityModel(mlflow.pyfunc.PythonModel):
    """The calibrated model that was evaluated, with its feature list."""
    def __init__(self, calibrated, features):
        self.calibrated, self.features = calibrated, features

    def predict(self, context, model_input, params=None):
        return self.calibrated.predict_proba(model_input[self.features])[:, 1]


class UpliftModel(mlflow.pyfunc.PythonModel):
    def __init__(self, learner):
        self.learner = learner

    def predict(self, context, model_input, params=None):
        X = model_input[UPLIFT_FEATURES].to_numpy(float) if hasattr(model_input, "columns") else np.asarray(model_input, float)
        return self.learner.predict(X)


def load_serving_model(name):
    """Champion if one was promoted, otherwise the challenger, and say which."""
    from .common import mlflow_setup
    m = mlflow_setup("uplift")
    aliases = m.MlflowClient().get_registered_model(name).aliases
    alias = "champion" if "champion" in aliases else "challenger"
    learner = m.pyfunc.load_model(f"models:/{name}@{alias}").unwrap_python_model().learner
    return learner, alias, int(aliases[alias])
