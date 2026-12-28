"""Propensity to subscribe (UCI bank calls): logistic regression vs XGBoost, time-based split, gate."""
from itertools import product

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from .common import CFG, MARTS, SEED, ci, mart, mlflow_setup, save
from .metrics import bootstrap_indices, classification_metrics
from .registry import gate_propensity, register
from .serving import PropensityModel

CAT = ["job", "marital", "education", "credit_default", "housing_loan", "personal_loan", "contact_type",
       "day_of_week", "previous_outcome"]
NUM = ["age", "contacts_this_campaign", "contacted_before", "previous_contacts"]
MACRO = ["emp_var_rate", "cons_price_idx", "cons_conf_idx", "euribor_3m", "nr_employed"]
P = CFG["propensity"]


def build(kind, features, **hp):
    cat = [c for c in features if c in CAT]
    num = [c for c in features if c not in CAT]
    prep = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat),
                              ("num", StandardScaler() if kind == "logistic" else "passthrough", num)])
    est = (LogisticRegression(max_iter=2000, **hp) if kind == "logistic" else
           XGBClassifier(learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, min_child_weight=10,
                         random_state=SEED, n_jobs=4, **hp))
    return make_pipeline(prep, est)


GRID = {"logistic": [{"alpha": a} for a in (100.0, 10.0, 1.0)],   # L2 strength; alpha = 1/C
        "xgboost": [{"max_depth": d, "n_estimators": n} for d, n in product((2, 4), (150, 400))]}


