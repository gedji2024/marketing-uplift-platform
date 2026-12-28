import numpy as np
import pytest
from sklift.metrics import uplift_curve

from mup.ab_test import holm, lin_adjusted, mde
from mup.metrics import ece, psi, qini, stratified_weights
from mup.uplift import SLearner, TLearner, XLearner, policy_gain


@pytest.fixture(scope="module")
def sim():
    """Randomised data with a known effect: 0.20 when x0 > 0, zero otherwise."""
    rng = np.random.default_rng(0)
    X = rng.normal(size=(20000, 3)); t = rng.integers(0, 2, 20000)
    tau = 0.2 * (X[:, 0] > 0)
    y = (rng.random(20000) < 0.1 + t * tau).astype(float)
    return X, t, y, tau


def test_qini_by_hand():
    # Best two customers: treated responds, control does not. Worst two: no effect.
    s, t, y = np.array([4., 3, 2, 1]), np.array([1, 0, 1, 0]), np.array([1., 0, 0, 0])
    f, g, q = qini(s, t, y)
    assert g[2] == pytest.approx(0.5 * 1.0) and g[-1] == pytest.approx(0.5)
    assert q == pytest.approx(np.trapezoid(g, f) - 0.25)


def test_qini_ignores_row_order_with_ties(sim):
    X, t, y, _ = sim
    s = np.round(X[:, 0]); p = np.random.default_rng(1).permutation(len(y))
    assert qini(s, t, y)[2] == pytest.approx(qini(s[p], t[p], y[p])[2])


def test_curve_matches_scikit_uplift(sim):
    X, t, y, _ = sim
    f, g, _ = qini(X[:, 0], t, y)
    n, u = uplift_curve(y, X[:, 0], t)          # sklift: uplift within the top n, times n
    keep = n > 500
    assert np.allclose(np.interp(n[keep] / len(y), f, g), u[keep] / len(y), atol=1e-6)


def test_random_score_has_no_qini(sim):
    _, t, y, _ = sim
    q = [qini(np.random.default_rng(i).random(len(y)), t, y)[2] for i in range(100)]
    assert abs(np.mean(q)) < 3 * np.std(q) / 10


@pytest.mark.parametrize("learner", [SLearner("light-reg"), TLearner("light-reg"), XLearner("light-reg"), TLearner("alpha=1")])
def test_learners_recover_known_effect(sim, learner):
    X, t, y, tau = sim
    p = learner.fit(X[:10000], t[:10000], y[:10000]).predict(X[10000:])
    assert p[tau[10000:] > 0].mean() - p[tau[10000:] == 0].mean() > 0.1
    assert p.mean() == pytest.approx(0.1, abs=0.03)


def test_contact_everyone_equals_difference_in_means(sim):
    _, t, y, _ = sim
    assert policy_gain(np.ones(len(y)), t, y, np.ones(len(y))) == pytest.approx(y[t == 1].mean() - y[t == 0].mean())


def test_bootstrap_keeps_arm_sizes():
    t = np.array([1] * 30 + [0] * 70)
    for w in stratified_weights(t, 5, 0):
        assert w[t == 1].sum() == 30 and w[t == 0].sum() == 70


def test_psi_zero_without_change_and_large_after_shift():
    x = np.random.default_rng(0).normal(size=5000)
    assert psi(x, x) == pytest.approx(0) and psi(x, x + 1) > 0.25
    assert psi(np.array(["a", "b"] * 50), np.array(["a"] * 100)) > 0.25


def test_ece():
    y = np.array([0, 1] * 500)
    assert ece(y, np.full(1000, 0.5)) < 0.01 and ece(y, np.full(1000, 0.9)) == pytest.approx(0.4, abs=0.01)


def test_ab_helpers(sim):
    X, t, y, tau = sim
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert mde(1.0, 100, 100, 0.05, 0.8) == pytest.approx(0.396, abs=0.001)   # textbook value: 2.8 * sqrt(2/100)
    est, se = lin_adjusted(y, t.astype(float), X)
    assert abs(est - tau.mean()) < 3 * se
