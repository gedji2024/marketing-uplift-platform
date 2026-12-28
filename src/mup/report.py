"""Turn the JSON results into one figure, one Markdown table and one flat file of headline numbers."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .common import ART, ROOT, load, save

BLUE, ORANGE, GREY, GREEN = "#1f5fa8", "#d9762b", "#7a7a7a", "#3a8f5c"


def pct(x, d=2): return f"{100 * x:.{d}f}"
def span(c, f=lambda v: f"{v:.3f}"): return f"[{f(c[0])}, {f(c[1])}]"


def headline(ab, pr, up, st, dr):
    """Every number quoted in the documents, in one flat dict. Used to compare two full runs."""
    out = {"ab.srm_p": ab["srm_p"], "ab.max_abs_smd": ab["max_abs_smd"], "ab.omnibus_p": ab["omnibus_balance"]["p_value"]}
    for e in ab["effects"]:
        k = f"ab.{e['arm'].split()[0].lower()}.{e['outcome']}"
        out.update({f"{k}.effect": e["effect"], f"{k}.lo": e["ci"][0], f"{k}.hi": e["ci"][1], f"{k}.mde": e["mde_80"]})
    for split, r in (("time", pr["test"]), ("random", pr["random_split"]["test"])):
        for m in r:
            out.update({f"prop.{split}.{m}.auc": r[m]["roc_auc"], f"prop.{split}.{m}.ece": r[m]["ece"], f"prop.{split}.{m}.brier": r[m]["brier"]})
    out.update({"prop.time.xgb_minus_lr": pr["paired"]["auc_diff_xgb_minus_logistic"], "prop.leak_auc": pr["leak_ablation"]["test_auc_with_duration"]})
    for tag in ("primary", "secondary"):
        u = up[tag]
        for n, q in u["test_qini"].items():
            out[f"uplift.{tag}.{n}.qini"] = q["value"]
        out[f"uplift.{tag}.minus_propensity"] = u["qini_minus_propensity"]["diff"]
        for r in u["decision"]:
            out[f"uplift.{tag}.cost{r['cost']}.net"] = r["net"]["uplift"]
    for run in ("clean", "crash"):
        for k in ("decisions", "missing", "duplicate_decisions"):
            out[f"stream.{run}.{k}"] = st[run][k]
    out["drift.score_psi"] = dr["bank"]["score"]["psi"]
    out["drift.alerts"] = dr["bank"]["alerts"]
    return out


def table(ab, pr, up, st, dr):
    e = {(x["arm"], x["outcome"]): x for x in ab["effects"]}
    t, rs, u, u2 = pr["test"], pr["random_split"], up["primary"], up["secondary"]
    q, base = u["test_qini"], next(r for r in u["decision"] if r["cost"] == 0.10)
    vs = base["uplift_minus"]
    money = lambda v: f"{v:.3f}"
    five = lambda v: f"{v + 0:.4f}".replace("-0.0000", "0.0000")
    rows = [("A/B: women's e-mail, extra visits (points)", f"+{pct(e['Womens E-Mail','visit']['effect'])}", span(e['Womens E-Mail','visit']['ci'], pct)),
            ("A/B: men's e-mail, extra visits (points)", f"+{pct(e['Mens E-Mail','visit']['effect'])}", span(e['Mens E-Mail','visit']['ci'], pct)),
            ("Propensity, future months: logistic AUC", f"{t['logistic']['roc_auc']:.3f}", span(t['logistic']['roc_auc_ci'])),
            ("Propensity, future months: XGBoost AUC", f"{t['xgboost']['roc_auc']:.3f}", span(t['xgboost']['roc_auc_ci'])),
            ("XGBoost minus logistic, future months", f"{pr['paired']['auc_diff_xgb_minus_logistic']:+.3f}", span(pr['paired']['ci'])),
            ("XGBoost minus logistic, random split", f"{rs['paired']['auc_diff_xgb_minus_logistic']:+.3f}", span(rs['paired']['ci'])),
            ("Calibration error, future months (limit 0.05)", f"{t[pr['winner_by_validation']]['ece']:.3f}", "promotion refused" if not pr["gate"]["passed"] else "promoted"),
            (f"Women's e-mail Qini, {u['selected']}", five(q[u['selected']]['value']), span(q[u['selected']]['ci'], five)),
            ("Same, minus propensity targeting", five(u['qini_minus_propensity']['diff']), span(u['qini_minus_propensity']['ci'], five)),
            (f"Men's e-mail Qini, {u2['selected']}", five(u2['test_qini'][u2['selected']]['value']), span(u2['test_qini'][u2['selected']]['ci'], five) + ("" if u2['gate']['passed'] else ", promotion refused")),
            (f"Assumed cost 0.10: net value per customer, contacting {pct(base['contact_rate'],0)} %", money(base['net']['uplift']), span(base['net_ci']['uplift'])),
            ("... minus contacting everyone", f"{vs['everyone']['diff']:+.3f}", span(vs['everyone']['ci'])),
            ("... minus random at the same rate", f"{vs['random_same_rate']['diff']:+.3f}", span(vs['random_same_rate']['ci'])),
            ("... minus propensity at the same rate", f"{vs['propensity_same_rate']['diff']:+.3f}", span(vs['propensity_same_rate']['ci'])),
            (f"Kafka, {st['crash']['consumer_kills']} consumer kills + {st['crash']['broker_kills']} broker kill", f"{st['crash']['missing']} lost, {st['crash']['duplicate_decisions']} duplicated", f"{st['crash']['redelivered']} redelivered out of {st['crash']['events_sent']:,}"),
            ("Kafka latency p50 / p95, 300 events/s", f"{st['clean']['latency_ms']['p50']:.0f} / {st['clean']['latency_ms']['p95']:.0f} ms", "single machine")]
    return "| Result (A/B on all customers, the rest on test data) | Value | 95 % CI or note |\n|---|---|---|\n" + "\n".join(f"| {a} | {b} | {c} |" for a, b, c in rows) + "\n"


def figure(pr, up, dr, path):
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.6))
    u = up["primary"]; c = u["curves"]; x = np.array(c["grid"]) * 100
    a = ax[0, 0]
    a.fill_between(x, 100 * np.array(c[u["selected"]]["lo"]), 100 * np.array(c[u["selected"]]["hi"]), color=BLUE, alpha=.15, lw=0)
    a.plot(x, 100 * np.array(c[u["selected"]]["g"]), color=BLUE, lw=2, label=f"Uplift model ({u['selected'].split(' ')[0]}), 95 % CI")
    a.plot(x, 100 * np.array(c["propensity"]["g"]), color=ORANGE, lw=2, label="Propensity only")
    a.plot([0, 100], [0, 100 * u["test_ate"]], color=GREY, ls="--", label="Random")
    a.set(title="Women's e-mail: extra visits by share contacted", xlabel="Customers contacted (%)", ylabel="Extra visits per 100 customers")
    a.legend(loc="lower right", frameon=False)
    a = ax[0, 1]
    D = u["decision"]; costs = [r["cost"] for r in D]
    for k, col, lab in (("uplift", BLUE, "Uplift model"), ("propensity_same_rate", ORANGE, "Propensity, same rate"), ("everyone", GREY, "Everyone")):
        a.plot(costs, [r["net"][k] for r in D], "o-", color=col, label=lab)
    a.axhline(0, color="black", lw=.8)
    a.set(title="Net value by contact cost (2.00 per extra visit, assumed)", xlabel="Assumed cost per contact", ylabel="Net value per customer")
    a.legend(frameon=False)
    a = ax[1, 0]
    q = u["quintiles"]; pos = np.arange(5)
    obs = np.array([r["observed"] for r in q]) * 100; lo = np.array([r["ci"] for r in q]) * 100
    a.bar(pos - .2, [100 * r["predicted"] for r in q], .4, color="#b9cce4", label="Predicted")
    a.bar(pos + .2, obs, .4, color=BLUE, label="Observed, 95 % CI")
    a.errorbar(pos + .2, obs, yerr=[obs - lo[:, 0], lo[:, 1] - obs], fmt="none", ecolor="black", capsize=3)
    a.axhline(0, color="black", lw=.8)
    a.set_xticks(pos, ["Top 20 %", "2", "3", "4", "Bottom 20 %"])
    a.set(title="Women's e-mail: predicted and observed effect", xlabel="Group by predicted uplift", ylabel="Extra visits (points)")
    a.legend(frameon=False)
    a = ax[1, 1]
    m = dr["bank"]["months"]; lab = [f"{str(r['period'])[2:4]}-{str(r['period'])[4:]}" for r in m]
    a.plot(lab, [100 * r["actual_rate"] for r in m], "o-", color=GREEN, label="Actual subscription rate")
    a.plot(lab, [100 * r["mean_score"] for r in m], "o-", color=ORANGE, label="Mean predicted rate")
    a.set(title="Bank calls: the rate moved, the model did not", xlabel="Month (yy-mm)", ylabel="Rate (%)")
    a.set_ylim(0); a.tick_params(axis="x", rotation=60); a.legend(frameon=False, loc="center right")
    for a in ax.flat:
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(h_pad=2.5, w_pad=2.5); fig.savefig(path, dpi=130); plt.close(fig)


def main():
    r = [load(k) for k in ("ab_test", "propensity", "uplift", "stream", "drift")]
    save("headline", headline(*r))
    (ART / "results_table.md").write_text(table(*r))
    (ROOT / "docs").mkdir(exist_ok=True)
    figure(r[1], r[2], r[4], ROOT / "docs/results.png")
    print(table(*r))


if __name__ == "__main__":
    main()
