"""Metrics written out by hand so that each one can be explained."""
import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


def ece(y, p, bins=10):
    """Expected calibration error with equal-count bins."""
    idx = np.array_split(np.argsort(p, kind="stable"), bins)
    return float(sum(len(i) * abs(y[i].mean() - p[i].mean()) for i in idx) / len(y))


def top_decile_lift(y, p):
    k = max(1, len(y) // 10)
    return float(y[np.argsort(-p, kind="stable")[:k]].mean() / y.mean())


def classification_metrics(y, p):
    return {"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p), "brier": brier_score_loss(y, p),
            "ece": ece(y, p), "lift_top_decile": top_decile_lift(y, p)}


def bootstrap_indices(n, reps, seed):
    rng = np.random.default_rng(seed)
    return (rng.integers(0, n, n) for _ in range(reps))


def psi(ref, new, bins=10):
    """Population stability index; numeric columns use reference quantiles, others use categories."""
    ref, new = np.asarray(ref), np.asarray(new)
    if ref.dtype.kind in "OUS" or len(np.unique(ref)) <= bins:
        cats = np.union1d(ref.astype(str), new.astype(str))
        a = np.array([(ref.astype(str) == c).mean() for c in cats])
        b = np.array([(new.astype(str) == c).mean() for c in cats])
    else:
        edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)[1:-1]))
        a = np.bincount(np.searchsorted(edges, ref, side="right"), minlength=len(edges) + 1) / len(ref)
        b = np.bincount(np.searchsorted(edges, new, side="right"), minlength=len(edges) + 1) / len(new)
    a, b = np.clip(a, 1e-4, None), np.clip(b, 1e-4, None)
    return float(((b - a) * np.log(b / a)).sum())


def qini(score, t, y, w=None):
    """Qini curve and coefficient.

    g(f) = f * (mean y among treated - mean y among control) inside the top fraction f by score.
    Coefficient = area between g and the random-targeting line f * g(1). Customers with equal
    scores enter together, so the result does not depend on row order.
    """
    w = np.ones(len(y)) if w is None else w
    order = np.argsort(-score, kind="stable")
    s, tt, yy, ww = score[order], t[order], y[order], w[order]
    start = np.r_[0, np.flatnonzero(np.diff(s)) + 1]
    cum = lambda v: np.cumsum(np.add.reduceat(v, start))
    nt, nc, yt, yc = cum(ww * tt), cum(ww * (1 - tt)), cum(ww * tt * yy), cum(ww * (1 - tt) * yy)
    f = (nt + nc) / ww.sum()
    g = f * (yt / np.maximum(nt, 1e-12) - yc / np.maximum(nc, 1e-12))
    f, g = np.r_[0, f], np.r_[0, g]
    return f, g, float(np.trapezoid(g, f) - g[-1] / 2)


def stratified_weights(t, reps, seed):
    """Bootstrap counts per row, resampling treated and control customers separately."""
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(t == k) for k in (0, 1)]
    for _ in range(reps):
        w = np.zeros(len(t))
        for g in groups:
            w[g] = np.bincount(rng.integers(0, len(g), len(g)), minlength=len(g))
        yield w
