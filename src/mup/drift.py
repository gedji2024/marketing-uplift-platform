"""Drift checks: PSI on features and scores, plus performance by month once labels are known."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from .common import CFG, MARTS, UPLIFT_FEATURES, mart, save
from .metrics import ece, psi
from .propensity import CAT, MACRO, NUM

C = CFG["drift"]
level = lambda v: "alert" if v >= C["psi_alert"] else "warn" if v >= C["psi_warn"] else "ok"


def table(ref, new, cols):
    v = {c: psi(ref[c].to_numpy(), new[c].to_numpy(), C["bins"]) for c in cols}
    return {c: {"psi": x, "level": level(x)} for c, x in sorted(v.items(), key=lambda kv: -kv[1])}


def rolling_recalibration(s, col, min_rows=200):
    """EXPLORATORY (not in the protocol): refit Platt scaling each month on earlier test months only."""
    out, logit = s[["call_period", "subscribed"]].copy(), np.log(s[col] / (1 - s[col]))
    out["p"] = np.nan
    for m in sorted(s.call_period.unique()):
        past, now = s.call_period < m, s.call_period == m
        if past.sum() >= min_rows:
            lr = LogisticRegression(alpha=1e-3).fit(logit[past].to_frame("z"), s.subscribed[past])
            out.loc[now, "p"] = lr.predict_proba(logit[now].to_frame("z"))[:, 1]
    ok = out.p.notna()
    y = out.subscribed[ok].to_numpy()
    return {"rows": int(ok.sum()), "ece_before": ece(y, s[col][ok].to_numpy()), "ece_after": ece(y, out.p[ok].to_numpy()),
            "brier_before": float(((s[col][ok] - y) ** 2).mean()), "brier_after": float(((out.p[ok] - y) ** 2).mean())}


def main():
    import json
    winner = json.loads((MARTS.parents[1] / "artifacts/propensity.json").read_text())["winner_by_validation"]
    bank, s = mart("mart_propensity_features"), mart("propensity_test_scores")
    col = f"p_{winner}"
    b = table(bank[bank.time_split == "train"], bank[bank.time_split == "test"], CAT + NUM + MACRO)
    b_score = psi(mart("propensity_train_scores").p.to_numpy(), s[col].to_numpy(), C["bins"])
    months = [{"period": int(m), "calls": len(g), "actual_rate": g.subscribed.mean(), "mean_score": g[col].mean(),
               "auc": roc_auc_score(g.subscribed, g[col])} for m, g in s.groupby("call_period")]
    h = mart("mart_uplift_features")
    up = table(h[h.split == "train"], h[h.split == "test"], UPLIFT_FEATURES)
    up_score = psi(mart("uplift_train_scores_primary").score.to_numpy(), mart("uplift_scores_primary").score.to_numpy(), C["bins"])
    out = {"bank": {"features": b, "score": {"psi": b_score, "level": level(b_score)}, "months": months,
                    "alerts": sum(v["level"] == "alert" for v in b.values()), "rolling_recalibration_exploratory": rolling_recalibration(s, col)},
           "hillstrom_control": {"features": up, "score": {"psi": up_score, "level": level(up_score)},
                                 "alerts": sum(v["level"] != "ok" for v in up.values())}}
    save("drift", out)
    print({k: (round(v["psi"], 2), v["level"]) for k, v in b.items()}, "score", b_score)
    print(pd.DataFrame(months).round(3).to_string())
    print(out["bank"]["rolling_recalibration_exploratory"])
    print("control max PSI", max(v["psi"] for v in up.values()), up_score)


if __name__ == "__main__":
    main()
