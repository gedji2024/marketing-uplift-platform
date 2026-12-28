"""Promotion rules. A model gets the `champion` alias only if every rule passes."""
from mlflow import MlflowClient


def gate_propensity(features, m, cfg, forbidden):
    reasons = []
    bad = sorted(set(features) & set(forbidden))
    if bad:
        reasons.append(f"uses forbidden features {bad}")
    if m["roc_auc_ci"][0] < cfg["min_auc_ci_low"]:
        reasons.append(f"AUC CI lower bound {m['roc_auc_ci'][0]:.3f} < {cfg['min_auc_ci_low']}")
    if m["ece"] > cfg["max_ece"]:
        reasons.append(f"ECE {m['ece']:.3f} > {cfg['max_ece']}")
    if m["brier"] >= m["brier_constant"]:
        reasons.append(f"Brier {m['brier']:.4f} not better than constant {m['brier_constant']:.4f}")
    return not reasons, reasons


def gate_uplift(qini_ci):
    ok = qini_ci[0] > 0
    return ok, [] if ok else [f"Qini CI lower bound {qini_ci[0]:.5f} <= 0"]


def register(model_uri, name, passed, reasons, tags):
    from mlflow import register_model
    client = MlflowClient()
    v = register_model(model_uri, name)
    for k, val in {**tags, "gate": "passed" if passed else "failed", "gate_reasons": "; ".join(reasons) or "none"}.items():
        client.set_model_version_tag(name, v.version, k, str(val))
    client.set_registered_model_alias(name, "champion" if passed else "challenger", v.version)
    return int(v.version)