class Calibrated:
    """Platt scaling on the logit, fitted on the validation period."""

    def __init__(self, model, X, y):
        self.model = model
        self.platt = LogisticRegression(alpha=1e-6).fit(self._logit(X), y)

    def _logit(self, X):
        p = np.clip(self.model.predict_proba(X)[:, 1], 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def predict_proba(self, X):
        return self.platt.predict_proba(self._logit(X))


def select(kind, tr, va, feature_sets):
    """Best (features, hyper-parameters) for one algorithm by validation AUC."""
    trials = []
    for (fs_name, fs), hp in product(feature_sets.items(), GRID[kind]):
        m = build(kind, fs, **hp).fit(tr[fs], tr.subscribed)
        trials.append(dict(model=m, features=fs, feature_set=fs_name, params=hp,
                           val_auc=roc_auc_score(va.subscribed, m.predict_proba(va[fs])[:, 1])))
    return max(trials, key=lambda r: r["val_auc"]), trials


def evaluate(models, te, base_rate):
    """Test metrics and bootstrap CIs for each model, plus the paired XGBoost - logistic AUC difference."""
    y = te.subscribed.to_numpy()
    probs = {k: m.predict_proba(te[f])[:, 1] for k, (m, f) in models.items()}
    out = {k: classification_metrics(y, p) for k, p in probs.items()}
    boot = {k: [] for k in probs}
    for i in bootstrap_indices(len(y), P["bootstrap"], SEED):
        for k, p in probs.items():
            boot[k].append(classification_metrics(y[i], p[i]))
    for k in probs:
        b = pd.DataFrame(boot[k])
        out[k].update({f"{c}_ci": ci(b[c]) for c in b})
        out[k]["brier_constant"] = float(((y - base_rate) ** 2).mean())
    d = np.array([a["roc_auc"] - b["roc_auc"] for a, b in zip(boot["xgboost"], boot["logistic"])])
    return out, {"auc_diff_xgb_minus_logistic": out["xgboost"]["roc_auc"] - out["logistic"]["roc_auc"], "ci": ci(d)}, probs


def run_split(tr, va, te, mlflow=None):
    sets = {"client_only": CAT + NUM, "client_macro": CAT + NUM + MACRO}
    chosen, trials = {}, {}
    for kind in GRID:
        best, trials[kind] = select(kind, tr, va, sets)
        best["calibrated"] = Calibrated(best["model"], va[best["features"]], va.subscribed)
        chosen[kind] = best
        if mlflow:
            for t in trials[kind]:
                with mlflow.start_run(run_name=f"{kind}-{t['feature_set']}", nested=True):
                    mlflow.log_params({"algorithm": kind, "feature_set": t["feature_set"], **t["params"]})
                    mlflow.log_metric("val_auc", t["val_auc"])
    res, diff, probs = evaluate({k: (c["calibrated"], c["features"]) for k, c in chosen.items()}, te, va.subscribed.mean())
    for k, c in chosen.items():
        res[k].update(val_auc=c["val_auc"], feature_set=c["feature_set"], params=c["params"])
    return chosen, res, diff, probs


def main():
    df = mart("mart_propensity_features")
    tr, va, te = (df[df.time_split == s].reset_index(drop=True) for s in ("train", "validation", "test"))
    mlflow = mlflow_setup("propensity")
    with mlflow.start_run(run_name="time-split-selection") as parent:
        chosen, res, diff, probs = run_split(tr, va, te, mlflow)
        winner = max(chosen, key=lambda k: chosen[k]["val_auc"])   # validation decides, not test
        m = res[winner]
        ok, reasons = gate_propensity(chosen[winner]["features"], m, P["gate"], P["forbidden"])
        mlflow.log_params({"winner": winner, "split": "time", "seed": SEED})
        mlflow.log_metrics({f"test_{k}": v for k, v in m.items() if isinstance(v, float)})
        info = mlflow.pyfunc.log_model(name="model", python_model=PropensityModel(chosen[winner]["calibrated"], chosen[winner]["features"]))
    version = register(info.model_uri, "bank-propensity", ok, reasons, {"split": "time", "winner": winner})

    # Leak ablation: same time split, call length added. The gate must refuse it.
    dur = pd.read_parquet(MARTS / "audit_call_duration.parquet")
    lk = df.merge(dur, on="call_id").rename(columns={"call_seconds": "duration"})
    ltr, lva, lte = (lk[lk.time_split == s].reset_index(drop=True) for s in ("train", "validation", "test"))
    feats, hp = chosen["xgboost"]["features"] + ["duration"], chosen["xgboost"]["params"]
    leaky = Calibrated(build("xgboost", feats, **hp).fit(ltr[feats], ltr.subscribed), lva[feats], lva.subscribed)
    lres, _, _ = evaluate({"xgboost": (leaky, feats), "logistic": (leaky, feats)}, lte, lva.subscribed.mean())
    l_ok, l_reasons = gate_propensity(feats, lres["xgboost"], P["gate"], P["forbidden"])

    # Optimistic random split, for contrast only.
    rtr, rest = train_test_split(df, test_size=0.4, random_state=SEED, stratify=df.subscribed)
    rva, rte = train_test_split(rest, test_size=0.5, random_state=SEED, stratify=rest.subscribed)
    _, rres, rdiff, _ = run_split(*(d.reset_index(drop=True) for d in (rtr, rva, rte)))

    out = pd.DataFrame({"call_id": te.call_id, "call_period": te.call_period, "subscribed": te.subscribed,
                        **{f"p_{k}": v for k, v in probs.items()}})
    out.to_parquet(MARTS / "propensity_test_scores.parquet")
    pd.DataFrame({"p": chosen[winner]["calibrated"].predict_proba(tr[chosen[winner]["features"]])[:, 1]}
                 ).to_parquet(MARTS / "propensity_train_scores.parquet")
    summary = {"rows": {"train": len(tr), "validation": len(va), "test": len(te)},
               "base_rates": {"train": tr.subscribed.mean(), "validation": va.subscribed.mean(), "test": te.subscribed.mean()},
               "winner_by_validation": winner, "test": res, "paired": diff,
               "gate": {"passed": ok, "reasons": reasons, "registry_version": version},
               "leak_ablation": {"test_auc_with_duration": lres["xgboost"]["roc_auc"], "ci": lres["xgboost"]["roc_auc_ci"],
                                 "gate_passed": l_ok, "gate_reasons": l_reasons},
               "random_split": {"test": rres, "paired": rdiff}}
    save("propensity", summary)
    show = ["roc_auc", "roc_auc_ci", "pr_auc", "brier", "brier_constant", "ece", "lift_top_decile", "val_auc", "feature_set", "params"]
    print(summary["base_rates"], "\nTIME", {k: {s: v[s] for s in show} for k, v in res.items()}, diff)
    print("RANDOM", {k: {s: v[s] for s in show} for k, v in rres.items()}, rdiff)
    print("LEAK", summary["leak_ablation"], "\nGATE", summary["gate"])


if __name__ == "__main__":
    main()
