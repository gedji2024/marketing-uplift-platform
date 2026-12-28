"""Uplift models on the randomised e-mail test: selection by cross-validation, one test evaluation, policy value."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

from .common import CFG, CONTROL, MARTS, SEED, UPLIFT_FEATURES, ci, mart, mlflow_setup, save
from .metrics import qini, stratified_weights
from .registry import gate_uplift, register

U, D = CFG["uplift"], CFG["decision"]
XGB = {"light-reg": dict(max_depth=2, n_estimators=100), "heavy-reg": dict(max_depth=2, n_estimators=100, reg_lambda=100, min_child_weight=200)}


def _clf(level):
    return XGBClassifier(learning_rate=0.05, subsample=0.8, random_state=SEED, n_jobs=4, **XGB[level])


def _reg(level):
    return XGBRegressor(learning_rate=0.05, subsample=0.8, random_state=SEED, n_jobs=4, **XGB[level])


def _p(m, X):
    return m.predict_proba(X)[:, 1]


class SLearner:
    """One outcome model with treatment as an ordinary feature."""
    def __init__(self, level): self.level = level
    def fit(self, X, t, y):
        self.m = _clf(self.level).fit(np.column_stack([X, t]), y); return self
    def predict(self, X):
        one = np.ones(len(X))
        return _p(self.m, np.column_stack([X, one])) - _p(self.m, np.column_stack([X, 0 * one]))


class TLearner:
    """Two outcome models, one per arm; uplift is the difference of their predictions."""
    def __init__(self, level): self.level = level
    def _new(self):
        if self.level.startswith("alpha="):
            return make_pipeline(StandardScaler(), LogisticRegression(alpha=float(self.level[6:]), max_iter=1000))
        return _clf(self.level)
    def fit(self, X, t, y):
        self.m1, self.m0 = self._new().fit(X[t == 1], y[t == 1]), self._new().fit(X[t == 0], y[t == 0]); return self
    def predict(self, X):
        return _p(self.m1, X) - _p(self.m0, X)


class XLearner:
    """T-learner, then regress imputed individual effects in each arm and average by the treated share."""
    def __init__(self, level): self.level = level
    def fit(self, X, t, y):
        base = TLearner(self.level).fit(X, t, y)
        self.e = t.mean()
        self.d1 = _reg(self.level).fit(X[t == 1], y[t == 1] - _p(base.m0, X[t == 1]))
        self.d0 = _reg(self.level).fit(X[t == 0], _p(base.m1, X[t == 0]) - y[t == 0]); return self
    def predict(self, X):
        return self.e * self.d0.predict(X) + (1 - self.e) * self.d1.predict(X)


class Propensity:
    """P(outcome | x) among contacted customers: the 'target likely responders' policy."""
    def __init__(self, level): self.level = level
    def fit(self, X, t, y):
        self.m = _clf(self.level).fit(X[t == 1], y[t == 1]); return self
    def predict(self, X): return _p(self.m, X)


CANDIDATES = {"T-logistic (alpha=100)": (TLearner, "alpha=100"), "T-logistic (alpha=1)": (TLearner, "alpha=1"),
              **{f"{n}-XGB ({l})": (c, l) for n, c in (("S", SLearner), ("T", TLearner), ("X", XLearner)) for l in XGB}}


def pair_data(df, arm, outcome):
    d = df[df.arm.isin([arm, CONTROL])]
    return d[UPLIFT_FEATURES].to_numpy(float), (d.arm == arm).to_numpy(int), d[outcome].to_numpy(float), d


def cv_qini(make, X, t, y):
    folds = StratifiedKFold(U["cv_folds"], shuffle=True, random_state=SEED).split(X, 2 * t + y)
    return [qini(make().fit(X[a], t[a], y[a]).predict(X[b]), t[b], y[b])[2] for a, b in folds]


def policy_gain(contact, t, y, w):
    """Incremental outcome per customer when only `contact` customers are treated (inverse-probability weights)."""
    n1, n0 = (w * t).sum(), (w * (1 - t)).sum()
    return (w * contact * t * y).sum() / n1 - (w * contact * (1 - t) * y).sum() / n0


def top_k(score, k):
    c = np.zeros(len(score)); c[np.argsort(-score, kind="stable")[:k]] = 1
    return c


def decision_table(up, prop, t, y, value, costs):
    """Net value per customer for each policy at each cost, with paired bootstrap CIs."""
    out = []
    for cost in costs:
        model = (up > cost / value).astype(float)
        rate = model.mean()
        masks = {"uplift": model, "everyone": np.ones(len(t)), "propensity_same_rate": top_k(prop, int(model.sum()))}

        def net(w):
            v = {k: value * policy_gain(c, t, y, w) - cost * c.mean() for k, c in masks.items()}
            v["random_same_rate"] = rate * (v["everyone"])      # expected value of random contact at this rate
            v["no_one"] = 0.0
            return v
        point = net(np.ones(len(t)))
        boot = pd.DataFrame([net(w) for w in stratified_weights(t, U["bootstrap"], SEED)])
        row = {"cost": cost, "contact_rate": rate, "net": point, "net_ci": {k: ci(boot[k]) for k in boot}, "uplift_minus": {}}
        for k in ("everyone", "no_one", "random_same_rate", "propensity_same_rate"):
            lo_hi = ci(boot["uplift"] - boot[k])
            row["uplift_minus"][k] = {"diff": point["uplift"] - point[k], "ci": lo_hi, "better": lo_hi[0] > 0, "worse": lo_hi[1] < 0}
        out.append(row)
    return out


def analyse(df, spec, mlflow, tag):
    Xtr, ttr, ytr, _ = pair_data(df[df.split == "train"], spec["treatment"], spec["outcome"])
    Xte, tte, yte, dte = pair_data(df[df.split == "test"], spec["treatment"], spec["outcome"])
    cv = {}
    for name, (cls, level) in CANDIDATES.items():
        scores = cv_qini(lambda: cls(level), Xtr, ttr, ytr)
        cv[name] = {"mean": np.mean(scores), "sd": np.std(scores, ddof=1), "folds": scores}
        with mlflow.start_run(run_name=f"{tag}-{name}", nested=True):
            mlflow.log_params({"learner": name, "arm": spec["treatment"], "outcome": spec["outcome"]})
            mlflow.log_metric("cv_qini_mean", cv[name]["mean"]); mlflow.log_metric("cv_qini_sd", cv[name]["sd"])
    best = max(cv, key=lambda k: cv[k]["mean"])
    models = {n: c(l).fit(Xtr, ttr, ytr) for n, (c, l) in CANDIDATES.items()}
    models["propensity"] = Propensity("light-reg").fit(Xtr, ttr, ytr)
    s = {n: m.predict(Xte) for n, m in models.items()}
    point = {n: qini(v, tte, yte)[2] for n, v in s.items()}
    boot = {n: [] for n in s}
    ate_boot, grid, curves = [], np.linspace(0, 1, 101), {best: [], "propensity": []}
    for w in stratified_weights(tte, U["bootstrap"], SEED):
        for n, v in s.items():
            f, g, q = qini(v, tte, yte, w)
            boot[n].append(q)
            if n in curves:
                curves[n].append(np.interp(grid, f, g))
        ate_boot.append(policy_gain(np.ones(len(tte)), tte, yte, w))
    boot = {n: np.array(v) for n, v in boot.items()}
    decision = decision_table(s[best], s["propensity"], tte, yte, D["value_per_visit"], D["cost_grid"])
    # Does predicted uplift match observed uplift? Five equal groups by predicted uplift.
    q5 = []
    for i in np.array_split(np.argsort(-s[best], kind="stable"), 5):
        a, b = yte[i][tte[i] == 1], yte[i][tte[i] == 0]
        d, se = a.mean() - b.mean(), np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
        q5.append({"predicted": s[best][i].mean(), "observed": d, "ci": [d - 1.96 * se, d + 1.96 * se]})
    diff = boot[best] - boot["propensity"]
    res = {"arm": spec["treatment"], "outcome": spec["outcome"], "n_train": len(ttr), "n_test": len(tte), "cv": cv, "selected": best,
           "test_ate": policy_gain(np.ones(len(tte)), tte, yte, np.ones(len(tte))), "test_ate_ci": ci(ate_boot),
           "test_qini": {n: {"value": point[n], "ci": ci(boot[n])} for n in s},
           "qini_minus_propensity": {"diff": point[best] - point["propensity"], "ci": ci(diff)},
           "quintiles": q5, "decision": decision,
           "curves": {"grid": grid, **{n: {"g": np.interp(grid, *qini(s[n], tte, yte)[:2]), "lo": np.quantile(c, .025, axis=0),
                                           "hi": np.quantile(c, .975, axis=0)} for n, c in curves.items()}}}
    pd.DataFrame({"customer_id": dte.customer_id.to_numpy(), "score": s[best]}).to_parquet(MARTS / f"uplift_scores_{tag}.parquet")
    pd.DataFrame({"score": models[best].predict(Xtr)}).to_parquet(MARTS / f"uplift_train_scores_{tag}.parquet")
    return res, models[best]


def main():
    from .serving import UpliftModel
    df = mart("mart_uplift_features")
    mlflow, out = mlflow_setup("uplift"), {}
    for tag in ("primary", "secondary"):
        with mlflow.start_run(run_name=tag):
            res, model = analyse(df, U[tag], mlflow, tag)
            q = res["test_qini"][res["selected"]]
            ok, reasons = gate_uplift(q["ci"])
            mlflow.log_params({"selected": res["selected"], "seed": SEED})
            mlflow.log_metrics({"test_qini": q["value"], "test_qini_ci_low": q["ci"][0], "test_ate": res["test_ate"]})
            info = mlflow.pyfunc.log_model(name="model", python_model=UpliftModel(model))
        name = "email-uplift-" + res["arm"].split()[0].lower()
        res["gate"] = {"passed": ok, "reasons": reasons, "registry_name": name,
                       "registry_version": register(info.model_uri, name, ok, reasons, {"learner": res["selected"]})}
        out[tag] = res
        print("\n==", res["arm"], "selected", res["selected"], "ATE", res["test_ate"], res["test_ate_ci"])
        print("cv", {k: (round(v["mean"], 5), round(v["sd"], 5)) for k, v in res["cv"].items()})
        for n, v in res["test_qini"].items():
            print(f"  {n:22s} {v['value']:.5f} {np.round(v['ci'], 5)}")
        print("  vs propensity", res["qini_minus_propensity"], res["gate"])
        for r in res["decision"]:
            print("  cost", r["cost"], "rate %.3f" % r["contact_rate"], {k: round(v, 4) for k, v in r["net"].items()},
                  {k: (round(v["diff"], 4), np.round(v["ci"], 4).tolist()) for k, v in r["uplift_minus"].items()})
        print("  quintiles", [(round(r["predicted"], 3), round(r["observed"], 3)) for r in res["quintiles"]])
    save("uplift", out)


if __name__ == "__main__":
    main()
