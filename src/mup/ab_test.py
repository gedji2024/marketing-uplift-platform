"""Analysis of the randomised e-mail test: is the test sound, what is the effect, what could it detect?"""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .common import CFG, CONTROL, UPLIFT_FEATURES, mart, save

ARMS = ["Mens E-Mail", "Womens E-Mail"]
OUTCOMES = ["visit", "conversion", "spend_usd"]


def diff_in_means(y1, y0):
    d = y1.mean() - y0.mean()
    se = np.sqrt(y1.var(ddof=1) / len(y1) + y0.var(ddof=1) / len(y0))
    return d, se


def lin_adjusted(y, t, X):
    """OLS of y on treatment, centred covariates and their interactions; robust (HC1) standard error."""
    Xc = X - X.mean(0)
    D = np.column_stack([np.ones(len(y)), t, Xc, Xc * t[:, None]])
    inv = np.linalg.inv(D.T @ D)
    b = inv @ D.T @ y
    r = y - D @ b
    V = inv @ (D.T @ (D * (r ** 2)[:, None])) @ inv * len(y) / (len(y) - D.shape[1])
    return b[1], np.sqrt(V[1, 1])


def holm(p):
    p = np.asarray(p)
    order, m = np.argsort(p), len(p)
    adj = np.empty(m)
    adj[order] = np.minimum(1, np.maximum.accumulate(p[order] * (m - np.arange(m))))
    return adj


def mde(sd, n1, n0, alpha, power):
    """Smallest true difference detected with the given power (two-sided z-test)."""
    return (stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)) * sd * np.sqrt(1 / n1 + 1 / n0)


def balance(df):
    X = df[UPLIFT_FEATURES].to_numpy(float)
    c = (df.arm == CONTROL).to_numpy()
    out = {}
    for a in ARMS:
        t = (df.arm == a).to_numpy()
        sd = np.sqrt((X[t].var(0) + X[c].var(0)) / 2)
        out[a] = dict(zip(UPLIFT_FEATURES, (X[t].mean(0) - X[c].mean(0)) / sd))
    Z = StandardScaler().fit_transform(X)
    m = LogisticRegression(alpha=0, max_iter=1000, tol=1e-8).fit(Z, df.arm)
    lp = m.predict_log_proba(Z)
    ll1 = lp[np.arange(len(df)), np.searchsorted(m.classes_, df.arm)].sum()
    share = df.arm.value_counts(normalize=True)
    lr = 2 * (ll1 - np.log(df.arm.map(share)).sum())
    dof = 2 * len(UPLIFT_FEATURES)
    return out, {"lr_stat": lr, "dof": dof, "p_value": stats.chi2.sf(lr, dof)}


def main():
    df = mart("mart_uplift_features")
    a, pw = CFG["ab_test"]["alpha"], CFG["ab_test"]["power"]
    n = df.arm.value_counts()
    srm = stats.chisquare(n.to_numpy())
    smd, omni = balance(df)
    rows, y0 = [], df[df.arm == CONTROL]
    for arm in ARMS:
        y1 = df[df.arm == arm]
        pair = pd.concat([y1, y0])
        t = (pair.arm == arm).to_numpy(float)
        for o in OUTCOMES:
            d, se = diff_in_means(y1[o], y0[o])
            adj, adj_se = lin_adjusted(pair[o].to_numpy(float), t, pair[UPLIFT_FEATURES].to_numpy(float))
            rows.append(dict(arm=arm, outcome=o, control_mean=y0[o].mean(), treated_mean=y1[o].mean(), effect=d,
                             ci=[d - 1.96 * se, d + 1.96 * se], p=2 * stats.norm.sf(abs(d / se)),
                             adjusted_effect=adj, adjusted_ci=[adj - 1.96 * adj_se, adj + 1.96 * adj_se],
                             se_reduction_pct=100 * (1 - adj_se / se),
                             mde_80=mde(y0[o].std(), len(y1), len(y0), a, pw)))
    for r, h in zip(rows, holm([r["p"] for r in rows])):
        r["p_holm"], r["significant"] = h, bool(h < a)
    save("ab_test", {"n": n.to_dict(), "srm_p": srm.pvalue, "max_abs_smd": max(abs(v) for s in smd.values() for v in s.values()),
                     "smd": smd, "omnibus_balance": omni, "effects": rows})
    print(pd.DataFrame(rows)[["arm", "outcome", "control_mean", "effect", "ci", "p_holm", "mde_80", "se_reduction_pct"]].to_string())
    print("SRM p", srm.pvalue, "omnibus p", omni["p_value"])


if __name__ == "__main__":
    main()
